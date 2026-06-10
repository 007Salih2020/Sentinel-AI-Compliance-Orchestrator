"""Logging configuration and audit trail helpers."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict

from src.config import get_settings


class JsonLineFormatter(logging.Formatter):
    """Simple JSON formatter for audit records."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "level": record.levelname,
            "name": record.name,
            "message": record.getMessage(),
            "timestamp": self.formatTime(record, self.datefmt),
        }
        if hasattr(record, "audit_event"):
            payload["audit_event"] = getattr(record, "audit_event")
        return json.dumps(payload, default=str)


def configure_logging() -> None:
    """Configure root logging once."""

    settings = get_settings()
    root_logger = logging.getLogger()

    if root_logger.handlers:
        root_logger.setLevel(settings.log_level.upper())
        return

    handler = logging.StreamHandler()
    formatter = logging.Formatter(
        fmt="%(asctime)s %(levelname)s [%(name)s] %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S%z",
    )
    handler.setFormatter(formatter)
    root_logger.setLevel(settings.log_level.upper())
    root_logger.addHandler(handler)


class AuditLogger:
    """Write immutable-ish audit entries to a JSONL log file."""

    def __init__(self, log_file: Path | None = None):
        settings = get_settings()
        self.log_file = log_file or settings.audit_log_file
        self.log_file.parent.mkdir(parents=True, exist_ok=True)

    def write(self, event: str, payload: Dict[str, Any]) -> None:
        record = {
            "event": event,
            "payload": payload,
        }
        with self.log_file.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, default=str) + "\n")

