"""Cross-tenant IDOR / data-leak probes using two throwaway tenants.

Tenant A = victim, Tenant B = attacker. No seeded data is touched.
"""
import uuid

import pytest

from conftest import API, new_session, purge_tenant, signup_tenant


@pytest.fixture(scope="class")
def tenants():
    tok_a, _, acc_a, creds_a = signup_tenant("VICTIM")
    tok_b, _, acc_b, creds_b = signup_tenant("ATTACKER")
    a, b = new_session(tok_a), new_session(tok_b)
    # Victim data: 1 vehicle + 1 refuel + 1 service log + 1 service bill
    v = a.post(f"{API}/vehicles", json={"number": f"QA{uuid.uuid4().hex[:6].upper()}", "name": "Victim Car", "fuel_type": "Petrol"}, timeout=60)
    assert v.status_code == 200, v.text[:300]
    vid = v.json()["id"]
    rf = a.post(f"{API}/refuels", json={"vehicle_id": vid, "odometer": 1000, "litres": 10, "rate": 100, "amount": 1000}, timeout=60)
    assert rf.status_code == 200, rf.text[:300]
    rid = rf.json()["id"]
    rf2 = a.post(f"{API}/refuels", json={"vehicle_id": vid, "odometer": 1400, "litres": 10, "rate": 100, "amount": 1000}, timeout=60)
    assert rf2.status_code == 200, rf2.text[:300]
    log = a.post(f"{API}/service-logs", json={"vehicle_id": vid, "kind": "routine", "date": "2026-01-05", "odometer": 1200, "cost": 500, "notes": "QA"}, timeout=60)
    bill = a.post(f"{API}/service-bills", json={"vehicle_id": vid, "date": "2026-01-06", "total_amount": 900, "vendor": "QA Garage"}, timeout=60)
    assert bill.status_code == 200, bill.text[:300]
    ctx = {
        "a": a, "b": b, "vid": vid, "rid": rid,
        "log_id": log.json().get("id") if log.status_code == 200 else None,
        "bill_id": bill.json().get("id") if bill.status_code == 200 else None,
        "creds_a": creds_a, "creds_b": creds_b, "tok_a": tok_a, "tok_b": tok_b,
    }
    yield ctx
    purge_tenant(tok_a, creds_a["email"])
    purge_tenant(tok_b, creds_b["email"])


class TestCrossTenantWrites:
    def test_refuel_update_by_other_tenant(self, tenants):
        b, rid = tenants["b"], tenants["rid"]
        r = b.put(f"{API}/refuels/{rid}", json={"amount": 1}, timeout=60)
        assert r.status_code in (403, 404), f"cross-tenant refuel UPDATE allowed ({r.status_code})"

    def test_refuel_delete_by_other_tenant(self, tenants):
        a, b = tenants["a"], tenants["b"]
        fresh = a.post(f"{API}/refuels", json={"vehicle_id": tenants["vid"], "odometer": 2000, "litres": 5, "rate": 100, "amount": 500}, timeout=60)
        assert fresh.status_code == 200, fresh.text[:200]
        rid = fresh.json()["id"]
        r = b.delete(f"{API}/refuels/{rid}", timeout=60)
        still = any(x["id"] == rid for x in a.get(f"{API}/refuels", timeout=60).json())
        assert r.status_code in (403, 404) and still, (
            f"cross-tenant refuel DELETE allowed ({r.status_code}); victim refuel present={still}"
        )

    def test_service_bill_update_delete_by_other_tenant(self, tenants):
        if not tenants["bill_id"]:
            pytest.skip("service bill not created")
        b, bid = tenants["b"], tenants["bill_id"]
        u = b.put(f"{API}/service-bills/{bid}", json={"total_amount": 1}, timeout=60)
        d = b.delete(f"{API}/service-bills/{bid}", timeout=60)
        assert u.status_code in (403, 404), f"cross-tenant bill UPDATE allowed ({u.status_code})"
        assert d.status_code in (403, 404), f"cross-tenant bill DELETE allowed ({d.status_code})"

    def test_service_log_delete_by_other_tenant(self, tenants):
        if not tenants["log_id"]:
            pytest.skip("service log not created")
        b, lid = tenants["b"], tenants["log_id"]
        r = b.delete(f"{API}/service-logs/{lid}", timeout=60)
        assert r.status_code in (403, 404), f"cross-tenant service-log DELETE allowed ({r.status_code})"

    def test_vehicle_update_by_other_tenant(self, tenants):
        b, vid = tenants["b"], tenants["vid"]
        r = b.put(f"{API}/vehicles/{vid}", json={"number": f"QA{uuid.uuid4().hex[:6].upper()}", "name": "PWNED", "fuel_type": "Diesel"}, timeout=60)
        assert r.status_code in (403, 404), f"cross-tenant vehicle UPDATE allowed ({r.status_code})"

    def test_zz_vehicle_delete_by_other_tenant(self, tenants):
        """Runs last — a successful cross-tenant delete cascades into refuels."""
        b, a, vid = tenants["b"], tenants["a"], tenants["vid"]
        r = b.delete(f"{API}/vehicles/{vid}", timeout=60)
        still_there = any(v["id"] == vid for v in a.get(f"{API}/vehicles", timeout=60).json())
        assert r.status_code in (403, 404) and still_there, (
            f"cross-tenant vehicle DELETE allowed ({r.status_code}); victim vehicle present={still_there}"
        )


