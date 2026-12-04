from datetime import date
from typing import Optional

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.routers.products import product_exists, get_product_availability_data
from .tools import ToolSpec, register_tool, ITEM_NOT_FOUND_ERROR


class CheckItemAvailabilityArgs(BaseModel):
    item_id:    str = Field(..., description="The exact item ID, as returned by search_items")
    start_date: Optional[date] = Field(None, description="Requested rental start date, YYYY-MM-DD")
    end_date:   Optional[date] = Field(None, description="Requested rental end date, YYYY-MM-DD")


def _ranges_overlap(a_start: date, a_end: date, b_start: str, b_end: str) -> bool:
    return a_start <= date.fromisoformat(b_end) and date.fromisoformat(b_start) <= a_end


def handle_check_item_availability(db: Session, current_user: dict, args: CheckItemAvailabilityArgs) -> dict:
    # A nonexistent item_id would otherwise just match zero bookings and come back
    # "available" by default — confirm the item is real before saying anything about it.
    if not product_exists(db, args.item_id):
        return {"error": ITEM_NOT_FOUND_ERROR}

    availability = get_product_availability_data(db, args.item_id)
    if availability is None:
        return {"error": "Could not check availability for this item right now. Please try again."}
    blocked_dates = availability["blocked_dates"]

    if args.start_date is None or args.end_date is None:
        return {
            "item_id":       args.item_id,
            "blocked_dates": blocked_dates,
        }

    conflicts = [
        b for b in blocked_dates
        if _ranges_overlap(args.start_date, args.end_date, b["start"], b["end"])
    ]

    return {
        "item_id":           args.item_id,
        "requested_start":   str(args.start_date),
        "requested_end":     str(args.end_date),
        "available":         len(conflicts) == 0,
        "conflicting_dates": conflicts,
    }


register_tool(ToolSpec(
    name="check_item_availability",
    description=(
        "Check whether a specific item is free during a date range. "
        "If start_date/end_date are omitted, returns all currently blocked date ranges instead."
    ),
    args_model=CheckItemAvailabilityArgs,
    handler=handle_check_item_availability,
))
