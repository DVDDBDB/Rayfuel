"""Iteration-12 regression: additional cross-tenant IDOR probes for endpoints not
exercised in iteration 11 (service-requests lifecycle, documents PATCH/DELETE,
/files/{path}, service-bill receipt upload, weekly-recap, service-reminders,
duplicate plate across tenants, account/delete subscription cleanup).

Tenant A = victim, Tenant B = attacker.
"""
import base64
import uuid

import pytest
import requests

from conftest import API, SUPER_ADMIN, login, new_session, purge_tenant, signup_tenant

# 1x1 PNG
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAFAAH/q842iQAAAABJRU5ErkJggg=="
)


def _plate():
    return f"QA{uuid.uuid4().hex[:6].upper()}"


@pytest.fixture(scope="class")
def env():
    tok_a, user_a, acc_a, creds_a = signup_tenant("VICT2")
    tok_b, user_b, acc_b, creds_b = signup_tenant("ATTK2")
    a, b = new_session(tok_a), new_session(tok_b)

    v = a.post(f"{API}/vehicles", json={"number": _plate(), "name": "Victim Car", "fuel_type": "Petrol"}, timeout=60)
    assert v.status_code == 200, v.text[:300]
    vid = v.json()["id"]
    vb = b.post(f"{API}/vehicles", json={"number": _plate(), "name": "Attacker Car", "fuel_type": "Petrol"}, timeout=60)
    assert vb.status_code == 200, vb.text[:300]
    vid_b = vb.json()["id"]

    # victim refuels (2 so economy/recap has data)
    r1 = a.post(f"{API}/refuels", json={"vehicle_id": vid, "odometer": 1000, "litres": 10, "rate": 100, "amount": 1000}, timeout=60)
    r2 = a.post(f"{API}/refuels", json={"vehicle_id": vid, "odometer": 1500, "litres": 10, "rate": 100, "amount": 1000}, timeout=60)
    assert r1.status_code == 200 and r2.status_code == 200, (r1.text[:200], r2.text[:200])
    rid = r1.json()["id"]

    # victim refuel receipt -> a file path
    up = requests.post(
        f"{API}/refuels/{rid}/receipt",
        files={"file": ("r.png", PNG, "image/png")},
        headers={"Authorization": a.headers["Authorization"]},
        timeout=90,
    )
    receipt_path = up.json().get("receipt_path") if up.status_code == 200 else None

    # victim service request (pending)
    sr = a.post(f"{API}/service-requests", json={"vehicle_id": vid, "kind": "routine", "odometer": 1600}, timeout=60)
    assert sr.status_code == 200, sr.text[:300]
    sr_id = sr.json()["id"]
    sr2 = a.post(f"{API}/service-requests", json={"vehicle_id": vid, "kind": "repair", "odometer": 1650, "reason": "brakes"}, timeout=60)
    sr2_id = sr2.json()["id"] if sr2.status_code == 200 else None

    # victim service bill
    bill = a.post(f"{API}/service-bills", json={"vehicle_id": vid, "date": "2026-01-06", "total_amount": 900, "vendor": "QA Garage"}, timeout=60)
    assert bill.status_code == 200, bill.text[:300]
    bill_id = bill.json()["id"]

    # victim service log
    log = a.post(f"{API}/service-logs", json={"vehicle_id": vid, "kind": "routine", "date": "2026-01-05", "odometer": 1200, "cost": 500}, timeout=60)
    log_id = log.json().get("id") if log.status_code == 200 else None

    # victim vehicle document (upload, OCR best-effort)
    doc = requests.post(
        f"{API}/vehicles/{vid}/documents/upload",
        params={"doc_type": "rc"},
        files={"file": ("rc.png", PNG, "image/png")},
        headers={"Authorization": a.headers["Authorization"]},
        timeout=180,
    )
    doc_id = doc.json().get("id") if doc.status_code == 200 else None
    doc_path = doc.json().get("file_path") if doc.status_code == 200 else None

    ctx = {
        "a": a, "b": b, "vid": vid, "vid_b": vid_b, "rid": rid,
        "sr_id": sr_id, "sr2_id": sr2_id, "bill_id": bill_id, "log_id": log_id,
        "doc_id": doc_id, "doc_path": doc_path, "receipt_path": receipt_path,
        "plate_a": v.json()["number"],
        "tok_a": tok_a, "tok_b": tok_b, "creds_a": creds_a, "creds_b": creds_b,
        "acc_a": (acc_a or {}).get("id"), "acc_b": (acc_b or {}).get("id"),
        "doc_status": doc.status_code, "upload_status": up.status_code,
    }
    yield ctx
    purge_tenant(tok_a, creds_a["email"])
    purge_tenant(tok_b, creds_b["email"])


