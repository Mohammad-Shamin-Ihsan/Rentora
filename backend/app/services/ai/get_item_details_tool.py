from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.routers.products import get_product_details
from .tools import ToolSpec, register_tool, ITEM_NOT_FOUND_ERROR


class GetItemDetailsArgs(BaseModel):
    item_id: str = Field(..., description="The exact item ID, as returned by a previous search_items call")


def handle_get_item_details(db: Session, current_user: dict, args: GetItemDetailsArgs) -> dict:
    product = get_product_details(db, args.item_id)
    if product is None:
        return {"error": ITEM_NOT_FOUND_ERROR}
    return product


register_tool(ToolSpec(
    name="get_item_details",
    description="Get full details (price, condition, specs, reviews) for one specific rentable item by its ID.",
    args_model=GetItemDetailsArgs,
    handler=handle_get_item_details,
))