import os
import io
import uuid
from pathlib import Path

import pytest
import requests
from dotenv import dotenv_values

frontend_env = dotenv_values("/app/frontend/.env")
BASE_URL = (os.environ.get("REACT_APP_BACKEND_URL") or frontend_env.get("REACT_APP_BACKEND_URL")).rstrip("/")
API = f"{BASE_URL}/api"

ADMIN_EMAIL = "admin@fueltrack.app"
ADMIN_PASSWORD = "admin123"


def _hdr(tok):
    return {"Authorization": f"Bearer {tok}"}


# ---------- Fixtures ----------
@pytest.fixture(scope="session")
def admin_token():
    r = requests.post(f"{API}/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert r.status_code == 200, f"Admin login failed: {r.status_code} {r.text}"
    data = r.json()
    assert data["user"]["role"] in ("admin", "account_owner")
    return data["token"]


@pytest.fixture(scope="session")
def admin_user(admin_token):
    r = requests.get(f"{API}/auth/me", headers=_hdr(admin_token))
    assert r.status_code == 200
    return r.json()


# Approved (active) regular user created directly by admin
@pytest.fixture(scope="session")
def user_creds():
    return {
        "name": "Reg Test User",
        "email": f"TEST_reg_{uuid.uuid4().hex[:8]}@example.com",
        "password": "Passw0rd!",
    }


@pytest.fixture(scope="session")
def user_id(admin_token, user_creds):
    """Create an ACTIVE user directly via admin endpoint."""
    r = requests.post(f"{API}/admin/users", headers=_hdr(admin_token),
                      json={**user_creds, "role": "user"})
    assert r.status_code == 200, f"admin create user failed: {r.text}"
    d = r.json()
    assert d["status"] == "active"
    return d["id"]


@pytest.fixture(scope="session")
def user_token(user_creds, user_id):
    r = requests.post(f"{API}/auth/login", json={"email": user_creds["email"], "password": user_creds["password"]})
    assert r.status_code == 200, f"user login failed: {r.text}"
    return r.json()["token"]


# ---------- Auth model ----------
class TestAuthModel:
    def test_login_bad_password(self):
        r = requests.post(f"{API}/auth/login", json={"email": ADMIN_EMAIL, "password": "wrong"})
        assert r.status_code == 401

    def test_register_returns_pending_and_null_token(self):
        email = f"TEST_pending_{uuid.uuid4().hex[:8]}@example.com"
        r = requests.post(f"{API}/auth/register", json={"name": "P", "email": email, "password": "Passw0rd!"})
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["token"] is None
        assert d["user"]["status"] == "pending"
        # Login should be rejected while pending
        r2 = requests.post(f"{API}/auth/login", json={"email": email, "password": "Passw0rd!"})
        assert r2.status_code == 403
        assert "approval" in r2.text.lower()

    def test_login_suspended_rejected(self, admin_token):
        # create+suspend a user
        email = f"TEST_susp_{uuid.uuid4().hex[:8]}@example.com"
        r = requests.post(f"{API}/admin/users", headers=_hdr(admin_token),
                          json={"name": "S", "email": email, "password": "Passw0rd!", "role": "user"})
        assert r.status_code == 200
        uid = r.json()["id"]
        rs = requests.post(f"{API}/admin/users/{uid}/suspend", headers=_hdr(admin_token))
        assert rs.status_code == 200
        rl = requests.post(f"{API}/auth/login", json={"email": email, "password": "Passw0rd!"})
        assert rl.status_code == 403
        assert "suspend" in rl.text.lower()
        # cleanup
        requests.delete(f"{API}/admin/users/{uid}", headers=_hdr(admin_token))

    def test_me_no_token(self):
        r = requests.get(f"{API}/auth/me")
        assert r.status_code == 401


# ---------- Change password ----------
class TestChangePassword:
    def test_change_password_flow(self, admin_token, user_creds, user_id):
        # login user
        rl = requests.post(f"{API}/auth/login", json={"email": user_creds["email"], "password": user_creds["password"]})
        assert rl.status_code == 200
        tok = rl.json()["token"]
        # wrong current
        r = requests.post(f"{API}/auth/change-password", headers=_hdr(tok),
                          json={"current_password": "WRONG", "new_password": "NewPass123"})
        assert r.status_code == 400
        # correct current
        r2 = requests.post(f"{API}/auth/change-password", headers=_hdr(tok),
                           json={"current_password": user_creds["password"], "new_password": "NewPass123"})
        assert r2.status_code == 200
        # login with new
        r3 = requests.post(f"{API}/auth/login", json={"email": user_creds["email"], "password": "NewPass123"})
        assert r3.status_code == 200
        # restore original password via admin so subsequent tests keep working
        requests.post(f"{API}/admin/users/{user_id}/password", headers=_hdr(admin_token),
                      json={"new_password": user_creds["password"]})


# ---------- Admin user management ----------
class TestAdminUsers:
    def test_list_users_admin(self, admin_token):
        r = requests.get(f"{API}/admin/users", headers=_hdr(admin_token))
        assert r.status_code == 200
        docs = r.json()
        assert isinstance(docs, list) and len(docs) > 0
        assert all("status" in u for u in docs)

    def test_regular_user_cannot_access_admin(self, user_token):
        for path in ["/admin/users", "/admin/password-resets"]:
            r = requests.get(f"{API}{path}", headers=_hdr(user_token))
            assert r.status_code == 403, f"{path} should be 403 for regular user, got {r.status_code}"

    def test_approve_pending_user(self, admin_token):
        email = f"TEST_appr_{uuid.uuid4().hex[:8]}@example.com"
        rr = requests.post(f"{API}/auth/register", json={"name": "A", "email": email, "password": "Passw0rd!"})
        assert rr.status_code == 200
        uid = rr.json()["user"]["id"]
        # login pending -> 403
        assert requests.post(f"{API}/auth/login", json={"email": email, "password": "Passw0rd!"}).status_code == 403
        # approve
        ra = requests.post(f"{API}/admin/users/{uid}/approve", headers=_hdr(admin_token))
        assert ra.status_code == 200
        # now login works
        rl = requests.post(f"{API}/auth/login", json={"email": email, "password": "Passw0rd!"})
        assert rl.status_code == 200
        # cleanup
        requests.delete(f"{API}/admin/users/{uid}", headers=_hdr(admin_token))

    def test_suspend_and_activate(self, admin_token):
        email = f"TEST_sa_{uuid.uuid4().hex[:8]}@example.com"
        r = requests.post(f"{API}/admin/users", headers=_hdr(admin_token),
                          json={"name": "SA", "email": email, "password": "Passw0rd!", "role": "user"})
        uid = r.json()["id"]
        assert requests.post(f"{API}/admin/users/{uid}/suspend", headers=_hdr(admin_token)).status_code == 200
        # verify state
        docs = requests.get(f"{API}/admin/users", headers=_hdr(admin_token)).json()
        assert next(u["status"] for u in docs if u["id"] == uid) == "suspended"
        # activate
        assert requests.post(f"{API}/admin/users/{uid}/activate", headers=_hdr(admin_token)).status_code == 200
        docs = requests.get(f"{API}/admin/users", headers=_hdr(admin_token)).json()
        assert next(u["status"] for u in docs if u["id"] == uid) == "active"
        requests.delete(f"{API}/admin/users/{uid}", headers=_hdr(admin_token))

    def test_admin_cannot_suspend_or_delete_self(self, admin_token, admin_user):
        aid = admin_user["id"]
        r1 = requests.post(f"{API}/admin/users/{aid}/suspend", headers=_hdr(admin_token))
        assert r1.status_code == 400
        r2 = requests.delete(f"{API}/admin/users/{aid}", headers=_hdr(admin_token))
        assert r2.status_code == 400

    def test_admin_set_user_password(self, admin_token):
        email = f"TEST_setpw_{uuid.uuid4().hex[:8]}@example.com"
        r = requests.post(f"{API}/admin/users", headers=_hdr(admin_token),
                          json={"name": "SP", "email": email, "password": "OldPass1", "role": "user"})
        uid = r.json()["id"]
        rs = requests.post(f"{API}/admin/users/{uid}/password", headers=_hdr(admin_token),
                           json={"new_password": "BrandNew1"})
        assert rs.status_code == 200
        rl = requests.post(f"{API}/auth/login", json={"email": email, "password": "BrandNew1"})
        assert rl.status_code == 200
        # old should fail
        assert requests.post(f"{API}/auth/login", json={"email": email, "password": "OldPass1"}).status_code == 401
        requests.delete(f"{API}/admin/users/{uid}", headers=_hdr(admin_token))


# ---------- Forgot password ----------
class TestForgotPassword:
    def test_forgot_and_fulfill(self, admin_token):
        email = f"TEST_forgot_{uuid.uuid4().hex[:8]}@example.com"
        r = requests.post(f"{API}/admin/users", headers=_hdr(admin_token),
                          json={"name": "F", "email": email, "password": "Passw0rd!", "role": "user"})
        uid = r.json()["id"]
        # submit forgot
        rf = requests.post(f"{API}/auth/forgot-password", json={"email": email, "reason": "lost"})
        assert rf.status_code == 200
        # admin sees the pending row
        prs = requests.get(f"{API}/admin/password-resets", headers=_hdr(admin_token)).json()
        my = next((x for x in prs if x["email"] == email.lower() and x["status"] == "pending"), None)
        assert my is not None, "pending reset not found"
        rid = my["id"]
        # fulfill
        rfu = requests.post(f"{API}/admin/password-resets/{rid}/fulfill", headers=_hdr(admin_token),
                            json={"new_password": "AfterReset1"})
        assert rfu.status_code == 200
        # login with new pw
        assert requests.post(f"{API}/auth/login", json={"email": email, "password": "AfterReset1"}).status_code == 200
        # row is now fulfilled
        prs2 = requests.get(f"{API}/admin/password-resets", headers=_hdr(admin_token)).json()
        assert next(x["status"] for x in prs2 if x["id"] == rid) == "fulfilled"
        requests.delete(f"{API}/admin/users/{uid}", headers=_hdr(admin_token))

    def test_forgot_non_existent_returns_ok(self):
        r = requests.post(f"{API}/auth/forgot-password",
                          json={"email": f"nope_{uuid.uuid4().hex[:6]}@example.com"})
        assert r.status_code == 200

    def test_dismiss(self, admin_token):
        email = f"TEST_dism_{uuid.uuid4().hex[:8]}@example.com"
        r = requests.post(f"{API}/admin/users", headers=_hdr(admin_token),
                          json={"name": "D", "email": email, "password": "Passw0rd!", "role": "user"})
        uid = r.json()["id"]
        requests.post(f"{API}/auth/forgot-password", json={"email": email})
        prs = requests.get(f"{API}/admin/password-resets", headers=_hdr(admin_token)).json()
        rid = next(x["id"] for x in prs if x["email"] == email.lower() and x["status"] == "pending")
        rd = requests.post(f"{API}/admin/password-resets/{rid}/dismiss", headers=_hdr(admin_token))
        assert rd.status_code == 200
        requests.delete(f"{API}/admin/users/{uid}", headers=_hdr(admin_token))


# ---------- Reports date range + year ----------
class TestReportsDateRange:
    def test_year_total_and_period_keys(self, admin_token):
        r = requests.get(f"{API}/reports/summary", headers=_hdr(admin_token))
        assert r.status_code == 200
        d = r.json()
        for k in ["day", "week", "month", "year"]:
            assert k in d["totals"], f"missing totals.{k}"
            assert "amount" in d["totals"][k]

    def test_date_range_filter(self, admin_token):
        r = requests.get(f"{API}/reports/summary",
                         params={"date_from": "2099-01-01", "date_to": "2099-12-31"},
                         headers=_hdr(admin_token))
        assert r.status_code == 200
        d = r.json()
        assert d["range_total"] is not None
        # future window => no data
        assert d["range_total"]["amount"] == 0
        assert d["range_total"]["count"] == 0
        # per_vehicle should also be filtered (all totals ~0)
        assert all(v["refuel_count"] == 0 for v in d["per_vehicle"])


# ---------- Refuels: admin edit, delete rules ----------
class TestRefuelsEditDelete:
    @classmethod
    def _mk_vehicle(cls, tok):
        num = f"EDIT-{uuid.uuid4().hex[:6].upper()}"
        r = requests.post(f"{API}/vehicles", headers=_hdr(tok),
                         json={"number": num, "name": "EditCar", "fuel_type": "Petrol", "initial_odometer": 1000})
        assert r.status_code == 200, r.text
        return r.json()["id"]

    def test_admin_can_edit_refuel_user_cannot(self, admin_token, user_token):
        vid = self._mk_vehicle(admin_token)
        # user creates refuel
        rc = requests.post(f"{API}/refuels", headers=_hdr(user_token), json={
            "vehicle_id": vid, "odometer": 1200, "litres": 10, "rate": 100, "amount": 1000,
            "station": "IOCL", "fuel_type": "Petrol", "refuelled_at": "2025-06-01T10:00:00+00:00"
        })
        assert rc.status_code == 200
        rid = rc.json()["id"]
        # regular user PUT -> 403
        ru = requests.put(f"{API}/refuels/{rid}", headers=_hdr(user_token), json={"amount": 999})
        assert ru.status_code == 403
        # admin PUT ok
        ra = requests.put(f"{API}/refuels/{rid}", headers=_hdr(admin_token),
                          json={"amount": 1234, "odometer": 1250})
        assert ra.status_code == 200
        assert ra.json()["amount"] == 1234
        assert ra.json()["odometer"] == 1250
        # verify persisted
        lst = requests.get(f"{API}/refuels", headers=_hdr(admin_token), params={"vehicle_id": vid}).json()
        got = next(x for x in lst if x["id"] == rid)
        assert got["amount"] == 1234
        # cleanup
        requests.delete(f"{API}/vehicles/{vid}", headers=_hdr(admin_token))

    def test_delete_refuel_permissions(self, admin_token, user_token, user_creds):
        vid = self._mk_vehicle(admin_token)
        # user A creates
        r1 = requests.post(f"{API}/refuels", headers=_hdr(user_token), json={
            "vehicle_id": vid, "odometer": 1300, "litres": 10, "rate": 100, "amount": 1000,
            "refuelled_at": "2025-06-02T10:00:00+00:00"
        }).json()
        # user B (another user)
        emailB = f"TEST_userB_{uuid.uuid4().hex[:6]}@example.com"
        requests.post(f"{API}/admin/users", headers=_hdr(admin_token),
                      json={"name": "B", "email": emailB, "password": "Passw0rd!", "role": "user"})
        tokB = requests.post(f"{API}/auth/login", json={"email": emailB, "password": "Passw0rd!"}).json()["token"]
        # user B cannot delete user A's refuel
        rdb = requests.delete(f"{API}/refuels/{r1['id']}", headers=_hdr(tokB))
        assert rdb.status_code == 403
        # owner can delete
        r2 = requests.post(f"{API}/refuels", headers=_hdr(user_token), json={
            "vehicle_id": vid, "odometer": 1400, "litres": 5, "rate": 100, "amount": 500,
            "refuelled_at": "2025-06-03T10:00:00+00:00"
        }).json()
        assert requests.delete(f"{API}/refuels/{r2['id']}", headers=_hdr(user_token)).status_code == 200
        # admin can delete
        assert requests.delete(f"{API}/refuels/{r1['id']}", headers=_hdr(admin_token)).status_code == 200
        requests.delete(f"{API}/vehicles/{vid}", headers=_hdr(admin_token))


# ---------- Receipt vault ----------
def _make_png_bytes():
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        pytest.skip("PIL not installed")
    img = Image.new("RGB", (300, 200), "white")
    d = ImageDraw.Draw(img)
    # Add real content — text + rectangle so image isn't uniform
    d.rectangle([(10, 10), (290, 40)], fill=(200, 60, 60))
    d.text((20, 15), "IOCL RECEIPT", fill="white")
    d.text((20, 60), "AMOUNT 2500", fill="black")
    d.text((20, 90), "LITRES 25", fill="black")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


class TestReceipts:
    def test_upload_get_delete_and_permissions(self, admin_token, user_token):
        # setup vehicle + refuel by user
        vid = requests.post(f"{API}/vehicles", headers=_hdr(admin_token),
                            json={"number": f"REC-{uuid.uuid4().hex[:6].upper()}", "name": "RecCar",
                                  "fuel_type": "Petrol", "initial_odometer": 5000}).json()["id"]
        rid = requests.post(f"{API}/refuels", headers=_hdr(user_token), json={
            "vehicle_id": vid, "odometer": 5200, "litres": 10, "rate": 100, "amount": 1000,
            "refuelled_at": "2025-06-05T10:00:00+00:00"
        }).json()["id"]

        png = _make_png_bytes()

        # non-image rejected
        r_txt = requests.post(f"{API}/refuels/{rid}/receipt", headers=_hdr(user_token),
                              files={"file": ("a.txt", b"hello", "text/plain")})
        assert r_txt.status_code == 400

        # other user cannot upload
        emailC = f"TEST_userC_{uuid.uuid4().hex[:6]}@example.com"
        requests.post(f"{API}/admin/users", headers=_hdr(admin_token),
                      json={"name": "C", "email": emailC, "password": "Passw0rd!", "role": "user"})
        tokC = requests.post(f"{API}/auth/login", json={"email": emailC, "password": "Passw0rd!"}).json()["token"]
        r_forbid = requests.post(f"{API}/refuels/{rid}/receipt", headers=_hdr(tokC),
                                 files={"file": ("r.png", png, "image/png")})
        assert r_forbid.status_code == 403

        # owner upload
        ru = requests.post(f"{API}/refuels/{rid}/receipt", headers=_hdr(user_token),
                          files={"file": ("r.png", png, "image/png")})
        if ru.status_code == 503:
            pytest.skip("Object storage unavailable in this environment")
        assert ru.status_code == 200, ru.text
        rp = ru.json()["receipt_path"]
        assert rp

        # refuel doc updated
        lst = requests.get(f"{API}/refuels", headers=_hdr(user_token), params={"vehicle_id": vid}).json()
        got = next(x for x in lst if x["id"] == rid)
        assert got["receipt_path"] == rp

        # Bearer fetch
        rget = requests.get(f"{API}/files/{rp}", headers=_hdr(user_token))
        assert rget.status_code == 200
        assert rget.headers["content-type"].startswith("image/")
        assert len(rget.content) > 100

        # ?auth= fetch
        rget2 = requests.get(f"{API}/files/{rp}", params={"auth": user_token})
        assert rget2.status_code == 200

        # non-owner user gets 403
        rget3 = requests.get(f"{API}/files/{rp}", headers=_hdr(tokC))
        assert rget3.status_code == 403

        # admin can fetch
        rget4 = requests.get(f"{API}/files/{rp}", headers=_hdr(admin_token))
        assert rget4.status_code == 200

        # unauth
        rget5 = requests.get(f"{API}/files/{rp}")
        assert rget5.status_code == 401

        # delete receipt clears pointer
        rdel = requests.delete(f"{API}/refuels/{rid}/receipt", headers=_hdr(user_token))
        assert rdel.status_code == 200
        lst2 = requests.get(f"{API}/refuels", headers=_hdr(user_token), params={"vehicle_id": vid}).json()
        got2 = next(x for x in lst2 if x["id"] == rid)
        assert got2.get("receipt_path") in (None, "")

        # cleanup
        requests.delete(f"{API}/vehicles/{vid}", headers=_hdr(admin_token))


# ---------- Fuel Prices (Ahmedabad) + CNG+Petrol vehicle ----------
class TestFuelPricesAndDualFuel:
    def test_get_fuel_prices_defaults(self, user_token):
        r = requests.get(f"{API}/settings/fuel-prices", headers=_hdr(user_token))
        assert r.status_code == 200, r.text
        d = r.json()
        assert "city" in d and "prices" in d and "updated_at" in d
        # Seeded on startup with Ahmedabad defaults
        for k in ["Petrol", "Diesel", "CNG", "EV"]:
            assert k in d["prices"], f"missing default price for {k}"
            assert isinstance(d["prices"][k], (int, float))
        assert d["prices"]["Petrol"] > 0
        assert d["prices"]["Diesel"] > 0
        assert d["prices"]["CNG"] > 0

    def test_get_fuel_prices_requires_auth(self):
        r = requests.get(f"{API}/settings/fuel-prices")
        assert r.status_code == 401

    def test_put_fuel_prices_admin_only(self, user_token):
        r = requests.put(f"{API}/settings/fuel-prices", headers=_hdr(user_token),
                         json={"prices": {"Petrol": 100.0}, "city": "Ahmedabad"})
        assert r.status_code == 403

    def test_put_fuel_prices_admin_persists(self, admin_token):
        # snapshot current for restore
        cur = requests.get(f"{API}/settings/fuel-prices", headers=_hdr(admin_token)).json()
        orig_prices, orig_city = cur["prices"], cur["city"]
        try:
            new_prices = {"Petrol": 101.11, "Diesel": 93.33, "CNG": 80.5, "EV": 0.0}
            r = requests.put(f"{API}/settings/fuel-prices", headers=_hdr(admin_token),
                             json={"prices": new_prices, "city": "Ahmedabad"})
            assert r.status_code == 200
            assert r.json()["ok"] is True
            # GET must reflect updated values
            r2 = requests.get(f"{API}/settings/fuel-prices", headers=_hdr(admin_token))
            d = r2.json()
            assert d["city"] == "Ahmedabad"
            for k, v in new_prices.items():
                assert abs(d["prices"][k] - v) < 0.01
            assert d["updated_at"]
        finally:
            requests.put(f"{API}/settings/fuel-prices", headers=_hdr(admin_token),
                         json={"prices": orig_prices, "city": orig_city})

    def test_create_vehicle_cng_petrol(self, admin_token):
        num = f"DUAL-{uuid.uuid4().hex[:6].upper()}"
        r = requests.post(f"{API}/vehicles", headers=_hdr(admin_token),
                         json={"number": num, "name": "DualCar", "fuel_type": "CNG+Petrol",
                               "initial_odometer": 1000})
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["fuel_type"] == "CNG+Petrol"
        vid = d["id"]
        # GET vehicle returns same
        lst = requests.get(f"{API}/vehicles", headers=_hdr(admin_token)).json()
        got = next(v for v in lst if v["id"] == vid)
        assert got["fuel_type"] == "CNG+Petrol"
        requests.delete(f"{API}/vehicles/{vid}", headers=_hdr(admin_token))

    def test_create_vehicle_all_fuel_types(self, admin_token):
        for ft in ["Petrol", "Diesel", "CNG", "EV"]:
            num = f"FT-{ft[:3].upper()}-{uuid.uuid4().hex[:5]}"
            r = requests.post(f"{API}/vehicles", headers=_hdr(admin_token),
                             json={"number": num, "name": f"Car {ft}", "fuel_type": ft,
                                   "initial_odometer": 0})
            assert r.status_code == 200, f"{ft} failed: {r.text}"
            assert r.json()["fuel_type"] == ft
            requests.delete(f"{API}/vehicles/{r.json()['id']}", headers=_hdr(admin_token))

    def test_invalid_fuel_type_rejected(self, admin_token):
        num = f"BAD-{uuid.uuid4().hex[:5]}"
        r = requests.post(f"{API}/vehicles", headers=_hdr(admin_token),
                         json={"number": num, "name": "Bad", "fuel_type": "Hydrogen",
                               "initial_odometer": 0})
        assert r.status_code == 422

    def test_dual_fuel_refuel_with_cng_fuel_type(self, admin_token, user_token):
        num = f"DUALR-{uuid.uuid4().hex[:6].upper()}"
        vid = requests.post(f"{API}/vehicles", headers=_hdr(admin_token),
                            json={"number": num, "name": "Dual", "fuel_type": "CNG+Petrol",
                                  "initial_odometer": 500}).json()["id"]
        # Refuel with CNG chosen
        r = requests.post(f"{API}/refuels", headers=_hdr(user_token), json={
            "vehicle_id": vid, "odometer": 600, "litres": 5, "rate": 80, "amount": 400,
            "fuel_type": "CNG", "refuelled_at": "2025-06-10T10:00:00+00:00"
        })
        assert r.status_code == 200, r.text
        assert r.json()["fuel_type"] == "CNG"
        requests.delete(f"{API}/vehicles/{vid}", headers=_hdr(admin_token))


# ---------- Regression: vehicles + refuels + reports basics ----------
class TestRegression:
    def test_vehicle_crud_and_mileage(self, admin_token, user_token):
        num = f"REG-{uuid.uuid4().hex[:6].upper()}"
        vid = requests.post(f"{API}/vehicles", headers=_hdr(admin_token),
                            json={"number": num, "name": "RegCar", "fuel_type": "Petrol",
                                  "initial_odometer": 20000}).json()["id"]
        r1 = requests.post(f"{API}/refuels", headers=_hdr(user_token), json={
            "vehicle_id": vid, "odometer": 20400, "litres": 25, "rate": 100, "amount": 2500,
            "station": "IOCL", "refuelled_at": "2025-05-01T10:00:00+00:00"}).json()
        r2 = requests.post(f"{API}/refuels", headers=_hdr(user_token), json={
            "vehicle_id": vid, "odometer": 20850, "litres": 30, "rate": 105, "amount": 3150,
            "station": "HPCL", "refuelled_at": "2025-05-15T10:00:00+00:00"}).json()
        assert r2.get("km_since_last") == 450
        assert r2.get("mileage") == 15.0
        # regular user cannot create vehicle
        assert requests.post(f"{API}/vehicles", headers=_hdr(user_token),
                             json={"number": "X-X", "name": "x"}).status_code == 403
        # cleanup
        requests.delete(f"{API}/vehicles/{vid}", headers=_hdr(admin_token))



# ---------- Iteration 5: sync, whitelist, date-range, economy averages, weekly recap ----------
class TestIter5FuelPriceSync:
    def test_sync_admin_response_schema(self, admin_token):
        r = requests.post(f"{API}/settings/fuel-prices/sync", headers=_hdr(admin_token))
        assert r.status_code == 200, r.text
        d = r.json()
        # schema requirement — ok/last_sync_at/last_sync_status must be present, ok either True/False
        assert "ok" in d
        assert isinstance(d["ok"], bool)
        assert "last_sync_at" in d
        assert "last_sync_status" in d

    def test_sync_regular_user_forbidden(self, user_token):
        r = requests.post(f"{API}/settings/fuel-prices/sync", headers=_hdr(user_token))
        assert r.status_code == 403

    def test_get_fuel_prices_includes_sync_fields(self, admin_token):
        # Trigger a sync so fields are populated
        requests.post(f"{API}/settings/fuel-prices/sync", headers=_hdr(admin_token))
        r = requests.get(f"{API}/settings/fuel-prices", headers=_hdr(admin_token))
        assert r.status_code == 200
        d = r.json()
        for k in ("last_sync_at", "last_sync_status", "sync_source"):
            assert k in d, f"missing key {k} in GET fuel-prices response"

    def test_put_fuel_prices_drops_unknown_keys(self, admin_token):
        cur = requests.get(f"{API}/settings/fuel-prices", headers=_hdr(admin_token)).json()
        orig_prices, orig_city = cur["prices"], cur["city"]
        try:
            payload = {"prices": {"Petrol": 102.5, "Diesel": 92.0, "CNG": 79.0, "EV": 0.0, "LPG": 55.5, "Hydrogen": 999}, "city": "Ahmedabad"}
            r = requests.put(f"{API}/settings/fuel-prices", headers=_hdr(admin_token), json=payload)
            assert r.status_code == 200
            d = r.json()
            assert "LPG" not in d["prices"]
            assert "Hydrogen" not in d["prices"]
            # Verify persistence: GET must also lack them
            g = requests.get(f"{API}/settings/fuel-prices", headers=_hdr(admin_token)).json()
            assert "LPG" not in g["prices"]
            assert "Hydrogen" not in g["prices"]
            assert set(g["prices"].keys()).issubset({"Petrol", "Diesel", "CNG", "EV"})
        finally:
            requests.put(f"{API}/settings/fuel-prices", headers=_hdr(admin_token),
                         json={"prices": orig_prices, "city": orig_city})


class TestIter5RefuelsDateRange:
    def test_refuels_date_range_filters(self, admin_token, user_token):
        # Create vehicle + refuels across months
        vid = requests.post(f"{API}/vehicles", headers=_hdr(admin_token),
                            json={"number": f"DR-{uuid.uuid4().hex[:6].upper()}", "name": "DR",
                                  "fuel_type": "Petrol", "initial_odometer": 0}).json()["id"]
        # inside window (July 2026)
        r_in = requests.post(f"{API}/refuels", headers=_hdr(user_token), json={
            "vehicle_id": vid, "odometer": 100, "litres": 5, "rate": 100, "amount": 500,
            "refuelled_at": "2026-07-15T10:00:00+00:00"}).json()
        # before window
        r_before = requests.post(f"{API}/refuels", headers=_hdr(user_token), json={
            "vehicle_id": vid, "odometer": 200, "litres": 5, "rate": 100, "amount": 500,
            "refuelled_at": "2026-06-15T10:00:00+00:00"}).json()
        # after window
        r_after = requests.post(f"{API}/refuels", headers=_hdr(user_token), json={
            "vehicle_id": vid, "odometer": 300, "litres": 5, "rate": 100, "amount": 500,
            "refuelled_at": "2026-08-15T10:00:00+00:00"}).json()

        lst = requests.get(f"{API}/refuels", headers=_hdr(admin_token),
                           params={"vehicle_id": vid, "date_from": "2026-07-01", "date_to": "2026-07-31"}).json()
        ids = {r["id"] for r in lst}
        assert r_in["id"] in ids
        assert r_before["id"] not in ids
        assert r_after["id"] not in ids

        # date_to should be treated as end-of-day; edge case = refuel exactly on 2026-07-31T22:00
        r_edge = requests.post(f"{API}/refuels", headers=_hdr(user_token), json={
            "vehicle_id": vid, "odometer": 400, "litres": 5, "rate": 100, "amount": 500,
            "refuelled_at": "2026-07-31T22:00:00+00:00"}).json()
        lst2 = requests.get(f"{API}/refuels", headers=_hdr(admin_token),
                            params={"vehicle_id": vid, "date_from": "2026-07-01", "date_to": "2026-07-31"}).json()
        assert r_edge["id"] in {r["id"] for r in lst2}, "end-of-day inclusion failed for date_to"

        requests.delete(f"{API}/vehicles/{vid}", headers=_hdr(admin_token))


class TestIter5EconomyAverages:
    def test_economy_endpoint_shape(self, admin_token, user_token):
        vid = requests.post(f"{API}/vehicles", headers=_hdr(admin_token),
                            json={"number": f"EC-{uuid.uuid4().hex[:6].upper()}", "name": "EC",
                                  "fuel_type": "Petrol", "initial_odometer": 0}).json()["id"]
        # Create two recent refuels within last week
        from datetime import datetime, timedelta, timezone
        now = datetime.now(timezone.utc)
        d1 = (now - timedelta(days=5)).strftime("%Y-%m-%dT%H:%M:%S+00:00")
        d2 = (now - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%S+00:00")
        requests.post(f"{API}/refuels", headers=_hdr(user_token), json={
            "vehicle_id": vid, "odometer": 100, "litres": 10, "rate": 100, "amount": 1000,
            "refuelled_at": d1}).json()
        requests.post(f"{API}/refuels", headers=_hdr(user_token), json={
            "vehicle_id": vid, "odometer": 300, "litres": 20, "rate": 100, "amount": 2000,
            "refuelled_at": d2}).json()

        r = requests.get(f"{API}/reports/economy/{vid}", headers=_hdr(admin_token))
        assert r.status_code == 200, r.text
        d = r.json()
        assert "trend" in d
        assert "averages" in d
        assert set(d["averages"].keys()) == {"week", "month", "year"}
        # With 2 refuels in the last 5 days, week/month/year should each be populated
        for k in ("week", "month", "year"):
            a = d["averages"][k]
            assert a is not None, f"{k} averages should not be None with 2 refuels"
            for field in ("km", "litres", "amount", "mileage", "cost_per_km", "count"):
                assert field in a, f"{k}.{field} missing"
            assert a["count"] >= 2

        # date range param accepted
        r2 = requests.get(f"{API}/reports/economy/{vid}", headers=_hdr(admin_token),
                          params={"date_from": "2099-01-01", "date_to": "2099-12-31"})
        assert r2.status_code == 200
        assert r2.json()["trend"] == []  # future window => empty trend

        requests.delete(f"{API}/vehicles/{vid}", headers=_hdr(admin_token))

    def test_economy_averages_none_when_lt_2_fills(self, admin_token, user_token):
        vid = requests.post(f"{API}/vehicles", headers=_hdr(admin_token),
                            json={"number": f"EC2-{uuid.uuid4().hex[:6].upper()}", "name": "EC2",
                                  "fuel_type": "Petrol", "initial_odometer": 0}).json()["id"]
        r = requests.get(f"{API}/reports/economy/{vid}", headers=_hdr(admin_token))
        d = r.json()
        # No refuels => all averages null
        assert d["averages"]["week"] is None
        assert d["averages"]["month"] is None
        assert d["averages"]["year"] is None
        requests.delete(f"{API}/vehicles/{vid}", headers=_hdr(admin_token))


class TestIter5WeeklyRecap:
    def test_recap_shape(self, admin_token):
        r = requests.get(f"{API}/reports/weekly-recap", headers=_hdr(admin_token))
        assert r.status_code == 200, r.text
        d = r.json()
        # Required keys must always be present
        for k in ("empty", "period_start", "period_end", "refuel_count", "total_amount", "total_litres"):
            assert k in d, f"missing {k}"
        if d["empty"] is False:
            for k in ("total_km", "per_vehicle", "best_vehicle", "worst_vehicle", "top_station", "biggest_fillup"):
                assert k in d, f"missing {k} in non-empty recap"
            assert isinstance(d["per_vehicle"], list)

    def test_recap_uses_prior_refuel_for_single_fill_window(self, admin_token, user_token):
        """When a vehicle has only 1 refuel in the last 7 days, weekly-recap should
        look back to the prior refuel for km derivation."""
        from datetime import datetime, timedelta, timezone
        vid = requests.post(f"{API}/vehicles", headers=_hdr(admin_token),
                            json={"number": f"WR-{uuid.uuid4().hex[:6].upper()}", "name": "WR",
                                  "fuel_type": "Petrol", "initial_odometer": 0}).json()["id"]
        now = datetime.now(timezone.utc)
        older = (now - timedelta(days=20)).strftime("%Y-%m-%dT%H:%M:%S+00:00")  # outside window
        recent = (now - timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%S+00:00")   # inside window
        requests.post(f"{API}/refuels", headers=_hdr(user_token), json={
            "vehicle_id": vid, "odometer": 1000, "litres": 10, "rate": 100, "amount": 1000,
            "refuelled_at": older}).json()
        requests.post(f"{API}/refuels", headers=_hdr(user_token), json={
            "vehicle_id": vid, "odometer": 1500, "litres": 25, "rate": 100, "amount": 2500,
            "refuelled_at": recent}).json()

        r = requests.get(f"{API}/reports/weekly-recap", headers=_hdr(admin_token))
        assert r.status_code == 200
        d = r.json()
        assert d["empty"] is False
        pv = next((p for p in d["per_vehicle"] if p["id"] == vid), None)
        assert pv is not None, "vehicle with single fill (backfilled with prior) missing from per_vehicle"
        # km should be 500 (1500-1000) via prior lookback
        assert pv["km"] == 500, f"expected km=500 via prior lookback, got {pv['km']}"
        # litres_used should exclude the prior (only the recent 25 counted)
        assert pv["litres"] == 25
        requests.delete(f"{API}/vehicles/{vid}", headers=_hdr(admin_token))


# ---------- Iteration 6: Service Requests ----------
class TestIter6ServiceRequests:
    @classmethod
    def _mk_vehicle(cls, tok):
        return requests.post(f"{API}/vehicles", headers=_hdr(tok),
                             json={"number": f"SR-{uuid.uuid4().hex[:6].upper()}", "name": "SRCar",
                                   "fuel_type": "Petrol", "initial_odometer": 0}).json()["id"]

    def test_create_and_list_and_role_scoping(self, admin_token, user_token, admin_user):
        vid = self._mk_vehicle(admin_token)
        # user creates
        payload = {"vehicle_id": vid, "kind": "repair", "odometer": 10000,
                   "title": "Brake pads", "description": "Front left grinding",
                   "reason": "safety", "estimated_cost": 3500, "estimated_date": "2026-08-10",
                   "urgency": "high"}
        r = requests.post(f"{API}/service-requests", headers=_hdr(user_token), json=payload)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["id"] and d["status"] == "pending"
        assert d["user_id"] and d["urgency"] == "high"
        rid = d["id"]

        # admin sees it (all)
        all_admin = requests.get(f"{API}/service-requests", headers=_hdr(admin_token)).json()
        assert any(x["id"] == rid for x in all_admin)

        # non-admin only sees own
        own = requests.get(f"{API}/service-requests", headers=_hdr(user_token)).json()
        assert all(x["user_id"] == d["user_id"] for x in own)
        assert any(x["id"] == rid for x in own)

        # filter by vehicle_id
        by_v = requests.get(f"{API}/service-requests", headers=_hdr(admin_token),
                            params={"vehicle_id": vid}).json()
        assert all(x["vehicle_id"] == vid for x in by_v)
        # filter by status
        by_s = requests.get(f"{API}/service-requests", headers=_hdr(admin_token),
                            params={"status": "pending", "vehicle_id": vid}).json()
        assert all(x["status"] == "pending" for x in by_s)

        # admin got notified for the new request
        adm_notifs = requests.get(f"{API}/notifications", headers=_hdr(admin_token),
                                  params={"unread_only": "true"}).json()
        assert any(n.get("kind") == "service_request" and rid in (n.get("link") or "") for n in adm_notifs), \
            "admin should have received a service_request notification"

        # cleanup
        requests.delete(f"{API}/service-requests/{rid}", headers=_hdr(admin_token))
        requests.delete(f"{API}/vehicles/{vid}", headers=_hdr(admin_token))

    def test_approve_and_reject_flow(self, admin_token, user_token):
        vid = self._mk_vehicle(admin_token)
        # request to approve
        rid1 = requests.post(f"{API}/service-requests", headers=_hdr(user_token),
                             json={"vehicle_id": vid, "kind": "routine", "odometer": 12000,
                                   "title": "Oil change", "description": "10k service",
                                   "estimated_cost": 2000}).json()["id"]

        # non-admin cannot approve
        r_forbid = requests.post(f"{API}/service-requests/{rid1}/approve",
                                 headers=_hdr(user_token), json={})
        assert r_forbid.status_code == 403

        # admin approves with note
        r_ok = requests.post(f"{API}/service-requests/{rid1}/approve",
                             headers=_hdr(admin_token), json={"admin_note": "Go ahead"})
        assert r_ok.status_code == 200

        # verify state
        got = next(x for x in requests.get(f"{API}/service-requests", headers=_hdr(admin_token),
                                           params={"vehicle_id": vid}).json() if x["id"] == rid1)
        assert got["status"] == "approved"
        assert got["decided_at"] and got["decided_by"]
        assert got["admin_note"] == "Go ahead"

        # user gets service_approved notification
        u_notifs = requests.get(f"{API}/notifications", headers=_hdr(user_token)).json()
        assert any(n["kind"] == "service_approved" for n in u_notifs)

        # approving a non-pending -> 400
        r_again = requests.post(f"{API}/service-requests/{rid1}/approve",
                                headers=_hdr(admin_token), json={})
        assert r_again.status_code == 400

        # reject flow
        rid2 = requests.post(f"{API}/service-requests", headers=_hdr(user_token),
                             json={"vehicle_id": vid, "kind": "repair", "odometer": 12500,
                                   "reason": "pulling right",
                                   "title": "Wheel align",
                                   "description": "pulling right", "estimated_cost": 500}).json()["id"]
        r_rej = requests.post(f"{API}/service-requests/{rid2}/reject",
                              headers=_hdr(admin_token), json={"admin_note": "Do it later"})
        assert r_rej.status_code == 200
        got2 = next(x for x in requests.get(f"{API}/service-requests", headers=_hdr(admin_token),
                                            params={"vehicle_id": vid}).json() if x["id"] == rid2)
        assert got2["status"] == "rejected"
        u_notifs2 = requests.get(f"{API}/notifications", headers=_hdr(user_token)).json()
        assert any(n["kind"] == "service_rejected" for n in u_notifs2)

        # rejecting non-pending -> 400
        r_rej_again = requests.post(f"{API}/service-requests/{rid2}/reject",
                                    headers=_hdr(admin_token), json={})
        assert r_rej_again.status_code == 400

        # cleanup
        for r in (rid1, rid2):
            requests.delete(f"{API}/service-requests/{r}", headers=_hdr(admin_token))
        requests.delete(f"{API}/vehicles/{vid}", headers=_hdr(admin_token))

    def test_complete_owner_and_admin_and_state_guard(self, admin_token, user_token):
        vid = self._mk_vehicle(admin_token)
        rid = requests.post(f"{API}/service-requests", headers=_hdr(user_token),
                            json={"vehicle_id": vid, "kind": "routine", "odometer": 13000,
                                  "title": "T", "description": "D",
                                  "estimated_cost": 100}).json()["id"]
        # Cannot complete while pending
        rc = requests.post(f"{API}/service-requests/{rid}/complete", headers=_hdr(user_token))
        assert rc.status_code == 400
        # approve then complete as owner
        requests.post(f"{API}/service-requests/{rid}/approve", headers=_hdr(admin_token), json={})
        rc2 = requests.post(f"{API}/service-requests/{rid}/complete", headers=_hdr(user_token))
        assert rc2.status_code == 200
        got = next(x for x in requests.get(f"{API}/service-requests", headers=_hdr(admin_token),
                                           params={"vehicle_id": vid}).json() if x["id"] == rid)
        assert got["status"] == "completed"

        # admin can complete too — new request approved
        rid2 = requests.post(f"{API}/service-requests", headers=_hdr(user_token),
                             json={"vehicle_id": vid, "kind": "routine", "odometer": 13500,
                                   "title": "T2", "description": "D2",
                                   "estimated_cost": 50}).json()["id"]
        requests.post(f"{API}/service-requests/{rid2}/approve", headers=_hdr(admin_token), json={})
        rc3 = requests.post(f"{API}/service-requests/{rid2}/complete", headers=_hdr(admin_token))
        assert rc3.status_code == 200

        requests.delete(f"{API}/service-requests/{rid}", headers=_hdr(admin_token))
        requests.delete(f"{API}/service-requests/{rid2}", headers=_hdr(admin_token))
        requests.delete(f"{API}/vehicles/{vid}", headers=_hdr(admin_token))

    def test_delete_permission_matrix(self, admin_token, user_token):
        vid = self._mk_vehicle(admin_token)
        # owner-pending: owner can delete
        rid = requests.post(f"{API}/service-requests", headers=_hdr(user_token),
                            json={"vehicle_id": vid, "kind": "routine", "odometer": 14000,
                                  "title": "X", "description": "d",
                                  "estimated_cost": 10}).json()["id"]
        assert requests.delete(f"{API}/service-requests/{rid}", headers=_hdr(user_token)).status_code == 200

        # owner-approved: owner cannot delete (only admin)
        rid2 = requests.post(f"{API}/service-requests", headers=_hdr(user_token),
                             json={"vehicle_id": vid, "kind": "routine", "odometer": 14500,
                                   "title": "Y", "description": "d",
                                   "estimated_cost": 10}).json()["id"]
        requests.post(f"{API}/service-requests/{rid2}/approve", headers=_hdr(admin_token), json={})
        r_forbid = requests.delete(f"{API}/service-requests/{rid2}", headers=_hdr(user_token))
        assert r_forbid.status_code == 403
        # admin can
        assert requests.delete(f"{API}/service-requests/{rid2}", headers=_hdr(admin_token)).status_code == 200

        # other non-admin user 403
        emailX = f"TEST_srx_{uuid.uuid4().hex[:6]}@example.com"
        requests.post(f"{API}/admin/users", headers=_hdr(admin_token),
                      json={"name": "X", "email": emailX, "password": "Passw0rd!", "role": "user"})
        tokX = requests.post(f"{API}/auth/login", json={"email": emailX, "password": "Passw0rd!"}).json()["token"]
        rid3 = requests.post(f"{API}/service-requests", headers=_hdr(user_token),
                             json={"vehicle_id": vid, "kind": "routine", "odometer": 15000,
                                   "title": "Z", "description": "d",
                                   "estimated_cost": 10}).json()["id"]
        r_other = requests.delete(f"{API}/service-requests/{rid3}", headers=_hdr(tokX))
        assert r_other.status_code == 403
        requests.delete(f"{API}/service-requests/{rid3}", headers=_hdr(admin_token))

        requests.delete(f"{API}/vehicles/{vid}", headers=_hdr(admin_token))


# ---------- Iteration 6: Service Bills + OCR + Vehicle Summary ----------
class TestIter6ServiceBills:
    def _mk_vehicle(self, tok):
        return requests.post(f"{API}/vehicles", headers=_hdr(tok),
                             json={"number": f"SB-{uuid.uuid4().hex[:6].upper()}", "name": "SBCar",
                                   "fuel_type": "Petrol", "initial_odometer": 0}).json()["id"]

    def test_bill_crud_and_receipt_and_summary_and_files(self, admin_token, user_token):
        vid = self._mk_vehicle(admin_token)
        # create bill
        payload = {"vehicle_id": vid, "date": "2026-07-10", "total_amount": 4500,
                   "vendor": "TEST Garage",
                   "items": [{"description": "Brake pad", "cost": 3000},
                             {"description": "Labour", "cost": 1500}],
                   "remarks": "TEST_bill"}
        r = requests.post(f"{API}/service-bills", headers=_hdr(user_token), json=payload)
        assert r.status_code == 200, r.text
        d = r.json()
        bid = d["id"]
        assert d["total_amount"] == 4500
        assert len(d["items"]) == 2

        # list filter by vehicle
        lst = requests.get(f"{API}/service-bills", headers=_hdr(admin_token),
                           params={"vehicle_id": vid}).json()
        assert any(b["id"] == bid for b in lst)

        # PUT update by owner
        rp = requests.put(f"{API}/service-bills/{bid}", headers=_hdr(user_token),
                         json={"total_amount": 4700, "remarks": "TEST_bill upd"})
        assert rp.status_code == 200
        assert rp.json()["total_amount"] == 4700

        # non-owner non-admin cannot update
        emailY = f"TEST_sby_{uuid.uuid4().hex[:6]}@example.com"
        requests.post(f"{API}/admin/users", headers=_hdr(admin_token),
                      json={"name": "Y", "email": emailY, "password": "Passw0rd!", "role": "user"})
        tokY = requests.post(f"{API}/auth/login", json={"email": emailY, "password": "Passw0rd!"}).json()["token"]
        r_forbid = requests.put(f"{API}/service-bills/{bid}", headers=_hdr(tokY), json={"remarks": "hax"})
        assert r_forbid.status_code == 403

        # summary
        rs = requests.get(f"{API}/reports/vehicle-service-summary/{vid}", headers=_hdr(admin_token))
        assert rs.status_code == 200
        s = rs.json()
        for k in ("total_service_amount", "bill_count", "request_count", "pending_requests", "approved_requests"):
            assert k in s
        assert s["bill_count"] >= 1
        assert s["total_service_amount"] >= 4700

        # receipt upload — unsupported content type -> 400
        r_bad = requests.post(f"{API}/service-bills/{bid}/receipt", headers=_hdr(user_token),
                              files={"file": ("a.txt", b"hi", "text/plain")})
        assert r_bad.status_code == 400

        # valid PNG upload
        png = _make_png_bytes()
        r_img = requests.post(f"{API}/service-bills/{bid}/receipt", headers=_hdr(user_token),
                              files={"file": ("bill.png", png, "image/png")})
        if r_img.status_code == 503:
            pytest.skip("Object storage unavailable")
        assert r_img.status_code == 200, r_img.text
        bp = r_img.json()["bill_path"]
        assert bp

        # /api/files serves service-bill photo with same authz rules
        # owner ok
        rf_owner = requests.get(f"{API}/files/{bp}", headers=_hdr(user_token))
        assert rf_owner.status_code == 200
        assert rf_owner.headers["content-type"].startswith("image/")
        # admin ok
        rf_adm = requests.get(f"{API}/files/{bp}", headers=_hdr(admin_token))
        assert rf_adm.status_code == 200
        # other user 403
        rf_other = requests.get(f"{API}/files/{bp}", headers=_hdr(tokY))
        assert rf_other.status_code == 403
        # no auth 401
        rf_unauth = requests.get(f"{API}/files/{bp}")
        assert rf_unauth.status_code == 401

        # non-owner cannot upload receipt
        r_forbid2 = requests.post(f"{API}/service-bills/{bid}/receipt", headers=_hdr(tokY),
                                  files={"file": ("bill.png", png, "image/png")})
        assert r_forbid2.status_code == 403

        # DELETE — non-owner cannot
        r_del_forbid = requests.delete(f"{API}/service-bills/{bid}", headers=_hdr(tokY))
        assert r_del_forbid.status_code == 403
        # owner can
        r_del = requests.delete(f"{API}/service-bills/{bid}", headers=_hdr(user_token))
        assert r_del.status_code == 200

        # cleanup
        requests.delete(f"{API}/vehicles/{vid}", headers=_hdr(admin_token))

    def test_ocr_endpoint_schema(self, user_token):
        png = _make_png_bytes()
        r = requests.post(f"{API}/service-bills/ocr", headers=_hdr(user_token),
                          files={"file": ("bill.png", png, "image/png")}, timeout=90)
        if r.status_code in (502, 503):
            pytest.skip(f"OCR/LLM unavailable in env: {r.status_code} {r.text[:200]}")
        assert r.status_code == 200, r.text
        d = r.json()
        for k in ("vehicle_number", "date", "total_amount", "vendor", "items", "remarks", "raw"):
            assert k in d, f"missing key {k}"
        assert isinstance(d["items"], list)


# ---------- Iteration 6: Notifications ----------
class TestIter6Notifications:
    def test_list_read_and_read_all(self, admin_token, user_token):
        # Create a vehicle + request to guarantee a notification lands on admin
        vid = requests.post(f"{API}/vehicles", headers=_hdr(admin_token),
                            json={"number": f"NT-{uuid.uuid4().hex[:6].upper()}", "name": "NT",
                                  "fuel_type": "Petrol", "initial_odometer": 0}).json()["id"]
        rid = requests.post(f"{API}/service-requests", headers=_hdr(user_token),
                            json={"vehicle_id": vid, "kind": "routine", "odometer": 1000,
                                  "title": "Notif test", "description": "d",
                                  "estimated_cost": 1}).json()["id"]

        # admin list (all + unread_only)
        all_n = requests.get(f"{API}/notifications", headers=_hdr(admin_token)).json()
        assert isinstance(all_n, list)
        target = next(n for n in all_n if rid in (n.get("link") or ""))
        unread_n = requests.get(f"{API}/notifications", headers=_hdr(admin_token),
                                params={"unread_only": "true"}).json()
        assert any(n["id"] == target["id"] for n in unread_n)

        # mark one as read
        rr = requests.post(f"{API}/notifications/{target['id']}/read", headers=_hdr(admin_token))
        assert rr.status_code == 200
        unread_after = requests.get(f"{API}/notifications", headers=_hdr(admin_token),
                                    params={"unread_only": "true"}).json()
        assert not any(n["id"] == target["id"] for n in unread_after)

        # cannot mark someone else's notification
        r_bad = requests.post(f"{API}/notifications/{target['id']}/read", headers=_hdr(user_token))
        assert r_bad.status_code == 404

        # generate more admin notifications and use read-all
        for i in range(2):
            requests.post(f"{API}/service-requests", headers=_hdr(user_token),
                          json={"vehicle_id": vid, "kind": "routine", "odometer": 1500 + i,
                                "title": f"Bulk {i}", "description": "d",
                                "estimated_cost": 1})
        ra = requests.post(f"{API}/notifications/read-all", headers=_hdr(admin_token))
        assert ra.status_code == 200
        left = requests.get(f"{API}/notifications", headers=_hdr(admin_token),
                            params={"unread_only": "true"}).json()
        assert left == []

        # notifications endpoint requires auth
        r_unauth = requests.get(f"{API}/notifications")
        assert r_unauth.status_code == 401

        # cleanup
        for req in requests.get(f"{API}/service-requests", headers=_hdr(admin_token),
                                params={"vehicle_id": vid}).json():
            requests.delete(f"{API}/service-requests/{req['id']}", headers=_hdr(admin_token))
        requests.delete(f"{API}/vehicles/{vid}", headers=_hdr(admin_token))


# ---------- Iter 7 ----------
class TestIter7Vehicles:
    def test_vehicle_persists_service_intervals(self, admin_token):
        payload = {"number": f"TEST-IV{uuid.uuid4().hex[:5].upper()}", "name": "IntervalCar",
                   "fuel_type": "Petrol", "initial_odometer": 100,
                   "service_interval_km": 7500, "service_interval_months": 4}
        r = requests.post(f"{API}/vehicles", headers=_hdr(admin_token), json=payload)
        assert r.status_code == 200, r.text
        d = r.json()
        vid = d["id"]
        assert d["service_interval_km"] == 7500
        assert d["service_interval_months"] == 4
        # GET verifies persistence
        got = requests.get(f"{API}/vehicles", headers=_hdr(admin_token)).json()
        row = next(x for x in got if x["id"] == vid)
        assert row["service_interval_km"] == 7500
        assert row["service_interval_months"] == 4
        requests.delete(f"{API}/vehicles/{vid}", headers=_hdr(admin_token))

    def test_vehicle_defaults_intervals(self, admin_token):
        payload = {"number": f"TEST-DF{uuid.uuid4().hex[:5].upper()}", "name": "Def",
                   "fuel_type": "Petrol", "initial_odometer": 0}
        r = requests.post(f"{API}/vehicles", headers=_hdr(admin_token), json=payload)
        assert r.status_code == 200
        d = r.json()
        assert d.get("service_interval_km") == 10000
        assert d.get("service_interval_months") == 6
        requests.delete(f"{API}/vehicles/{d['id']}", headers=_hdr(admin_token))


class TestIter7ServiceLogs:
    @classmethod
    def _mk_vehicle(cls, tok, initial=0):
        r = requests.post(f"{API}/vehicles", headers=_hdr(tok),
                          json={"number": f"SL-{uuid.uuid4().hex[:5].upper()}",
                                "name": "SLCar", "fuel_type": "Petrol",
                                "initial_odometer": initial})
        assert r.status_code == 200, r.text
        return r.json()["id"]

    def test_routine_log_autotitles_and_persists(self, user_token, admin_token):
        vid = self._mk_vehicle(admin_token)
        r = requests.post(f"{API}/service-logs", headers=_hdr(user_token),
                          json={"vehicle_id": vid, "kind": "routine", "odometer": 5000})
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["kind"] == "routine"
        assert d["title"] == "Routine service"
        assert d["odometer"] == 5000
        assert "id" in d and d["user_id"]
        lid = d["id"]
        # GET filters
        got = requests.get(f"{API}/service-logs", headers=_hdr(user_token),
                          params={"vehicle_id": vid}).json()
        assert any(x["id"] == lid for x in got)
        by_kind = requests.get(f"{API}/service-logs", headers=_hdr(user_token),
                              params={"vehicle_id": vid, "kind": "routine"}).json()
        assert all(x["kind"] == "routine" for x in by_kind)
        assert any(x["id"] == lid for x in by_kind)
        # cleanup
        requests.delete(f"{API}/service-logs/{lid}", headers=_hdr(user_token))
        requests.delete(f"{API}/vehicles/{vid}", headers=_hdr(admin_token))

    def test_repair_requires_title(self, user_token, admin_token):
        vid = self._mk_vehicle(admin_token)
        # missing title
        r = requests.post(f"{API}/service-logs", headers=_hdr(user_token),
                          json={"vehicle_id": vid, "kind": "repair", "odometer": 6000})
        assert r.status_code == 400
        # empty title
        r2 = requests.post(f"{API}/service-logs", headers=_hdr(user_token),
                          json={"vehicle_id": vid, "kind": "repair", "odometer": 6000, "title": "   "})
        assert r2.status_code == 400
        # with title succeeds
        r3 = requests.post(f"{API}/service-logs", headers=_hdr(user_token),
                          json={"vehicle_id": vid, "kind": "repair", "odometer": 6000, "title": "Clutch replacement"})
        assert r3.status_code == 200
        assert r3.json()["title"] == "Clutch replacement"
        requests.delete(f"{API}/service-logs/{r3.json()['id']}", headers=_hdr(user_token))
        requests.delete(f"{API}/vehicles/{vid}", headers=_hdr(admin_token))

    def test_role_scoping_and_delete_permissions(self, user_token, admin_token, user_id):
        vid = self._mk_vehicle(admin_token)
        # user creates log
        r = requests.post(f"{API}/service-logs", headers=_hdr(user_token),
                          json={"vehicle_id": vid, "kind": "routine", "odometer": 3000})
        assert r.status_code == 200
        lid = r.json()["id"]
        # admin sees it (all)
        adm_list = requests.get(f"{API}/service-logs", headers=_hdr(admin_token),
                               params={"vehicle_id": vid}).json()
        assert any(x["id"] == lid for x in adm_list)
        # user sees only own — verify by checking all user_id matches
        own = requests.get(f"{API}/service-logs", headers=_hdr(user_token)).json()
        assert all(x["user_id"] == user_id for x in own)
        # Create another user; they cannot delete
        other_email = f"TEST_o_{uuid.uuid4().hex[:6]}@example.com"
        rc = requests.post(f"{API}/admin/users", headers=_hdr(admin_token),
                           json={"name": "O", "email": other_email, "password": "Passw0rd!", "role": "user"})
        assert rc.status_code == 200
        oid = rc.json()["id"]
        other_tok = requests.post(f"{API}/auth/login",
                                  json={"email": other_email, "password": "Passw0rd!"}).json()["token"]
        rf = requests.delete(f"{API}/service-logs/{lid}", headers=_hdr(other_tok))
        assert rf.status_code == 403
        # admin can delete
        ra = requests.delete(f"{API}/service-logs/{lid}", headers=_hdr(admin_token))
        assert ra.status_code == 200
        # cleanup
        requests.delete(f"{API}/admin/users/{oid}", headers=_hdr(admin_token))
        requests.delete(f"{API}/vehicles/{vid}", headers=_hdr(admin_token))


class TestIter7Reports:
    @classmethod
    def _mk_vehicle(cls, tok, initial=1000, interval_km=10000, interval_months=6):
        r = requests.post(f"{API}/vehicles", headers=_hdr(tok),
                          json={"number": f"RP-{uuid.uuid4().hex[:5].upper()}",
                                "name": "RepCar", "fuel_type": "Petrol",
                                "initial_odometer": initial,
                                "service_interval_km": interval_km,
                                "service_interval_months": interval_months})
        assert r.status_code == 200, r.text
        return r.json()["id"]

    def test_service_reminders_status_categories(self, admin_token, user_token):
        # Vehicle with no history -> using initial_odometer, refuel high odometer to overdue
        v_over = self._mk_vehicle(admin_token, initial=0, interval_km=10000)
        # refuel with high odometer -> current 20000 vs baseline 0 => overdue
        requests.post(f"{API}/refuels", headers=_hdr(user_token),
                      json={"vehicle_id": v_over, "odometer": 20000, "litres": 10,
                            "rate": 100, "amount": 1000})

        # OK vehicle: routine service done recently at same odometer
        v_ok = self._mk_vehicle(admin_token, initial=0, interval_km=10000)
        requests.post(f"{API}/service-logs", headers=_hdr(user_token),
                      json={"vehicle_id": v_ok, "kind": "routine", "odometer": 5000})
        requests.post(f"{API}/refuels", headers=_hdr(user_token),
                      json={"vehicle_id": v_ok, "odometer": 5100, "litres": 10, "rate": 100, "amount": 1000})

        # Due soon vehicle: interval 10000, last service at 0, current at 8600 (>85%)
        v_soon = self._mk_vehicle(admin_token, initial=0, interval_km=10000)
        requests.post(f"{API}/service-logs", headers=_hdr(user_token),
                      json={"vehicle_id": v_soon, "kind": "routine", "odometer": 0})
        requests.post(f"{API}/refuels", headers=_hdr(user_token),
                      json={"vehicle_id": v_soon, "odometer": 8700, "litres": 10, "rate": 100, "amount": 1000})

        r = requests.get(f"{API}/reports/service-reminders", headers=_hdr(admin_token))
        assert r.status_code == 200, r.text
        arr = r.json()
        assert isinstance(arr, list)
        by_id = {x["vehicle_id"]: x for x in arr}
        assert v_over in by_id and by_id[v_over]["status"] == "overdue"
        assert v_ok in by_id and by_id[v_ok]["status"] == "ok"
        assert v_soon in by_id and by_id[v_soon]["status"] == "due_soon"
        # schema check
        for row in [by_id[v_over], by_id[v_ok], by_id[v_soon]]:
            for key in ["current_odometer", "last_service_odometer", "km_since_service",
                        "months_since_service", "interval_km", "interval_months",
                        "km_remaining", "months_remaining", "status"]:
                assert key in row, f"missing {key}"
            assert row["status"] in {"overdue", "due_soon", "ok"}

        # cleanup
        for vid in [v_over, v_ok, v_soon]:
            requests.delete(f"{API}/vehicles/{vid}", headers=_hdr(admin_token))

    def test_vehicle_timeline_range_and_sort(self, admin_token, user_token):
        vid = self._mk_vehicle(admin_token, initial=100)
        # refuel + service_log + bill in range
        r1 = requests.post(f"{API}/refuels", headers=_hdr(user_token),
                           json={"vehicle_id": vid, "odometer": 200, "litres": 10,
                                 "rate": 100, "amount": 1000,
                                 "refuelled_at": "2026-05-01T10:00:00Z"})
        assert r1.status_code == 200, r1.text
        r2 = requests.post(f"{API}/refuels", headers=_hdr(user_token),
                           json={"vehicle_id": vid, "odometer": 500, "litres": 12,
                                 "rate": 100, "amount": 1200,
                                 "refuelled_at": "2026-06-01T10:00:00Z"})
        assert r2.status_code == 200
        rl = requests.post(f"{API}/service-logs", headers=_hdr(user_token),
                           json={"vehicle_id": vid, "kind": "routine", "odometer": 300,
                                 "date": "2026-05-15T10:00:00Z"})
        assert rl.status_code == 200
        rb = requests.post(f"{API}/service-bills", headers=_hdr(user_token),
                           json={"vehicle_id": vid, "date": "2026-05-20", "total_amount": 500,
                                 "vendor": "TestVendor"})
        assert rb.status_code == 200

        # out-of-range refuel
        r_out = requests.post(f"{API}/refuels", headers=_hdr(user_token),
                              json={"vehicle_id": vid, "odometer": 800, "litres": 5,
                                    "rate": 100, "amount": 500,
                                    "refuelled_at": "2025-01-01T10:00:00Z"})
        assert r_out.status_code == 200

        r = requests.get(f"{API}/reports/vehicle-timeline/{vid}",
                        headers=_hdr(admin_token),
                        params={"date_from": "2026-05-01", "date_to": "2026-06-30",
                                "sort": "odometer"})
        assert r.status_code == 200, r.text
        data = r.json()
        assert "events" in data and "totals" in data
        kinds = {e["kind"] for e in data["events"]}
        assert {"fuel", "routine", "bill"}.issubset(kinds)
        # out-of-range refuel excluded
        assert not any(e.get("id") == r_out.json()["id"] for e in data["events"])
        # sort by odometer: nones last, then ascending. Fuel odo 200, routine 300, fuel 500, bill None
        odos = [e.get("odometer") for e in data["events"]]
        # ignore None trailing
        non_none = [o for o in odos if o is not None]
        assert non_none == sorted(non_none)

        # Totals
        totals = data["totals"]
        assert totals["fuel"] == 1000 + 1200
        assert totals["service"] == 500
        assert totals["total"] == 2700
        # total_km within window: 500 - 200 = 300
        assert totals["km"] == 300
        assert totals["cost_per_km"] == round(2700 / 300, 2)

        # sort by date
        r2 = requests.get(f"{API}/reports/vehicle-timeline/{vid}", headers=_hdr(admin_token),
                          params={"date_from": "2026-05-01", "date_to": "2026-06-30", "sort": "date"})
        assert r2.status_code == 200
        dates = [e.get("date") or "" for e in r2.json()["events"]]
        assert dates == sorted(dates)

        # 404 for unknown vehicle
        r404 = requests.get(f"{API}/reports/vehicle-timeline/does-not-exist",
                           headers=_hdr(admin_token))
        assert r404.status_code == 404

        # cleanup
        requests.delete(f"{API}/vehicles/{vid}", headers=_hdr(admin_token))

    def test_routine_analysis(self, admin_token, user_token):
        vid = TestIter7ServiceLogs._mk_vehicle(admin_token)
        # <2 logs: nulls
        r0 = requests.get(f"{API}/reports/routine-analysis/{vid}", headers=_hdr(admin_token))
        assert r0.status_code == 200
        d0 = r0.json()
        assert d0["count"] == 0 and d0["avg_km_between"] is None and d0["intervals"] == []

        # add one routine, still <2
        requests.post(f"{API}/service-logs", headers=_hdr(user_token),
                     json={"vehicle_id": vid, "kind": "routine", "odometer": 5000})
        r1 = requests.get(f"{API}/reports/routine-analysis/{vid}", headers=_hdr(admin_token))
        assert r1.json()["avg_km_between"] is None

        # two more, now 3 => 2 intervals
        requests.post(f"{API}/service-logs", headers=_hdr(user_token),
                     json={"vehicle_id": vid, "kind": "routine", "odometer": 15000})
        requests.post(f"{API}/service-logs", headers=_hdr(user_token),
                     json={"vehicle_id": vid, "kind": "routine", "odometer": 22000})
        r2 = requests.get(f"{API}/reports/routine-analysis/{vid}", headers=_hdr(admin_token))
        assert r2.status_code == 200
        d2 = r2.json()
        assert d2["count"] == 3
        assert len(d2["intervals"]) == 2
        # (10000 + 7000)/2 = 8500
        assert d2["avg_km_between"] == 8500.0
        requests.delete(f"{API}/vehicles/{vid}", headers=_hdr(admin_token))

    def test_vehicle_service_summary_new_fields(self, admin_token, user_token):
        vid = TestIter7Reports._mk_vehicle(admin_token, initial=0)
        # 2 refuels + 1 service bill + 1 routine + 1 repair
        requests.post(f"{API}/refuels", headers=_hdr(user_token),
                     json={"vehicle_id": vid, "odometer": 100, "litres": 10, "rate": 100, "amount": 1000})
        requests.post(f"{API}/refuels", headers=_hdr(user_token),
                     json={"vehicle_id": vid, "odometer": 600, "litres": 12, "rate": 100, "amount": 1200})
        requests.post(f"{API}/service-bills", headers=_hdr(user_token),
                     json={"vehicle_id": vid, "date": "2026-06-01", "total_amount": 800})
        requests.post(f"{API}/service-logs", headers=_hdr(user_token),
                     json={"vehicle_id": vid, "kind": "routine", "odometer": 400})
        requests.post(f"{API}/service-logs", headers=_hdr(user_token),
                     json={"vehicle_id": vid, "kind": "repair", "odometer": 500, "title": "Wiper"})

        r = requests.get(f"{API}/reports/vehicle-service-summary/{vid}", headers=_hdr(admin_token))
        assert r.status_code == 200, r.text
        d = r.json()
        for key in ["total_fuel_amount", "total_amount", "total_km",
                    "tco_per_km", "routine_count", "repair_count"]:
            assert key in d, f"missing {key}"
        assert d["routine_count"] == 1
        assert d["repair_count"] == 1
        assert d["total_fuel_amount"] == 2200
        # total_km = 600 - 100 = 500 ; total spend fuel+service = 2200+800=3000
        assert d["total_km"] == 500
        assert d["total_amount"] == 3000
        assert d["tco_per_km"] == round(3000 / 500, 2)

        requests.delete(f"{API}/vehicles/{vid}", headers=_hdr(admin_token))


class TestIter7BillMatching:
    def test_service_bill_stores_service_request_id(self, admin_token, user_token):
        vr = requests.post(f"{API}/vehicles", headers=_hdr(admin_token),
                          json={"number": f"BM-{uuid.uuid4().hex[:5].upper()}",
                                "name": "BM", "fuel_type": "Petrol", "initial_odometer": 0})
        assert vr.status_code == 200
        vid = vr.json()["id"]
        # create a request
        req = requests.post(f"{API}/service-requests", headers=_hdr(user_token),
                           json={"vehicle_id": vid, "kind": "repair", "odometer": 5000,
                                 "title": "Brake pads",
                                 "description": "d", "reason": "wear",
                                 "estimated_cost": 500, "urgency": "normal"})
        assert req.status_code == 200
        rid = req.json()["id"]
        # approve it
        ap = requests.post(f"{API}/service-requests/{rid}/approve", headers=_hdr(admin_token),
                          json={"admin_note": "ok"})
        assert ap.status_code == 200
        # create bill referencing service_request_id
        rb = requests.post(f"{API}/service-bills", headers=_hdr(user_token),
                          json={"vehicle_id": vid, "date": "2026-06-15",
                                "total_amount": 480, "service_request_id": rid,
                                "vendor": "V"})
        assert rb.status_code == 200, rb.text
        bill = rb.json()
        assert bill["service_request_id"] == rid
        # GET verifies persistence
        got = requests.get(f"{API}/service-bills", headers=_hdr(admin_token),
                          params={"vehicle_id": vid}).json()
        row = next(x for x in got if x["id"] == bill["id"])
        assert row["service_request_id"] == rid

        # cleanup
        requests.delete(f"{API}/service-bills/{bill['id']}", headers=_hdr(admin_token))
        requests.delete(f"{API}/service-requests/{rid}", headers=_hdr(admin_token))
        requests.delete(f"{API}/vehicles/{vid}", headers=_hdr(admin_token))


class TestIter7OCRGemini3Pro:
    def test_ocr_endpoint_returns_schema(self, admin_token):
        # Generate a minimal real PNG using Pillow
        try:
            from PIL import Image
        except Exception:
            pytest.skip("Pillow not available")
        buf = io.BytesIO()
        Image.new("RGB", (400, 200), (255, 255, 255)).save(buf, format="PNG")
        buf.seek(0)
        files = {"file": ("bill.png", buf.getvalue(), "image/png")}
        # Gemini 3 Pro can be slow; retry once if gateway 502
        r = None
        for _ in range(2):
            r = requests.post(f"{API}/service-bills/ocr", headers=_hdr(admin_token), files=files, timeout=180)
            if r.status_code != 502:
                break
        assert r.status_code == 200, f"OCR failed: {r.status_code} {r.text[:400]}"
        d = r.json()
        for k in ["vendor", "date", "total_amount", "items"]:
            assert k in d
        assert isinstance(d.get("items"), list)



# ---------- Iteration 10: Simplified New Request shape ----------
class TestIter10ServiceRequestsSimplified:
    """Simplified New Request: kind+vehicle+odometer required; repair also requires reason."""

    def _mk_vehicle(self, tok):
        return requests.post(f"{API}/vehicles", headers=_hdr(tok),
                             json={"number": f"SR10-{uuid.uuid4().hex[:5].upper()}", "name": "SR10",
                                   "fuel_type": "Petrol", "initial_odometer": 0}).json()["id"]

    def test_routine_minimal_payload_succeeds(self, admin_token, user_token):
        vid = self._mk_vehicle(admin_token)
        r = requests.post(f"{API}/service-requests", headers=_hdr(user_token),
                          json={"vehicle_id": vid, "kind": "routine", "odometer": 27500})
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["kind"] == "routine"
        assert d["odometer"] == 27500
        assert d["title"] == "Routine service"
        assert d["status"] == "pending"
        # verify persisted via GET
        lst = requests.get(f"{API}/service-requests", headers=_hdr(admin_token),
                           params={"vehicle_id": vid}).json()
        got = next(x for x in lst if x["id"] == d["id"])
        assert got["title"] == "Routine service"
        assert got["odometer"] == 27500
        requests.delete(f"{API}/service-requests/{d['id']}", headers=_hdr(admin_token))
        requests.delete(f"{API}/vehicles/{vid}", headers=_hdr(admin_token))

    def test_repair_without_reason_400(self, admin_token, user_token):
        vid = self._mk_vehicle(admin_token)
        r = requests.post(f"{API}/service-requests", headers=_hdr(user_token),
                          json={"vehicle_id": vid, "kind": "repair", "odometer": 27600})
        assert r.status_code == 400, r.text
        assert "reason" in r.text.lower()
        requests.delete(f"{API}/vehicles/{vid}", headers=_hdr(admin_token))

    def test_repair_with_reason_succeeds_and_title_defaults_to_reason(self, admin_token, user_token):
        vid = self._mk_vehicle(admin_token)
        long_reason = "Squeaking noise while braking at low speeds especially after rain " * 3
        r = requests.post(f"{API}/service-requests", headers=_hdr(user_token),
                          json={"vehicle_id": vid, "kind": "repair", "odometer": 27600,
                                "reason": long_reason})
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["kind"] == "repair"
        assert d["reason"].startswith("Squeaking noise")
        # title auto-defaulted to reason[:80]
        assert d["title"] == long_reason.strip()[:80]
        assert len(d["title"]) <= 80
        requests.delete(f"{API}/service-requests/{d['id']}", headers=_hdr(admin_token))
        requests.delete(f"{API}/vehicles/{vid}", headers=_hdr(admin_token))

    def test_missing_odometer_returns_422(self, admin_token, user_token):
        vid = self._mk_vehicle(admin_token)
        r = requests.post(f"{API}/service-requests", headers=_hdr(user_token),
                          json={"vehicle_id": vid, "kind": "routine"})
        assert r.status_code == 422
        requests.delete(f"{API}/vehicles/{vid}", headers=_hdr(admin_token))

    def test_approve_and_notifications_flow_still_works(self, admin_token, user_token):
        vid = self._mk_vehicle(admin_token)
        rid = requests.post(f"{API}/service-requests", headers=_hdr(user_token),
                            json={"vehicle_id": vid, "kind": "routine", "odometer": 28000}).json()["id"]
        # admin notified
        n = requests.get(f"{API}/notifications", headers=_hdr(admin_token),
                         params={"unread_only": "true"}).json()
        assert any(rid in (x.get("link") or "") and x.get("kind") == "service_request" for x in n)
        # approve
        ap = requests.post(f"{API}/service-requests/{rid}/approve",
                          headers=_hdr(admin_token), json={"admin_note": "ok"})
        assert ap.status_code == 200
        # user notified of approval
        un = requests.get(f"{API}/notifications", headers=_hdr(user_token)).json()
        assert any(x.get("kind") == "service_approved" for x in un)
        requests.delete(f"{API}/service-requests/{rid}", headers=_hdr(admin_token))
        requests.delete(f"{API}/vehicles/{vid}", headers=_hdr(admin_token))

    def test_vehicle_timeline_includes_approved_service_requests(self, admin_token, user_token):
        vid = self._mk_vehicle(admin_token)
        rid = requests.post(f"{API}/service-requests", headers=_hdr(user_token),
                            json={"vehicle_id": vid, "kind": "routine", "odometer": 29000}).json()["id"]
        requests.post(f"{API}/service-requests/{rid}/approve",
                      headers=_hdr(admin_token), json={})
        # timeline
        tl = requests.get(f"{API}/reports/vehicle-timeline/{vid}", headers=_hdr(admin_token)).json()
        rows = tl if isinstance(tl, list) else tl.get("events") or tl.get("rows") or []
        matched = [x for x in rows if x.get("odometer") == 29000 and x.get("kind") == "routine"]
        assert matched, f"routine service request not in timeline: {rows}"
        requests.delete(f"{API}/service-requests/{rid}", headers=_hdr(admin_token))
        requests.delete(f"{API}/vehicles/{vid}", headers=_hdr(admin_token))

    def test_service_reminders_use_approved_service_requests(self, admin_token, user_token):
        # Create vehicle with service interval, then an approved routine service request
        vr = requests.post(f"{API}/vehicles", headers=_hdr(admin_token),
                           json={"number": f"SREM-{uuid.uuid4().hex[:5].upper()}", "name": "REM",
                                 "fuel_type": "Petrol", "initial_odometer": 0,
                                 "service_interval_km": 10000})
        vid = vr.json()["id"]
        rid = requests.post(f"{API}/service-requests", headers=_hdr(user_token),
                            json={"vehicle_id": vid, "kind": "routine", "odometer": 5000}).json()["id"]
        requests.post(f"{API}/service-requests/{rid}/approve",
                      headers=_hdr(admin_token), json={})
        rem = requests.get(f"{API}/reports/service-reminders", headers=_hdr(admin_token)).json()
        rows = rem if isinstance(rem, list) else rem.get("vehicles") or []
        row = next((x for x in rows if x.get("vehicle_id") == vid or (x.get("vehicle") or {}).get("id") == vid), None)
        assert row, f"reminder row missing for vehicle {vid}: {rows}"
        # last_service_odometer should now be 5000 (from service-request, not initial_odometer)
        last = row.get("last_service_odometer")
        assert last == 5000, f"expected last_service_odometer=5000, got {last}"
        requests.delete(f"{API}/service-requests/{rid}", headers=_hdr(admin_token))
        requests.delete(f"{API}/vehicles/{vid}", headers=_hdr(admin_token))
