"""The stderr log keeps file paths out of tool failures unless DEBUG detail is asked for."""

import io
import logging
from collections.abc import Iterator

import pytest
from helpers import error_text, output_of

from yogan_toolz_mcp import log_privacy

pytestmark = pytest.mark.anyio


@pytest.fixture
def captured_log() -> Iterator[io.StringIO]:
    """A root handler with the privacy filter, the way main() sets up stderr."""
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
    handler.addFilter(log_privacy.PathRedactingFilter())
    root_logger = logging.getLogger()
    previous_level = root_logger.level
    root_logger.addHandler(handler)
    root_logger.setLevel(logging.INFO)
    yield stream
    root_logger.removeHandler(handler)
    root_logger.setLevel(previous_level)


async def test_failed_tools_keep_paths_out_of_the_log(call_tool, workspace, captured_log):
    source = workspace("pdf")
    protected = output_of(await call_tool("protect_pdf", {"input_path": str(source), "password": "hunter22"}))
    wrong_password = await call_tool("unlock_pdf", {"input_path": str(protected), "password": "wrong"})
    missing_file = await call_tool("compress_pdf", {"input_path": str(source.parent / "secret plans.pdf")})

    assert "password" in error_text(wrong_password)
    assert "secret plans.pdf" in error_text(missing_file)
    log_text = captured_log.getvalue()
    assert "unlock_pdf failed" in log_text
    assert "Traceback" not in log_text
    assert str(source.parent) not in log_text
    assert "secret plans" not in log_text


def test_filter_trims_sdk_failure_message_and_traceback():
    record = logging.LogRecord(
        "mcp",
        logging.INFO,
        __file__,
        1,
        log_privacy.SDK_TOOL_FAILURE_MESSAGE,
        ("compress_pdf", "Input not found: /home/me/taxes.pdf"),
        None,
    )
    log_privacy.PathRedactingFilter().filter(record)
    assert record.getMessage() == "Tool 'compress_pdf' failed (error text sent to the client only)"

    try:
        raise FileNotFoundError("/home/me/taxes.pdf")
    except FileNotFoundError as exception:
        failure = logging.LogRecord(
            "core",
            logging.ERROR,
            __file__,
            1,
            "%s failed",
            ("compress_pdf",),
            (type(exception), exception, exception.__traceback__),
        )
    log_privacy.PathRedactingFilter().filter(failure)
    assert failure.exc_info is None
    assert "taxes" not in logging.Formatter().format(failure)
    assert "FileNotFoundError" in failure.getMessage()


def test_debug_level_keeps_full_detail():
    root_logger = logging.getLogger()
    handler = logging.StreamHandler(io.StringIO())
    root_logger.addHandler(handler)
    try:
        log_privacy.install("DEBUG")
        assert handler.filters == []
        log_privacy.install("INFO")
        assert any(isinstance(item, log_privacy.PathRedactingFilter) for item in handler.filters)
    finally:
        root_logger.removeHandler(handler)
