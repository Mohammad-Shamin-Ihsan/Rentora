from typing import Optional

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.routers.imports import get_import_requests_for_customer
from .tools import ToolSpec, register_tool


class GetRentalApplicationStatusArgs(BaseModel):
    request_id: Optional[str] = Field(
        None, description="A specific import request ID to look up. Omit to list all of the user's requests."
    )


def handle_get_rental_application_status(
    db: Session, current_user: dict, args: GetRentalApplicationStatusArgs
) -> dict:
    if not current_user or "id" not in current_user:
        return {"error": "You need to be logged in to check a rental application's status."}

    # Always scoped to the authenticated user's own id — never to anything the model
    # or the request payload supplies, so one user can never read another user's requests.
    requests = get_import_requests_for_customer(db, current_user["id"])

    if args.request_id is None:
        return {"requests": requests}

    match = next((r for r in requests if str(r["id"]) == args.request_id), None)
    if match is None:
        return {"error": "No matching request found for this user."}
    return {"request": match}


register_tool(ToolSpec(
    name="get_rental_application_status",
    description=(
        "Get the status of the current user's own 'Import on Demand' request(s) — "
        "whether they've been approved, and their shipment tracking status if so."
    ),
    args_model=GetRentalApplicationStatusArgs,
    handler=handle_get_rental_application_status,
))
