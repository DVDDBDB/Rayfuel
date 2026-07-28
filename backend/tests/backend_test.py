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
    assert data["user"]["role"] == "admin"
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
