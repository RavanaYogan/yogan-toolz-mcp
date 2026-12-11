"""Keeps file paths out of the stderr log unless the operator asks for DEBUG detail."""

import logging

SDK_TOOL_FAILURE_MESSAGE = "Tool %r failed: %r"


class PathRedactingFilter(logging.Filter):
    """Drop error text and tracebacks, which can carry file paths, from log records.

    The client still receives the full error; only the stderr log is trimmed.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        if record.msg == SDK_TOOL_FAILURE_MESSAGE and isinstance(record.args, tuple) and record.args:
            record.msg = "Tool %r failed (error text sent to the client only)"
            record.args = record.args[:1]
        if record.exc_info and record.exc_info[1] is not None:
            exception_name = type(record.exc_info[1]).__name__
            record.msg = f"{record.msg} ({exception_name}; --log-level DEBUG shows the traceback)"
            record.exc_info = None
            record.exc_text = None
        return True


def install(log_level: str) -> None:
    """Attach the filter to every root handler, except at DEBUG, where full detail is wanted."""
    if log_level == "DEBUG":
        return
    for handler in logging.getLogger().handlers:
        handler.addFilter(PathRedactingFilter())
