"""Structured operational logs without request bodies, transcript text or exception values."""
from contextvars import ContextVar
from datetime import datetime, timezone
import json
import logging
import re

correlation_id = ContextVar("correlation_id", default="")


def redact(message: str) -> str:
    """Mask common credential forms and long numeric/email identifiers in log messages."""
    message = re.sub(r"(?i)Bearer\s+\S+", "Bearer [REDACTED]", message)
    message = re.sub(r"(?i)((?:password|api[_-]?key|secret|jwt|token)\s*[=:]\s*)[^\s,;]+", r"\1[REDACTED]", message)
    message = re.sub(r"(://)[^/@\s]+:[^/@\s]+@", r"\1[REDACTED]@", message)
    message = re.sub(r"\b[^\s@]+@[^\s@]+\.[^\s@]+\b", "[REDACTED]", message)
    return re.sub(r"(?<!\w)\+?\d[\d -]{4,}\d(?!\w)", "[REDACTED]", message)


class JSONFormatter(logging.Formatter):
    """Emit a small allow-list of operational fields; omit exception messages and args."""

    def format(self, record: logging.LogRecord) -> str:
        message = record.getMessage()
        if record.name == "uvicorn.access":
            # Uvicorn's default request line includes arbitrary query strings and peer IPs.
            message = "HTTP access"
        payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname, "logger": record.name,
            "message": redact(message), "correlation_id": correlation_id.get(),
        }
        for name in ("method", "route", "status", "elapsed_ms"):
            if hasattr(record, name):
                payload[name] = getattr(record, name)
        if record.exc_info:
            payload["error_type"] = record.exc_info[0].__name__
        return json.dumps(payload, ensure_ascii=False)
