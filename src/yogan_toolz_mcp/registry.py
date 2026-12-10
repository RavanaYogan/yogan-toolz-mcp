"""Collects tool definitions per category and turns known failures into clean MCP tool errors."""

import functools
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from mcp.server.mcpserver.exceptions import ToolError

from yogan_toolz_mcp.core.services.validation_service import OutputValidationError, ValidationError
from yogan_toolz_mcp.runner import ToolResult, call_scope

logger = logging.getLogger(__name__)

ToolFunction = Callable[..., ToolResult]


@dataclass(frozen=True)
class ToolSpec:
    """One MCP tool: the function plus what the client is told about it."""

    function: ToolFunction
    name: str
    title: str
    category: str
    description: str
    networked: bool = False


def guarded(function: ToolFunction) -> ToolFunction:
    """Run a tool inside its own scratch scope and report expected failures as ToolError."""

    @functools.wraps(function)
    def wrapper(*args: Any, **kwargs: Any) -> ToolResult:
        try:
            with call_scope():
                return function(*args, **kwargs)
        except ToolError:
            raise
        except (ValidationError, OutputValidationError) as exception:
            raise ToolError(str(exception)) from exception
        except Exception as exception:
            logger.exception("%s failed unexpectedly", function.__name__)
            raise ToolError(
                f"Unexpected failure ({exception.__class__.__name__}): {exception}"
            ) from exception

    return wrapper


@dataclass
class ToolRegistry:
    """The tools of one category, in the order they are declared."""

    category: str
    specs: list[ToolSpec] = field(default_factory=list)

    def tool(
        self, *, name: str, title: str, description: str, networked: bool = False
    ) -> Callable[[ToolFunction], ToolFunction]:
        """Register the decorated function as an MCP tool of this category."""

        def decorator(function: ToolFunction) -> ToolFunction:
            self.specs.append(
                ToolSpec(
                    function=guarded(function),
                    name=name,
                    title=title,
                    category=self.category,
                    description=description,
                    networked=networked,
                )
            )
            return function

        return decorator
