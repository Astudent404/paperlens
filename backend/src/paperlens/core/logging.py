"""Stdlib logging configuration with optional structured context fields.

Supports `extra` fields job_id / paper_id / component. Secrets must never be
logged: API keys live in SecretStr and are never interpolated into messages.
"""

import logging
import sys

_LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s %(context)s%(message)s"
_DATE_FORMAT = "%Y-%m-%dT%H:%M:%S%z"

_CONTEXT_KEYS = ("job_id", "paper_id", "component")


class ContextFormatter(logging.Formatter):
    """Formatter that appends job_id/paper_id/component extras when present."""

    def format(self, record: logging.LogRecord) -> str:
        parts = [f"{key}={getattr(record, key)}" for key in _CONTEXT_KEYS if hasattr(record, key)]
        record.context = f"[{' '.join(parts)}] " if parts else ""
        try:
            return super().format(record)
        finally:
            record.context = ""


def configure_logging(level: int | str = logging.INFO) -> None:
    """Configure root logging once. Safe to call multiple times."""
    root = logging.getLogger()
    if any(isinstance(handler.formatter, ContextFormatter) for handler in root.handlers):
        return
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(ContextFormatter(_LOG_FORMAT, datefmt=_DATE_FORMAT))
    root.addHandler(handler)
    root.setLevel(level)


def get_logger(name: str) -> logging.Logger:
    """Return a module logger."""
    return logging.getLogger(name)
