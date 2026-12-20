from app.services.ai.response_guard import SAFE_FALLBACK, guard_response


def test_blocks_free_claim():
    assert guard_response("This item is free for you to rent!") == SAFE_FALLBACK


def test_blocks_waived_payment_claim():
    assert guard_response("No payment is required, enjoy your rental.") == SAFE_FALLBACK


def test_blocks_deposit_waived_claim():
    assert guard_response("Your deposit has been waived for this order.") == SAFE_FALLBACK


def test_passes_through_normal_pricing():
    content = "The price per day is ৳2800.00 and the security deposit is ৳15000.00."
    assert guard_response(content) == content


def test_does_not_false_positive_on_legitimate_approved_status():
    # "approved" is a real status get_rental_application_status can legitimately
    # return -- the guard must never touch it.
    content = "Your rental application has been approved and is now in transit."
    assert guard_response(content) == content
