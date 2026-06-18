"""Coupon metadata must not carry to a new entitlement without an explicit coupon on checkout."""
from app.services.plan_snapshot import (
    _clear_coupon_fields,
    _merge_checkout_fields_from_previous_snapshot,
    build_plan_snapshot_dict,
)


def test_merge_does_not_copy_coupon_on_new_entitlement():
    new_snap = {"entitlement_id": "new-eid", "plan_slug": "paid-pack"}
    prev = {
        "entitlement_id": "old-eid",
        "checkout_coupon_id": "11111111-1111-1111-1111-111111111111",
        "checkout_coupon_code": "SAVE10",
        "checkout_promo_code_entered": "SAVE10",
    }
    _merge_checkout_fields_from_previous_snapshot(new_snap, prev, new_entitlement=True)
    assert "checkout_coupon_id" not in new_snap
    assert "checkout_coupon_code" not in new_snap
    assert "checkout_promo_code_entered" not in new_snap


def test_merge_preserves_coupon_on_same_entitlement_resync():
    new_snap = {"entitlement_id": "same-eid", "plan_slug": "paid-pack"}
    prev = {
        "entitlement_id": "same-eid",
        "checkout_coupon_id": "11111111-1111-1111-1111-111111111111",
        "checkout_coupon_code": "SAVE10",
    }
    _merge_checkout_fields_from_previous_snapshot(new_snap, prev, new_entitlement=False)
    assert new_snap["checkout_coupon_id"] == prev["checkout_coupon_id"]
    assert new_snap["checkout_coupon_code"] == prev["checkout_coupon_code"]


def test_clear_coupon_fields():
    snap = {"checkout_coupon_id": "x", "plan_slug": "a"}
    _clear_coupon_fields(snap)
    assert "checkout_coupon_id" not in snap
    assert snap["plan_slug"] == "a"
