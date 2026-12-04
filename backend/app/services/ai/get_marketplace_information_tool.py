from typing import Optional

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .tools import ToolSpec, register_tool

# Each entry is a plain factual statement of how Rentora actually works today,
# taken directly from the implemented business logic (bookings.py, warehouse.py,
# imports.py) — nothing here is invented or aspirational.
MARKETPLACE_TOPICS: dict[str, str] = {
    "renting": (
        "To rent an item, pick your start and end date on the product page. The total cost is "
        "calculated server-side as: (daily rental price x number of days) + 5% tax + a refundable "
        "security deposit. The rental fee and tax are charged immediately; the security deposit is "
        "held in escrow until the item is returned."
    ),
    "payments_and_deposits": (
        "Rentora uses mock escrow payments (no real money moves) with a full audit trail. The "
        "security deposit sits in escrow for the duration of the rental. After the item is returned "
        "and inspected, any late fee or damage penalty is deducted from that deposit before the "
        "remainder is refunded. All amounts are in Bangladeshi Taka (৳)."
    ),
    "late_fees_and_damage": (
        "If an item is returned late, a late fee is charged equal to (daily rental price x number "
        "of late days). If the warehouse inspection finds damage, an admin-entered damage penalty is "
        "also applied. Both are deducted from the held security deposit, and a booking can only be "
        "inspected once."
    ),
    "becoming_a_seller": (
        "Any customer can become a seller and list their own items for rent. Sellers manage their "
        "own listings' availability (Available / Under Maintenance). Once an item has an active "
        "booking, it shows as read-only 'Rented' until it's returned."
    ),
    "import_on_demand": (
        "If an item isn't in the catalog, a customer can submit an 'Import on Demand' request. An "
        "admin reviews and approves or rejects it; if approved, a cargo manager tracks the shipment "
        "through purchased -> in_transit -> customs_cleared -> arrived. Once it arrives, the item is "
        "automatically added to the bookable catalog, owned by the platform."
    ),
    "booking_status": (
        "A booking moves through this status order: pending -> confirmed -> active -> late "
        "(if not returned on time) -> completed, or it can be cancelled before it's active."
    ),
}


class GetMarketplaceInformationArgs(BaseModel):
    topic: Optional[str] = Field(
        None,
        description=(
            "One of: renting, payments_and_deposits, late_fees_and_damage, becoming_a_seller, "
            "import_on_demand, booking_status. Omit to get all topics."
        ),
    )


def handle_get_marketplace_information(
    db: Session, current_user: dict, args: GetMarketplaceInformationArgs
) -> dict:
    if args.topic is None:
        return dict(MARKETPLACE_TOPICS)
    if args.topic not in MARKETPLACE_TOPICS:
        return {"error": f"Unknown topic '{args.topic}'. Valid topics: {', '.join(MARKETPLACE_TOPICS)}"}
    return {args.topic: MARKETPLACE_TOPICS[args.topic]}


register_tool(ToolSpec(
    name="get_marketplace_information",
    description="Get factual information about how Rentora's rental process, payments, or policies actually work.",
    args_model=GetMarketplaceInformationArgs,
    handler=handle_get_marketplace_information,
))