class TestServiceRequestIsolation:
    def test_cross_tenant_approve(self, env):
        r = env["b"].post(f"{API}/service-requests/{env['sr_id']}/approve", json={"admin_note": "pwn"}, timeout=60)
        assert r.status_code == 404, f"cross-tenant approve allowed ({r.status_code})"

    def test_cross_tenant_reject(self, env):
        r = env["b"].post(f"{API}/service-requests/{env['sr_id']}/reject", json={"admin_note": "pwn"}, timeout=60)
        assert r.status_code == 404, f"cross-tenant reject allowed ({r.status_code})"

    def test_cross_tenant_complete(self, env):
        r = env["b"].post(f"{API}/service-requests/{env['sr_id']}/complete", timeout=60)
        assert r.status_code == 404, f"cross-tenant complete allowed ({r.status_code})"

    def test_cross_tenant_delete(self, env):
        if not env["sr2_id"]:
            pytest.skip("second service request not created")
        r = env["b"].delete(f"{API}/service-requests/{env['sr2_id']}", timeout=60)
        assert r.status_code == 404, f"cross-tenant service-request DELETE allowed ({r.status_code})"
        # still visible to the victim
        ids = {x["id"] for x in env["a"].get(f"{API}/service-requests", timeout=60).json()}
        assert env["sr2_id"] in ids

    def test_create_against_other_tenant_vehicle(self, env):
        r = env["b"].post(f"{API}/service-requests", json={"vehicle_id": env["vid"], "kind": "routine", "odometer": 10}, timeout=60)
        assert r.status_code == 400, f"service request created on foreign vehicle ({r.status_code})"

    def test_same_tenant_approve_then_complete_works(self, env):
        a, rid = env["a"], env["sr_id"]
        ap = a.post(f"{API}/service-requests/{rid}/approve", json={"admin_note": "ok"}, timeout=60)
        assert ap.status_code == 200, ap.text[:300]
        cp = a.post(f"{API}/service-requests/{rid}/complete", timeout=60)
        assert cp.status_code == 200, cp.text[:300]
        doc = next(x for x in a.get(f"{API}/service-requests", timeout=60).json() if x["id"] == rid)
        assert doc["status"] == "completed"


