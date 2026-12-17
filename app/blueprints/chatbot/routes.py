"""Chatbot REST API blueprint."""

from __future__ import annotations

from flask import Blueprint, current_app, jsonify, request

from app.services.analytics_service import AnalyticsService
from app.services.chatbot_service import ChatbotService
from app.services.llm_provider import build_llm_provider

chatbot_bp = Blueprint("chatbot", __name__)


def _get_chatbot_service() -> ChatbotService:
    provider = build_llm_provider(
        provider_name=current_app.config.get("LLM_PROVIDER", "gemini"),
        api_key=current_app.config.get("LLM_API_KEY", ""),
        model=current_app.config.get("LLM_MODEL") or "gemini-3.5-flash-lite",
    )
    return ChatbotService(analytics_service=AnalyticsService(), provider=provider)


@chatbot_bp.get("/chat/health")
def chat_health():
    """Check whether the AI chatbot is configured and available."""
    service = _get_chatbot_service()
    health = service.get_health()
    return jsonify(health), 200


@chatbot_bp.post("/chat")
def chat():
    """Process a natural-language question about the availability dataset."""
    payload = request.get_json(silent=True) or {}
    message = str(payload.get("message", "")).strip()

    if not message:
        return jsonify({"error": "invalid_request", "message": "El mensaje no puede estar vacío."}), 400

    max_chars = current_app.config.get("CHATBOT_MAX_INPUT_CHARS", 1000)
    if len(message) > max_chars:
        return (
            jsonify(
                {
                    "error": "invalid_request",
                    "message": f"El mensaje supera el máximo permitido de {max_chars} caracteres.",
                }
            ),
            400,
        )

    raw_history = payload.get("history")
    history = raw_history if isinstance(raw_history, list) else []
    raw_context = payload.get("context")
    context = raw_context if isinstance(raw_context, dict) else {}

    service = _get_chatbot_service()
    if not service.get_health()["available"]:
        return (
            jsonify(
                {
                    "error": "chatbot_unavailable",
                    "message": "El asistente de IA no está disponible porque falta configurar LLM_API_KEY.",
                }
            ),
            503,
        )

    try:
        result = service.ask(message=message, history=history, context=context)
        return jsonify(result), 200
    except Exception:
        current_app.logger.exception("Error processing chatbot request")
        return (
            jsonify(
                {
                    "error": "chatbot_error",
                    "message": "Ocurrió un error al consultar el proveedor de IA. Verifica tu clave o intenta nuevamente.",
                }
            ),
            502,
        )
