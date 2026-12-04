from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.routers.products import get_product_details
from .tools import ToolSpec, register_tool


class CompareItemsArgs(BaseModel):
    item_ids: list[str] = Field(
        ..., min_length=2, max_length=5,
        description="2 to 5 exact item IDs, as returned by search_items, to compare"
    )


def handle_compare_items(db: Session, current_user: dict, args: CompareItemsArgs) -> dict:
    items = []
    not_found = []

    for item_id in args.item_ids:
        product = get_product_details(db, item_id)
        if product is None:
            not_found.append(item_id)
        else:
            items.append(product)

    return {"items": items, "not_found": not_found}


register_tool(ToolSpec(
    name="compare_items",
    description="Compare 2 to 5 specific rentable items side by side using their real, current details.",
    args_model=CompareItemsArgs,
    handler=handle_compare_items,
))
