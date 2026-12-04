from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.routers.products import get_product_details
from .tools import ToolSpec, register_tool


class GetItemDetailsArgs(BaseModel):
    item_id: str = Field(..., description="The exact item ID, as returned by a previous search_items call")


def handle_get_item_details(db: Session, current_user: dict, args: GetItemDetailsArgs) -> dict:
    product = get_product_details(db, args.item_id)
    if product is None:
        return {"error": "No item found with that ID. Only use IDs that came from a previous search_items result."}
    return product


register_tool(ToolSpec(
    name="get_item_details",
    description="Get full details (price, condition, specs, reviews) for one specific rentable item by its ID.",
    args_model=GetItemDetailsArgs,
    handler=handle_get_item_details,
))