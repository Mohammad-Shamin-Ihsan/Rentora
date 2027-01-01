import pytest

from app.models import CargoShipment, ImportRequest, Notification, Product, Profile
from app.utils.auth_utils import create_access_token

TITLE = "Duplicate import test item"


@pytest.fixture
def admin_headers(db):
    admin = db.query(Profile).filter(Profile.email == "admin@rentora.com").one()
    return {"Authorization": f"Bearer {create_access_token({'sub': str(admin.id)})}"}


@pytest.fixture
def import_request(db, test_user_id):
    req = ImportRequest(
        customer_id=test_user_id, product_name=TITLE, preferred_rental_duration_days=3, estimated_budget=10000,
    )
    db.add(req)
    db.commit()
    req_id = req.id
    yield req_id
    db.query(Product).filter(Product.title == TITLE).delete()
    db.query(Notification).filter(Notification.message.contains(TITLE)).delete()
    db.query(ImportRequest).filter(ImportRequest.id == req_id).delete()
    db.commit()


async def test_import_is_approved_and_received_only_once(client, db, admin_headers, import_request):
    async def approve():
        return await client.patch(
            f"/api/admin/import-requests/{import_request}", headers=admin_headers, json={"status": "approved"}
        )

    assert (await approve()).status_code == 200
    assert (await approve()).status_code == 400
    shipment = db.query(CargoShipment).filter(CargoShipment.import_request_id == import_request).one()

    async def arrive():
        return await client.patch(
            f"/api/cargo/shipments/{shipment.id}", headers=admin_headers, json={"status": "arrived"}
        )

    assert (await arrive()).status_code == 200
    assert (await arrive()).status_code == 400
    assert db.query(Product).filter(Product.title == TITLE).count() == 1


async def test_request_can_be_approved_after_more_info(client, admin_headers, import_request):
    for status in ("more_info_needed", "approved"):
        resp = await client.patch(
            f"/api/admin/import-requests/{import_request}", headers=admin_headers, json={"status": status}
        )
        assert resp.status_code == 200