class TestDocumentAndFileIsolation:
    def test_document_upload_succeeded(self, env):
        assert env["doc_status"] == 200, f"victim document upload failed ({env['doc_status']})"

    def test_cross_tenant_document_patch(self, env):
        if not env["doc_id"]:
            pytest.skip("no document")
        r = env["b"].patch(f"{API}/documents/{env['doc_id']}", json={"ocr_summary": "pwned"}, timeout=60)
        assert r.status_code == 404, f"cross-tenant document PATCH allowed ({r.status_code})"

    def test_cross_tenant_document_delete(self, env):
        if not env["doc_id"]:
            pytest.skip("no document")
        r = env["b"].delete(f"{API}/documents/{env['doc_id']}", timeout=60)
        assert r.status_code == 404, f"cross-tenant document DELETE allowed ({r.status_code})"
        left = env["a"].get(f"{API}/vehicles/{env['vid']}/documents", timeout=60).json()
        assert any(d["id"] == env["doc_id"] for d in left), "victim document was deleted cross-tenant"

    def test_cross_tenant_file_access(self, env):
        if not env["receipt_path"]:
            pytest.skip(f"receipt upload failed ({env['upload_status']})")
        r = env["b"].get(f"{API}/files/{env['receipt_path']}", timeout=60)
        assert r.status_code == 404, f"cross-tenant file read allowed ({r.status_code})"

    def test_cross_tenant_document_file_access(self, env):
        if not env["doc_path"]:
            pytest.skip("no document path")
        r = env["b"].get(f"{API}/files/{env['doc_path']}", timeout=60)
        assert r.status_code == 404, f"cross-tenant document file read allowed ({r.status_code})"

    def test_owner_can_read_own_file(self, env):
        if not env["receipt_path"]:
            pytest.skip("receipt upload failed")
        r = env["a"].get(f"{API}/files/{env['receipt_path']}", timeout=60)
        assert r.status_code == 200, f"owner cannot read own file ({r.status_code}) {r.text[:200]}"

    def test_same_tenant_document_patch_works(self, env):
        if not env["doc_id"]:
            pytest.skip("no document")
        r = env["a"].patch(f"{API}/documents/{env['doc_id']}", json={"ocr_summary": "QA summary"}, timeout=60)
        assert r.status_code == 200, r.text[:300]
        assert r.json()["ocr_summary"] == "QA summary"


class TestBillReceiptIsolation:
    def test_cross_tenant_bill_receipt_upload(self, env):
        r = requests.post(
            f"{API}/service-bills/{env['bill_id']}/receipt",
            files={"file": ("b.png", PNG, "image/png")},
            headers={"Authorization": env["b"].headers["Authorization"]},
            timeout=90,
        )
        assert r.status_code == 404, f"cross-tenant bill receipt upload allowed ({r.status_code})"

    def test_same_tenant_bill_receipt_upload_works(self, env):
        r = requests.post(
            f"{API}/service-bills/{env['bill_id']}/receipt",
            files={"file": ("b.png", PNG, "image/png")},
            headers={"Authorization": env["a"].headers["Authorization"]},
            timeout=90,
        )
        assert r.status_code == 200, r.text[:300]
        assert r.json().get("bill_path")


class TestReportScoping:
    def test_economy_averages_not_leaked(self, env):
        r = env["b"].get(f"{API}/reports/economy/{env['vid']}", timeout=60)
        if r.status_code == 200:
            body = r.json()
            leaked = [k for k, v in (body.get("averages") or {}).items() if (v or {}).get("count")]
            assert not body.get("trend") and not leaked, f"economy leak: {str(body)[:300]}"
        else:
            assert r.status_code in (403, 404)

    def test_economy_own_vehicle_returns_data(self, env):
        r = env["a"].get(f"{API}/reports/economy/{env['vid']}", timeout=60)
        assert r.status_code == 200, r.text[:200]
        body = r.json()
        assert body["trend"], "own economy trend empty"
        assert (body["averages"]["month"] or {}).get("count"), "own economy averages empty"

    def test_timeline_cross_tenant_404(self, env):
        r = env["b"].get(f"{API}/reports/vehicle-timeline/{env['vid']}", timeout=60)
        assert r.status_code == 404, f"expected 404, got {r.status_code}: {r.text[:200]}"

    def test_timeline_own_vehicle_ok(self, env):
        r = env["a"].get(f"{API}/reports/vehicle-timeline/{env['vid']}", timeout=60)
        assert r.status_code == 200, r.text[:200]
        assert (r.json().get("events") or r.json().get("items")), "own timeline empty"

    def test_weekly_recap_scoped(self, env):
        rb = env["b"].get(f"{API}/reports/weekly-recap", timeout=60)
        assert rb.status_code == 200, rb.text[:200]
        bb = rb.json()
        assert bb.get("empty") is True and not bb.get("refuel_count"), f"attacker recap saw refuels: {str(bb)[:250]}"
        ra = env["a"].get(f"{API}/reports/weekly-recap", timeout=60)
        assert ra.status_code == 200
        ba = ra.json()
        assert ba.get("refuel_count") == 2 and ba.get("total_amount") == 2000, f"victim recap wrong: {str(ba)[:250]}"

    def test_service_reminders_scoped(self, env):
        rb = env["b"].get(f"{API}/reports/service-reminders", timeout=60)
        assert rb.status_code == 200, rb.text[:200]
        rows = rb.json()
        assert len(rows) == 1 and rows[0]["vehicle_id"] == env["vid_b"], f"attacker reminders: {str(rows)[:250]}"
        row = rows[0]
        # attacker has no refuels/logs/requests -> nothing from the victim may bleed in
        assert not row["current_odometer"] and not row["last_service_odometer"] and not row["km_since_service"], (
            f"foreign refuel/service data leaked into reminders: {str(row)[:250]}"
        )
        ra = env["a"].get(f"{API}/reports/service-reminders", timeout=60).json()
        mine = next(x for x in ra if x["vehicle_id"] == env["vid"])
        assert mine["current_odometer"] == 1500, f"victim reminders wrong: {str(mine)[:250]}"


