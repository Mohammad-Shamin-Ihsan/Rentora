from dataclasses import dataclass
from typing import Callable
from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from app.utils.log_performer import log_performer


ToolHandler = Callable[[Session, dict, BaseModel], dict]


@dataclass
class ToolSpec:
    name: str
    description: str
    args_model: type[BaseModel]
    handler: ToolHandler


TOOL_REGISTRY: dict[str, ToolSpec] = {}

# Shared by every tool that looks up one item by id, so "it doesn't exist" is
# reported the same way everywhere instead of each tool inventing its own text.
ITEM_NOT_FOUND_ERROR = "No item found with that ID. Only use IDs that came from a previous search_items result."


def register_tool(spec: ToolSpec) -> None:
    TOOL_REGISTRY[spec.name] = spec


def get_tool_definitions() -> list[dict]:
    """The JSON shape Ollama's `tools` parameter expects — built straight from each
    tool's own Pydantic model, so the schema we advertise can never drift out of
    sync with the schema we actually validate against."""
    return [
        {
            "type": "function",
            "function": {
                "name": spec.name,
                "description": spec.description,
                "parameters": spec.args_model.model_json_schema(),
            },
        }
        for spec in TOOL_REGISTRY.values()
    ]


@log_performer
def execute_tool_call(db: Session, current_user: dict, name: str, raw_arguments: dict) -> dict:
    spec = TOOL_REGISTRY.get(name)
    if spec is None:
        return {"error": f"Unknown tool: {name}"}

    try:
        args = spec.args_model.model_validate(raw_arguments)
    except ValidationError as exc:
        return {"error": f"Invalid arguments: {exc}"}

    try:
        return spec.handler(db, current_user, args)
    except Exception:
        return {"error": f"The {name} tool failed unexpectedly. Please try again."}