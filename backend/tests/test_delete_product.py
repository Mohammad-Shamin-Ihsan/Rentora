from datetime import date

import pytest

from app.models import Booking, Product, Profile
from app.utils.auth_utils import create_access_token


@pytest.fixture
def seller(db):
    profile = Profile(full_name="Test Seller", email="delete-product-seller@example.com", password_hash="x", role="seller")
    db.add(profile)
    db.commit()
    yield profile
    db.query(Product).filter(Product.seller_id == profile.id).delete()
    db.delete(profile)
    db.commit()


@pytest.fixture
def product(db, seller):
    row = Product(seller_id=seller.id, title="Test camera", rental_price_per_day=100, security_deposit=500)
    db.add(row)
    db.commit()
    return row.id


async def delete(client, seller, product_id):
    headers = {"Authorization": f"Bearer {create_access_token({'sub': str(seller.id)})}"}
    return await client.delete(f"/api/sellers/products/{product_id}", headers=headers)


async def test_product_with_bookings_cannot_be_deleted(client, db, seller, product, test_user_id):
    booking = Booking(
        product_id=product, customer_id=test_user_id, start_date=date.today(), end_date=date.today(),
        total_rental_fee=100, tax=5, security_deposit=500, total_amount=605, status="active",
    )
    db.add(booking)
    db.commit()

    resp = await delete(client, seller, product)

    assert resp.status_code == 400
    assert db.query(Booking).filter(Booking.product_id == product).count() == 1


async def test_product_without_bookings_can_be_deleted(client, db, seller, product):
    resp = await delete(client, seller, product)

    assert resp.status_code == 200
    assert db.query(Product).filter(Product.id == product).count() == 0