class TestDuplicatePlateAcrossTenants:
    def test_same_plate_in_other_tenant_allowed(self, env):
        """Fresh tenant C (no vehicles yet, so no free-plan limit) reuses tenant A's plate."""
        tok_c, _u, _acc, creds_c = signup_tenant("DUPPLATE")
        c = new_session(tok_c)
        try:
            r = c.post(f"{API}/vehicles", json={"number": env["plate_a"], "name": "Same Plate", "fuel_type": "Petrol"}, timeout=60)
            assert r.status_code == 200, f"duplicate plate across tenants rejected ({r.status_code}): {r.text[:250]}"
            assert r.json()["number"] == env["plate_a"]
            # victim's vehicle untouched
            assert any(v["number"] == env["plate_a"] for v in env["a"].get(f"{API}/vehicles", timeout=60).json())
        finally:
            purge_tenant(tok_c, creds_c["email"])

    def test_same_plate_within_tenant_still_400(self, env):
        r = env["a"].post(f"{API}/vehicles", json={"number": env["plate_a"], "name": "Dup", "fuel_type": "Petrol"}, timeout=60)
        assert r.status_code == 400, f"expected 400 for in-tenant duplicate, got {r.status_code}: {r.text[:200]}"


class TestAccountDeleteCleanup:
    """Assign a paid plan to a throwaway tenant, delete it, verify MRR/active subs drop back."""

    def test_subscription_removed_and_mrr_not_orphaned(self):
        sc = new_session(login(SUPER_ADMIN)["token"])
        plans = sc.get(f"{API}/plans", timeout=60).json()
        paid = next((p for p in plans if p["id"] != "free" and (p.get("price_monthly") or 0) > 0), None)
        assert paid, f"no paid plan found: {plans}"

        tok, _u, acc, creds = signup_tenant("SUBDEL")
        aid = acc["id"]
        before = sc.get(f"{API}/super/stats", timeout=60).json()

        assign = sc.post(f"{API}/super/accounts/{aid}/subscription", json={"plan_id": paid["id"], "status": "active"}, timeout=60)
        assert assign.status_code == 200, assign.text[:300]
        mid = sc.get(f"{API}/super/stats", timeout=60).json()
        assert mid["active_paid_subscriptions"] == before["active_paid_subscriptions"] + 1
        assert round(mid["monthly_recurring_revenue"], 2) == round(before["monthly_recurring_revenue"] + paid["price_monthly"], 2)

        purge_tenant(tok, creds["email"])
        after = sc.get(f"{API}/super/stats", timeout=60).json()
        assert after["active_paid_subscriptions"] == before["active_paid_subscriptions"], (
            f"orphan subscription survived account delete: {before} -> {after}"
        )
        assert round(after["monthly_recurring_revenue"], 2) == round(before["monthly_recurring_revenue"], 2), (
            f"MRR inflated by orphan subscription: {before['monthly_recurring_revenue']} -> {after['monthly_recurring_revenue']}"
        )
        # account itself is gone
        assert sc.get(f"{API}/super/accounts/{aid}", timeout=60).status_code == 404
