import pytest

from app import create_app
from app.config import Config
from app.services.chatbot_service import ChatbotService
from app.services.llm_provider import LLMProvider, LLMResponse


class NoKeyConfig(Config):
    LLM_API_KEY = ""


class FakeProvider(LLMProvider):
    provider_name = "fake"

    @property
    def model_name(self) -> str:
        return "fake-model"

    def is_available(self) -> bool:
        return True

    def generate_with_tools(
        self,
        system_prompt,
        user_message,
        history,
        tools,
        tool_executor,
        max_rounds=5,
    ):
        res = tool_executor("get_forecast", {})
        return LLMResponse(
            text=f"Forecast habilitado: {res['forecast_enabled']}",
            tools_used=["get_forecast"],
            provider=self.provider_name,
            model=self.model_name,
        )


def test_chat_health_when_missing_key():
    app = create_app(NoKeyConfig)
    client = app.test_client()
    res = client.get("/api/chat/health")
    assert res.status_code == 200
    assert res.get_json()["available"] is False


def test_chat_post_returns_503_when_missing_key():
    app = create_app(NoKeyConfig)
    client = app.test_client()
    res = client.post("/api/chat", json={"message": "¿Cuál es el promedio?"})
    assert res.status_code == 503
    assert res.get_json()["error"] == "chatbot_unavailable"


def test_chat_post_validates_empty_and_long_messages():
    app = create_app()
    client = app.test_client()

    res_empty = client.post("/api/chat", json={"message": "   "})
    assert res_empty.status_code == 400

    res_long = client.post("/api/chat", json={"message": "x" * 1001})
    assert res_long.status_code == 400


def test_chatbot_service_rejects_unlisted_tool():
    svc = ChatbotService(provider=FakeProvider())
    with pytest.raises(ValueError, match="Tool not permitted"):
        svc.execute_tool("drop_table_sql", {})


class FakeAnalyticsService:
    def get_health_and_metadata(self):
        return {
            "min_observed_at": "2026-02-01T06:11:20-05:00",
            "max_observed_at": "2026-02-11T15:00:00-05:00",
            "total_rows": 67141,
        }


def test_chatbot_service_with_mocked_provider():
    svc = ChatbotService(analytics_service=FakeAnalyticsService(), provider=FakeProvider())
    out = svc.ask("¿Hay pronóstico?", context={"start_date": "2026-02-01", "end_date": "2026-02-11"})
    assert out["tools_used"] == ["get_forecast"]
    assert "False" in out["answer"]
