"""Same-tenant regression: ensure the tenant-scoping fixes did not break legit
admin + driver workflows inside one tenant.
"""
import base64
import uuid

import pytest
import requests

from conftest import API, new_session, purge_tenant, signup_tenant

PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAFAAH/q842iQAAAABJRU5ErkJggg=="
)


@pytest.fixture(scope="class")
def tenant():
    tok, _u, _acc, creds = signup_tenant("SAMETEN")
    owner = new_session(tok)
    v = owner.post(f"{API}/vehicles", json={"number": f"QA{uuid.uuid4().hex[:6].upper()}", "name": "Fleet Car", "fuel_type": "Diesel"}, timeout=60)
    assert v.status_code == 200, v.text[:250]
    vid = v.json()["id"]

    # invite + accept a driver
    email = f"drv_{uuid.uuid4().hex[:8]}@qamail.co"
    inv = owner.post(f"{API}/members/invite", json={"email": email, "name": "QA Driver", "role": "driver"}, timeout=60)
    assert inv.status_code == 200, inv.text[:250]
    token = inv.json().get("token") or inv.json().get("invite_token") or (inv.json().get("invitation") or {}).get("token")
    assert token, f"invite response has no token: {inv.json()}"
    acc = requests.post(f"{API}/invitations/accept", json={"token": token, "password": "driverpw1", "name": "QA Driver"}, timeout=60)
    assert acc.status_code == 200, acc.text[:250]
    driver = new_session(acc.json()["token"])

    ctx = {"owner": owner, "driver": driver, "vid": vid, "tok": tok, "creds": creds}
    yield ctx
    purge_tenant(tok, creds["email"])


class TestSameTenantWorkflows:
    def test_driver_sees_vehicle(self, tenant):
        vs = tenant["driver"].get(f"{API}/vehicles", timeout=60).json()
        assert any(v["id"] == tenant["vid"] for v in vs), vs

    def test_driver_refuel_receipt_and_file_read(self, tenant):
        d = tenant["driver"]
        r = d.post(f"{API}/refuels", json={"vehicle_id": tenant["vid"], "odometer": 500, "litres": 20, "rate": 95, "amount": 1900}, timeout=60)
        assert r.status_code == 200, r.text[:250]
        rid = r.json()["id"]
        up = requests.post(
            f"{API}/refuels/{rid}/receipt",
            files={"file": ("r.png", PNG, "image/png")},
            headers={"Authorization": d.headers["Authorization"]},
            timeout=90,
        )
        assert up.status_code == 200, up.text[:250]
        path = up.json()["receipt_path"]
        assert d.get(f"{API}/files/{path}", timeout=60).status_code == 200, "driver cannot read own receipt"
        assert tenant["owner"].get(f"{API}/files/{path}", timeout=60).status_code == 200, "owner cannot read tenant receipt"
        # owner can edit and delete the driver's refuel (same tenant)
        assert tenant["owner"].put(f"{API}/refuels/{rid}", json={"amount": 1800}, timeout=60).status_code == 200
        assert tenant["owner"].delete(f"{API}/refuels/{rid}", timeout=60).status_code == 200

    def test_driver_service_request_approved_by_owner(self, tenant):
        d, o = tenant["driver"], tenant["owner"]
        sr = d.post(f"{API}/service-requests", json={"vehicle_id": tenant["vid"], "kind": "repair", "odometer": 600, "reason": "clutch"}, timeout=60)
        assert sr.status_code == 200, sr.text[:250]
        rid = sr.json()["id"]
        assert o.post(f"{API}/service-requests/{rid}/approve", json={"admin_note": "go"}, timeout=60).status_code == 200
        assert d.post(f"{API}/service-requests/{rid}/complete", timeout=60).status_code == 200

    def test_owner_bill_and_log_lifecycle(self, tenant):
        o = tenant["owner"]
        bill = o.post(f"{API}/service-bills", json={"vehicle_id": tenant["vid"], "date": "2026-02-01", "total_amount": 1200, "vendor": "QA"}, timeout=60)
        assert bill.status_code == 200, bill.text[:250]
        bid = bill.json()["id"]
        upd = o.put(f"{API}/service-bills/{bid}", json={"total_amount": 1300}, timeout=60)
        assert upd.status_code == 200 and upd.json()["total_amount"] == 1300
        log = o.post(f"{API}/service-logs", json={"vehicle_id": tenant["vid"], "kind": "routine", "date": "2026-02-02", "odometer": 650, "cost": 300}, timeout=60)
        assert log.status_code == 200, log.text[:250]
        assert o.delete(f"{API}/service-logs/{log.json()['id']}", timeout=60).status_code == 200
        assert o.delete(f"{API}/service-bills/{bid}", timeout=60).status_code == 200

    def test_owner_document_lifecycle(self, tenant):
        o = tenant["owner"]
        up = requests.post(
            f"{API}/vehicles/{tenant['vid']}/documents/upload",
            params={"doc_type": "insurance"},
            files={"file": ("d.png", PNG, "image/png")},
            headers={"Authorization": o.headers["Authorization"]},
            timeout=180,
        )
        assert up.status_code == 200, up.text[:250]
        did = up.json()["id"]
        p = o.patch(f"{API}/documents/{did}", json={"ocr_summary": "QA doc"}, timeout=60)
        assert p.status_code == 200 and p.json()["ocr_summary"] == "QA doc"
        assert o.delete(f"{API}/documents/{did}", timeout=60).status_code == 200

    def test_zz_owner_vehicle_update_and_delete(self, tenant):
        o = tenant["owner"]
        newnum = f"QA{uuid.uuid4().hex[:6].upper()}"
        u = o.put(f"{API}/vehicles/{tenant['vid']}", json={"number": newnum, "name": "Renamed", "fuel_type": "Diesel"}, timeout=60)
        assert u.status_code == 200 and u.json()["number"] == newnum, u.text[:250]
        assert o.delete(f"{API}/vehicles/{tenant['vid']}", timeout=60).status_code == 200
        assert not o.get(f"{API}/vehicles", timeout=60).json()
