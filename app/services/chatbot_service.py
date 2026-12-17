"""Semantic chatbot service using controlled analytical tools over PostgreSQL."""

from __future__ import annotations

import logging
from typing import Any

from app.services.analytics_service import (
    GRANULARITY_SECONDS,
    AnalyticsService,
    parse_filter_datetime,
)
from app.services.llm_provider import LLMProvider, ToolDefinition

logger = logging.getLogger(__name__)

SYSTEM_PROMPT_TEMPLATE = """Eres el asistente analítico oficial del Monitor de Disponibilidad General de Rappi.

REGLAS ESTRICTAS DE ALCANCE Y VERACIDAD:
1. ÚNICAMENTE respondes preguntas relacionadas con los datos históricos de disponibilidad almacenados en PostgreSQL (`availability_data`, métrica `synthetic_monitoring_visible_stores`), sus tendencias, promedios, mínimos, máximos, patrones horarios/diarios, comparación de periodos, anomalías estadísticas o cobertura del dataset.
2. Si el usuario hace cualquier pregunta fuera de este ámbito (temas generales, programación ajena al dataset, chistes, clima, recetas, política, etc.), RECHÁZALA amablemente indicando que solo puedes responder preguntas sobre los datos de disponibilidad de Rappi.
3. NUNCA inventes cifras, fechas ni porcentajes. Llama siempre a las herramientas analíticas antes de responder con números.
4. La métrica `synthetic_monitoring_visible_stores` es una métrica agregada de monitoreo sintético. NO representa el estado individual online/offline de tiendas específicas ni porcentajes de tiendas conectadas/desconectadas.
5. Usa la zona horaria `America/Bogota` para explicar fechas y horas.
6. Cuando el usuario pregunte por "este periodo", "actualmente" o no indique fechas, utiliza los filtros activos del dashboard indicados abajo. Si pide ampliar o consultar otras fechas, pásalas explícitamente a las herramientas.
7. Si las herramientas devuelven `count == 0` o sin datos para el rango solicitado, indícalo claramente sin rellenar con suposiciones.
8. Responde en español, de forma clara, concisa y estructurada con fechas, valores formateados y contexto.

CONTEXTO ACTUAL DEL DASHBOARD:
- Métrica seleccionada: {metric}
- Fecha inicial activa: {start_date}
- Fecha final activa: {end_date}
- Agrupación temporal activa: {granularity}
"""


