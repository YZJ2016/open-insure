"""Provider-agnostic observability setup (OpenTelemetry OTLP or optional Azure Monitor)."""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

import structlog

if TYPE_CHECKING:
    from fastapi import FastAPI

    from openinsure.config import Settings

logger = structlog.get_logger()


def configure_observability(app: FastAPI, settings: Settings) -> str:
    """Configure tracing/metrics according to ``settings.resolved_observability_provider``.

    Returns the active provider name (``"otlp"``, ``"azure_monitor"``, or ``"none"``).
    Never raises if optional SDK packages are absent; logs a structured warning instead.
    """
    provider = settings.resolved_observability_provider

    if provider == "otlp":
        endpoint = settings.otel_exporter_otlp_endpoint
        if not endpoint:
            logger.warning("observability.otlp_missing_endpoint")
            return "none"
        try:
            from opentelemetry import trace
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
            from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
            from opentelemetry.sdk.resources import Resource
            from opentelemetry.sdk.trace import TracerProvider
            from opentelemetry.sdk.trace.export import BatchSpanProcessor

            resource = Resource.create({"service.name": settings.otel_service_name})
            tracer_provider = TracerProvider(resource=resource)
            tracer_provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint)))
            trace.set_tracer_provider(tracer_provider)
            FastAPIInstrumentor.instrument_app(app)
            logger.info(
                "observability.otlp_configured",
                endpoint=endpoint,
                service_name=settings.otel_service_name,
            )
            return "otlp"
        except ImportError:
            logger.warning(
                "observability.otlp_sdk_not_installed",
                hint="Install optional dependencies: pip install -e '.[selfhosted]'",
            )
            return "none"
        except Exception as exc:
            logger.warning("observability.otlp_failed", error=str(exc))
            return "none"

    if provider == "azure_monitor":
        conn_str = os.environ.get("APPLICATIONINSIGHTS_CONNECTION_STRING", "")
        if not conn_str:
            logger.warning("observability.azure_monitor_missing_connection_string")
            return "none"
        try:
            from azure.monitor.opentelemetry import configure_azure_monitor

            configure_azure_monitor(connection_string=conn_str)
            logger.info("observability.azure_monitor_configured")
            return "azure_monitor"
        except ImportError:
            logger.warning(
                "observability.azure_monitor_not_installed",
                hint="Install optional dependencies: pip install -e '.[azure]'",
            )
            return "none"
        except Exception as exc:
            logger.warning("observability.azure_monitor_failed", error=str(exc))
            return "none"

    return "none"
