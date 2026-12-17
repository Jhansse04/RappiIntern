"""Provider-agnostic LLM interface and Gemini implementation."""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Callable

from google import genai
from google.genai import types

logger = logging.getLogger(__name__)


@dataclass
class ToolDefinition:
    """Provider-independent tool schema."""

    name: str
    description: str
    parameters: dict[str, Any]


@dataclass
class LLMResponse:
    """Structured response returned by an LLMProvider."""

    text: str
    tools_used: list[str] = field(default_factory=list)
    provider: str = ""
    model: str = ""


class LLMProvider(ABC):
    """Abstract interface for AI providers."""

    provider_name: str = "base"

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Configured model identifier."""

    @abstractmethod
    def is_available(self) -> bool:
        """Whether the provider has credentials and is ready."""

    @abstractmethod
    def generate_with_tools(
        self,
        system_prompt: str,
        user_message: str,
        history: list[dict[str, str]],
        tools: list[ToolDefinition],
        tool_executor: Callable[[str, dict[str, Any]], dict[str, Any]],
        max_rounds: int = 5,
    ) -> LLMResponse:
        """Run a tool-calling conversation turn and return the final text."""


class GeminiProvider(LLMProvider):
    """Google Gemini API provider using the official google-genai SDK."""

    provider_name = "gemini"

    def __init__(self, api_key: str, model: str = "gemini-3.5-flash-lite") -> None:
        self._api_key = (api_key or "").strip()
        self._model = (model or "gemini-3.5-flash-lite").strip()
        self._client: genai.Client | None = None
        if self._api_key:
            self._client = genai.Client(api_key=self._api_key)

    @property
    def model_name(self) -> str:
        return self._model

    def is_available(self) -> bool:
        return bool(self._api_key and self._client is not None)

    @staticmethod
    def _to_gemini_tools(tools: list[ToolDefinition]) -> list[types.Tool]:
        declarations = [
            types.FunctionDeclaration(
                name=t.name,
                description=t.description,
                parameters=t.parameters,
            )
            for t in tools
        ]
        return [types.Tool(function_declarations=declarations)]

    @staticmethod
    def _build_contents(
        history: list[dict[str, str]],
        user_message: str,
    ) -> list[types.Content]:
        contents: list[types.Content] = []
        for turn in history[-8:]:
            role = "model" if turn.get("role") == "assistant" else "user"
            text = str(turn.get("content", "")).strip()
            if text:
                contents.append(
                    types.Content(role=role, parts=[types.Part.from_text(text=text)])
                )
        contents.append(
            types.Content(role="user", parts=[types.Part.from_text(text=user_message)])
        )
        return contents

    def generate_with_tools(
        self,
        system_prompt: str,
        user_message: str,
        history: list[dict[str, str]],
        tools: list[ToolDefinition],
        tool_executor: Callable[[str, dict[str, Any]], dict[str, Any]],
        max_rounds: int = 5,
    ) -> LLMResponse:
        if not self.is_available() or self._client is None:
            raise RuntimeError("Gemini API key is not configured.")

        contents = self._build_contents(history, user_message)
        gemini_tools = self._to_gemini_tools(tools)
        tools_used: list[str] = []

        config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            tools=gemini_tools,
            temperature=0.1,
        )

        response = self._client.models.generate_content(
            model=self._model,
            contents=contents,
            config=config,
        )

        for _ in range(max_rounds):
            function_calls = getattr(response, "function_calls", None) or []
            if not function_calls:
                break

            if response.candidates and response.candidates[0].content:
                contents.append(response.candidates[0].content)

            function_response_parts: list[types.Part] = []
            for call in function_calls:
                fn_name = call.name
                fn_args = dict(call.args) if call.args else {}
                tools_used.append(fn_name)
                try:
                    result = tool_executor(fn_name, fn_args)
                except Exception as exc:
                    logger.warning("Tool %s failed: %s", fn_name, exc)
                    result = {"error": str(exc)}

                function_response_parts.append(
                    types.Part.from_function_response(
                        name=fn_name,
                        response={"result": result},
                    )
                )

            contents.append(types.Content(role="user", parts=function_response_parts))
            response = self._client.models.generate_content(
                model=self._model,
                contents=contents,
                config=config,
            )

        final_text = (getattr(response, "text", None) or "").strip()
        if not final_text:
            final_text = (
                "No pude generar una respuesta clara con los resultados obtenidos. "
                "Intenta reformular tu pregunta sobre los datos de disponibilidad."
            )

        return LLMResponse(
            text=final_text,
            tools_used=tools_used,
            provider=self.provider_name,
            model=self._model,
        )


def build_llm_provider(
    provider_name: str,
    api_key: str,
    model: str,
) -> LLMProvider:
    """Factory to instantiate the configured LLMProvider."""
    normalized = (provider_name or "gemini").strip().lower()
    if normalized == "gemini":
        return GeminiProvider(api_key=api_key, model=model or "gemini-3.5-flash-lite")
    raise ValueError(f"Unsupported LLM_PROVIDER: {provider_name}")
