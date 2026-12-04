from typing import Optional
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.routers.products import search_products
from .tools import ToolSpec, register_tool


class SearchItemsArgs(BaseModel):
    category:          Optional[str]   = Field(None, description="e.g. camera, bicycle, furniture")
    brand:              Optional[str]   = None
    min_price_per_day:  Optional[float] = Field(None, ge=0)
    max_price_per_day:  Optional[float] = Field(None, ge=0)
    condition:          Optional[str]   = None
    keyword:            Optional[str]   = Field(None, description="free-text search term")


def handle_search_items(db: Session, current_user: dict, args: SearchItemsArgs) -> dict:
    return search_products(
        db,
        category=args.category,
        brand=args.brand,
        min_price=args.min_price_per_day,
        max_price=args.max_price_per_day,
        condition=args.condition,
        search=args.keyword,
        status="available",
        limit=5,
    )


register_tool(ToolSpec(
    name="search_items",
    description="Search rentable marketplace items by category, brand, price range, or keyword. Only returns items currently available to rent.",
    args_model=SearchItemsArgs,
    handler=handle_search_items,
))