class ChatbotService:
    """Orchestrates LLM tool calling with AnalyticsService."""

    ALLOWED_TOOLS = {
        "get_dataset_coverage",
        "get_data_summary",
        "get_latest_value",
        "get_timeseries",
        "compare_periods",
        "get_hourly_patterns",
        "get_daily_patterns",
        "detect_anomalies",
        "get_forecast",
    }

    def __init__(
        self,
        analytics_service: AnalyticsService | None = None,
        provider: LLMProvider | None = None,
    ) -> None:
        self.analytics = analytics_service or AnalyticsService()
        self.provider = provider

    def get_health(self) -> dict[str, Any]:
        available = bool(self.provider and self.provider.is_available())
        return {
            "available": available,
            "provider": self.provider.provider_name if self.provider else None,
            "model": self.provider.model_name if self.provider else None,
            "reason": None if available else "LLM_API_KEY no configurada en el entorno.",
        }

    @staticmethod
    def get_tool_definitions() -> list[ToolDefinition]:
        return [
            ToolDefinition(
                name="get_dataset_coverage",
                description="Obtiene el rango total de fechas disponibles, cantidad total de registros y métricas disponibles en PostgreSQL.",
                parameters={"type": "object", "properties": {}},
            ),
            ToolDefinition(
                name="get_data_summary",
                description="Obtiene resumen estadístico (promedio, mediana, mínimo, máximo, desviación estándar, percentiles, variación absoluta/porcentual, conteo) para un rango de fechas.",
                parameters={
                    "type": "object",
                    "properties": {
                        "start_date": {
                            "type": "string",
                            "description": "Fecha inicial YYYY-MM-DD o ISO en America/Bogota.",
                        },
                        "end_date": {
                            "type": "string",
                            "description": "Fecha final YYYY-MM-DD o ISO en America/Bogota.",
                        },
                        "metric_name": {
                            "type": "string",
                            "description": "Nombre de la métrica (opcional).",
                        },
                    },
                },
            ),
            ToolDefinition(
                name="get_latest_value",
                description="Obtiene la última observación registrada en PostgreSQL (valor, fecha/hora y archivo de origen).",
                parameters={
                    "type": "object",
                    "properties": {
                        "metric_name": {
                            "type": "string",
                            "description": "Nombre de la métrica (opcional).",
                        },
                    },
                },
            ),
            ToolDefinition(
                name="get_timeseries",
                description="Obtiene la evolución temporal agregada de la métrica en intervalos (15m, 1h o 1d) para analizar tendencias en un periodo.",
                parameters={
                    "type": "object",
                    "properties": {
                        "start_date": {"type": "string", "description": "Fecha inicial YYYY-MM-DD."},
                        "end_date": {"type": "string", "description": "Fecha final YYYY-MM-DD."},
                        "granularity": {
                            "type": "string",
                            "enum": ["15m", "1h", "1d"],
                            "description": "Agrupación temporal recomendada: 1h o 1d.",
                        },
                        "metric_name": {"type": "string", "description": "Nombre de la métrica (opcional)."},
                    },
                },
            ),
            ToolDefinition(
                name="compare_periods",
                description="Compara indicadores estadísticos (promedio, mediana, mínimo, máximo y diferencia) entre dos periodos de fechas.",
                parameters={
                    "type": "object",
                    "properties": {
                        "period_a_start": {"type": "string", "description": "Inicio periodo A (YYYY-MM-DD)."},
                        "period_a_end": {"type": "string", "description": "Fin periodo A (YYYY-MM-DD)."},
                        "period_b_start": {"type": "string", "description": "Inicio periodo B (YYYY-MM-DD)."},
                        "period_b_end": {"type": "string", "description": "Fin periodo B (YYYY-MM-DD)."},
                        "metric_name": {"type": "string", "description": "Nombre de la métrica (opcional)."},
                    },
                    "required": ["period_a_start", "period_a_end", "period_b_start", "period_b_end"],
                },
            ),
            ToolDefinition(
                name="get_hourly_patterns",
                description="Analiza el comportamiento promedio, mínimo y máximo por cada hora del día (00:00 a 23:00 en America/Bogota).",
                parameters={
                    "type": "object",
                    "properties": {
                        "start_date": {"type": "string", "description": "Fecha inicial YYYY-MM-DD."},
                        "end_date": {"type": "string", "description": "Fecha final YYYY-MM-DD."},
                        "metric_name": {"type": "string", "description": "Nombre de la métrica (opcional)."},
                    },
                },
            ),
            ToolDefinition(
                name="get_daily_patterns",
                description="Analiza el comportamiento por cada fecha y también agrupado por día de la semana (Lunes a Domingo).",
                parameters={
                    "type": "object",
                    "properties": {
                        "start_date": {"type": "string", "description": "Fecha inicial YYYY-MM-DD."},
                        "end_date": {"type": "string", "description": "Fecha final YYYY-MM-DD."},
                        "metric_name": {"type": "string", "description": "Nombre de la métrica (opcional)."},
                    },
                },
            ),
            ToolDefinition(
                name="detect_anomalies",
                description="Detecta puntos estadísticamente anómalos (picos o caídas) usando Z-score e IQR.",
                parameters={
                    "type": "object",
                    "properties": {
                        "start_date": {"type": "string", "description": "Fecha inicial YYYY-MM-DD."},
                        "end_date": {"type": "string", "description": "Fecha final YYYY-MM-DD."},
                        "granularity": {
                            "type": "string",
                            "enum": ["5m", "15m", "1h", "1d"],
                            "description": "Agrupación temporal (por defecto 15m).",
                        },
                        "z_threshold": {
                            "type": "number",
                            "description": "Umbral Z-score (por defecto 2.5).",
                        },
                        "metric_name": {"type": "string", "description": "Nombre de la métrica (opcional)."},
                    },
                },
            ),
            ToolDefinition(
                name="get_forecast",
                description="Verifica si el módulo de pronósticos futuros está habilitado según la cobertura histórica disponible.",
                parameters={"type": "object", "properties": {}},
            ),
        ]

    def execute_tool(
        self,
        tool_name: str,
        args: dict[str, Any],
        default_context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Execute an allowlisted analytical tool with validated parameters."""
        if tool_name not in self.ALLOWED_TOOLS:
            raise ValueError(f"Tool not permitted: {tool_name}")

        ctx = default_context or {}
        metric = (args.get("metric_name") or ctx.get("metric") or "").strip() or None

        if tool_name == "get_dataset_coverage":
            return self.analytics.get_health_and_metadata()

        if tool_name == "get_latest_value":
            summary = self.analytics.get_summary(metric, None, None)
            return {
                "latest_value": summary["latest_value"],
                "latest_at": summary["latest_at"],
                "latest_source_file": summary["latest_source_file"],
                "total_count": summary["count"],
            }

        if tool_name == "get_forecast":
            meta = self.analytics.get_health_and_metadata()
            return {
                "forecast_enabled": False,
                "reason": (
                    "Los pronósticos futuros aún no están habilitados porque primero se requiere "
                    "evaluar y validar un modelo predictivo sobre suficiente historia estacional."
                ),
                "available_range": {
                    "min_observed_at": meta["min_observed_at"],
                    "max_observed_at": meta["max_observed_at"],
                    "total_rows": meta["total_rows"],
                },
            }

        if tool_name == "compare_periods":
            a_start = parse_filter_datetime(args.get("period_a_start"), is_end=False)
            a_end = parse_filter_datetime(args.get("period_a_end"), is_end=True)
            b_start = parse_filter_datetime(args.get("period_b_start"), is_end=False)
            b_end = parse_filter_datetime(args.get("period_b_end"), is_end=True)
            sum_a = self.analytics.get_summary(metric, a_start, a_end)
            sum_b = self.analytics.get_summary(metric, b_start, b_end)

            avg_diff = None
            pct_diff = None
            if sum_a["avg"] is not None and sum_b["avg"] is not None:
                avg_diff = round(sum_b["avg"] - sum_a["avg"], 2)
                if sum_a["avg"] != 0:
                    pct_diff = round(((sum_b["avg"] - sum_a["avg"]) / abs(sum_a["avg"])) * 100.0, 2)

            return {
                "period_a": {"start": args.get("period_a_start"), "end": args.get("period_a_end"), "summary": sum_a},
                "period_b": {"start": args.get("period_b_start"), "end": args.get("period_b_end"), "summary": sum_b},
                "avg_difference_b_minus_a": avg_diff,
                "avg_pct_difference": pct_diff,
            }

        start_raw = args.get("start_date") if "start_date" in args else ctx.get("start_date")
        end_raw = args.get("end_date") if "end_date" in args else ctx.get("end_date")
        start_dt = parse_filter_datetime(start_raw, is_end=False)
        end_dt = parse_filter_datetime(end_raw, is_end=True)

        if tool_name == "get_data_summary":
            return self.analytics.get_summary(metric, start_dt, end_dt)

        if tool_name == "get_timeseries":
            gran = args.get("granularity") or "1h"
            if gran not in ("15m", "1h", "1d"):
                gran = "1h"
            res = self.analytics.get_timeseries(metric, start_dt, end_dt, granularity=gran, limit=96)
            return res

        if tool_name == "get_hourly_patterns":
            res = self.analytics.get_hourly_patterns(metric, start_dt, end_dt)
            return {"timezone": res["timezone"], "hourly": res["hourly"]}

        if tool_name == "get_daily_patterns":
            return self.analytics.get_daily_patterns(metric, start_dt, end_dt)

        if tool_name == "detect_anomalies":
            gran = args.get("granularity") or "15m"
            if gran not in GRANULARITY_SECONDS or gran == "raw":
                gran = "15m"
            z_thresh = float(args.get("z_threshold") or 2.5)
            z_thresh = max(1.5, min(z_thresh, 5.0))
            res = self.analytics.get_anomalies(
                metric,
                start_dt,
                end_dt,
                granularity=gran,
                z_threshold=z_thresh,
            )
            res["anomalies"] = res["anomalies"][:20]
            return res

        raise ValueError(f"Unhandled tool: {tool_name}")

    def ask(
        self,
        message: str,
        history: list[dict[str, str]] | None = None,
        context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Process a user question using the configured LLMProvider."""
        if not self.provider or not self.provider.is_available():
            raise RuntimeError(
                "El asistente de IA no está disponible porque falta configurar LLM_API_KEY."
            )

        ctx = context or {}
        system_prompt = SYSTEM_PROMPT_TEMPLATE.format(
            metric=ctx.get("metric") or "synthetic_monitoring_visible_stores",
            start_date=ctx.get("start_date") or "Todo el rango disponible",
            end_date=ctx.get("end_date") or "Todo el rango disponible",
            granularity=ctx.get("granularity") or "15m",
        )

        llm_res = self.provider.generate_with_tools(
            system_prompt=system_prompt,
            user_message=message,
            history=history or [],
            tools=self.get_tool_definitions(),
            tool_executor=lambda name, fn_args: self.execute_tool(name, fn_args, default_context=ctx),
        )

        return {
            "answer": llm_res.text,
            "tools_used": list(dict.fromkeys(llm_res.tools_used)),
            "provider": llm_res.provider,
            "model": llm_res.model,
        }