class TestCrossTenantReads:
    def test_economy_report_of_other_tenant_vehicle(self, tenants):
        b, vid = tenants["b"], tenants["vid"]
        r = b.get(f"{API}/reports/economy/{vid}", timeout=60)
        if r.status_code == 200:
            body = r.json()
            leaked = [k for k, v in (body.get("averages") or {}).items() if (v or {}).get("count")]
            assert not body.get("trend") and not leaked, (
                f"cross-tenant economy data leaked (averages populated for {leaked}): {str(body)[:250]}"
            )
        else:
            assert r.status_code in (403, 404)

    def test_timeline_of_other_tenant_vehicle(self, tenants):
        b, vid = tenants["b"], tenants["vid"]
        r = b.get(f"{API}/reports/vehicle-timeline/{vid}", timeout=60)
        if r.status_code == 200:
            body = r.json()
            items = body.get("events") or body.get("items") or []
            assert not items, f"cross-tenant timeline data leaked ({len(items)} rows)"
        else:
            assert r.status_code in (403, 404)

    def test_service_summary_of_other_tenant_vehicle(self, tenants):
        b, vid = tenants["b"], tenants["vid"]
        r = b.get(f"{API}/reports/vehicle-service-summary/{vid}", timeout=60)
        if r.status_code == 200:
            body = r.json()
            total = body.get("total_cost") or body.get("total") or body.get("bill_total") or 0
            assert not total, f"cross-tenant service summary leaked: {str(body)[:250]}"
        else:
            assert r.status_code in (403, 404)

    def test_documents_list_of_other_tenant_vehicle(self, tenants):
        b, vid = tenants["b"], tenants["vid"]
        r = b.get(f"{API}/vehicles/{vid}/documents", timeout=60)
        assert r.status_code == 404 or r.json() == [], f"cross-tenant documents visible ({r.status_code})"

    def test_refuel_create_against_other_tenant_vehicle(self, tenants):
        b, vid = tenants["b"], tenants["vid"]
        r = b.post(f"{API}/refuels", json={"vehicle_id": vid, "odometer": 5, "litres": 1, "rate": 100, "amount": 100}, timeout=60)
        assert r.status_code in (400, 403, 404), f"refuel created against another tenant's vehicle ({r.status_code})"

    def test_members_list_is_tenant_scoped(self, tenants):
        a, b = tenants["a"], tenants["b"]
        ma = {m["email"] for m in a.get(f"{API}/members", timeout=60).json()}
        mb = {m["email"] for m in b.get(f"{API}/members", timeout=60).json()}
        assert not (ma & mb) and len(ma) == 1 and len(mb) == 1
