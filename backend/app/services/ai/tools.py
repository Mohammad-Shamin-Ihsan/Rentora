from dataclasses import dataclass
from typing import Callable
from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session


ToolHandler = Callable[[Session, dict, BaseModel], dict]


@dataclass
class ToolSpec:
    name: str
    description: str
    args_model: type[BaseModel]
    handler: ToolHandler


TOOL_REGISTRY: dict[str, ToolSpec] = {}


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


def execute_tool_call(db: Session, current_user: dict, name: str, raw_arguments: dict) -> dict:
    spec = TOOL_REGISTRY.get(name)
    if spec is None:
        return {"error": f"Unknown tool: {name}"}

    try:
        args = spec.args_model.model_validate(raw_arguments)
    except ValidationError as exc:
        return {"error": f"Invalid arguments: {exc}"}

    return spec.handler(db, current_user, args)