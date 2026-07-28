import os
import io
import base64
import uuid
import time
from pathlib import Path

import pytest
import requests
from dotenv import dotenv_values

frontend_env = dotenv_values("/app/frontend/.env")
BASE_URL = (os.environ.get("REACT_APP_BACKEND_URL") or frontend_env.get("REACT_APP_BACKEND_URL")).rstrip("/")
API = f"{BASE_URL}/api"

ADMIN_EMAIL = "admin@fueltrack.app"
ADMIN_PASSWORD = "admin123"


# ---------- Fixtures ----------
@pytest.fixture(scope="session")
def admin_token():
    r = requests.post(f"{API}/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert r.status_code == 200, f"Admin login failed: {r.status_code} {r.text}"
    data = r.json()
    assert data["user"]["role"] == "admin"
    return data["token"]


@pytest.fixture(scope="session")
def user_creds():
    return {
        "name": "Test User",
        "email": f"TEST_user_{uuid.uuid4().hex[:8]}@example.com",
        "password": "Passw0rd!",
    }


@pytest.fixture(scope="session")
def user_token(user_creds):
    r = requests.post(f"{API}/auth/register", json=user_creds)
    assert r.status_code == 200, f"Register failed: {r.status_code} {r.text}"
    data = r.json()
    assert data["user"]["role"] == "user"
    return data["token"]


def _hdr(tok):
    return {"Authorization": f"Bearer {tok}"}


# ---------- Auth tests ----------
class TestAuth:
    def test_login_admin(self, admin_token):
        assert isinstance(admin_token, str) and len(admin_token) > 20

    def test_login_bad_password(self):
        r = requests.post(f"{API}/auth/login", json={"email": ADMIN_EMAIL, "password": "wrong"})
        assert r.status_code == 401

    def test_register_duplicate(self, user_creds, user_token):
        r = requests.post(f"{API}/auth/register", json=user_creds)
        assert r.status_code == 400

    def test_me_with_token(self, admin_token):
        r = requests.get(f"{API}/auth/me", headers=_hdr(admin_token))
        assert r.status_code == 200
        assert r.json()["email"] == ADMIN_EMAIL
        assert r.json()["role"] == "admin"

    def test_me_no_token(self):
        r = requests.get(f"{API}/auth/me")
        assert r.status_code == 401

    def test_me_invalid_token(self):
        r = requests.get(f"{API}/auth/me", headers=_hdr("garbage.token.value"))
        assert r.status_code == 401


# ---------- Vehicle tests ----------
class TestVehicles:
    created_ids = []

    def test_user_cannot_create(self, user_token):
        r = requests.post(f"{API}/vehicles", headers=_hdr(user_token),
                          json={"number": f"TEST-{uuid.uuid4().hex[:6]}", "name": "X", "fuel_type": "Petrol"})
        assert r.status_code == 403

    def test_admin_create(self, admin_token):
        num = f"TEST-{uuid.uuid4().hex[:6].upper()}"
        r = requests.post(f"{API}/vehicles", headers=_hdr(admin_token),
                          json={"number": num, "name": "TestCar", "fuel_type": "Petrol", "initial_odometer": 25000})
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["number"] == num.upper()
        assert d["name"] == "TestCar"
        assert "id" in d
        TestVehicles.created_ids.append(d["id"])
        # GET verifies persistence
        r2 = requests.get(f"{API}/vehicles", headers=_hdr(admin_token))
        assert r2.status_code == 200
        assert any(v["id"] == d["id"] for v in r2.json())

    def test_duplicate_vehicle_number(self, admin_token):
        num = f"DUP-{uuid.uuid4().hex[:6].upper()}"
        r1 = requests.post(f"{API}/vehicles", headers=_hdr(admin_token),
                           json={"number": num, "name": "A"})
        assert r1.status_code == 200
        TestVehicles.created_ids.append(r1.json()["id"])
        r2 = requests.post(f"{API}/vehicles", headers=_hdr(admin_token),
                           json={"number": num, "name": "B"})
        assert r2.status_code == 400

    def test_list_as_user(self, user_token):
        r = requests.get(f"{API}/vehicles", headers=_hdr(user_token))
        assert r.status_code == 200
        assert isinstance(r.json(), list)

    def test_update_admin(self, admin_token):
        vid = TestVehicles.created_ids[0]
        r = requests.put(f"{API}/vehicles/{vid}", headers=_hdr(admin_token),
                         json={"number": "TEST-UPD", "name": "UpdatedName", "fuel_type": "Diesel"})
        assert r.status_code == 200
        assert r.json()["name"] == "UpdatedName"
        assert r.json()["fuel_type"] == "Diesel"

    def test_user_cannot_delete(self, user_token, admin_token):
        vid = TestVehicles.created_ids[-1]
        r = requests.delete(f"{API}/vehicles/{vid}", headers=_hdr(user_token))
        assert r.status_code == 403


# ---------- Refuels + Reports ----------
class TestRefuelsAndReports:
    vid = None
    refuel_ids = []

    def test_create_vehicle_for_refuels(self, admin_token):
        num = f"MILEAGE-{uuid.uuid4().hex[:6].upper()}"
        r = requests.post(f"{API}/vehicles", headers=_hdr(admin_token),
                          json={"number": num, "name": "MileageCar", "fuel_type": "Petrol",
                                "initial_odometer": 25000})
        assert r.status_code == 200
        TestRefuelsAndReports.vid = r.json()["id"]
        TestVehicles.created_ids.append(TestRefuelsAndReports.vid)

    def test_two_refuels_mileage(self, user_token, admin_token):
        vid = TestRefuelsAndReports.vid
        # First fillup: odo 25400, litres 25
        r1 = requests.post(f"{API}/refuels", headers=_hdr(user_token), json={
            "vehicle_id": vid, "odometer": 25400, "litres": 25, "rate": 100, "amount": 2500,
            "station": "IOCL", "fuel_type": "Petrol",
            "refuelled_at": "2025-01-01T10:00:00+00:00",
        })
        assert r1.status_code == 200, r1.text
        TestRefuelsAndReports.refuel_ids.append(r1.json()["id"])

        # Second fillup: odo 25850, litres 30
        r2 = requests.post(f"{API}/refuels", headers=_hdr(user_token), json={
            "vehicle_id": vid, "odometer": 25850, "litres": 30, "rate": 105, "amount": 3150,
            "station": "HPCL", "fuel_type": "Petrol",
            "refuelled_at": "2025-01-15T10:00:00+00:00",
        })
        assert r2.status_code == 200, r2.text
        d = r2.json()
        TestRefuelsAndReports.refuel_ids.append(d["id"])
        # enriched
        assert d.get("km_since_last") == 450
        assert d.get("mileage") == 15.0
        assert d.get("cost_per_km") == 7.0

    def test_list_refuels_filter(self, user_token):
        r = requests.get(f"{API}/refuels", headers=_hdr(user_token),
                         params={"vehicle_id": TestRefuelsAndReports.vid})
        assert r.status_code == 200
        docs = r.json()
        assert len(docs) >= 2
        # newest first, second refuel should be enriched
        newest = docs[0]
        assert newest["mileage"] == 15.0

    def test_report_summary(self, user_token):
        r = requests.get(f"{API}/reports/summary", headers=_hdr(user_token))
        assert r.status_code == 200
        data = r.json()
        for k in ["totals", "per_vehicle", "worst_vehicle", "best_vehicle", "daily_spend", "station_spend"]:
            assert k in data
        for period in ["day", "week", "month"]:
            assert period in data["totals"]
            assert "amount" in data["totals"][period]
        # Find our vehicle in per_vehicle
        my = next((p for p in data["per_vehicle"] if p["id"] == TestRefuelsAndReports.vid), None)
        assert my is not None
        assert my["avg_mileage"] == 15.0
        assert my["total_km"] == 450.0
        assert my["cost_per_km"] == 7.0

    def test_economy_trend(self, user_token):
        r = requests.get(f"{API}/reports/economy/{TestRefuelsAndReports.vid}",
                         headers=_hdr(user_token))
        assert r.status_code == 200
        data = r.json()
        assert data["vehicle_id"] == TestRefuelsAndReports.vid
        assert len(data["trend"]) >= 2
        assert data["trend"][1]["mileage"] == 15.0

    def test_delete_refuel(self, user_token):
        rid = TestRefuelsAndReports.refuel_ids[-1]
        r = requests.delete(f"{API}/refuels/{rid}", headers=_hdr(user_token))
        assert r.status_code == 200
        # verify gone
        r2 = requests.get(f"{API}/refuels", headers=_hdr(user_token),
                          params={"vehicle_id": TestRefuelsAndReports.vid})
        assert not any(x["id"] == rid for x in r2.json())


# ---------- OCR smoke test ----------
class TestOCR:
    def test_ocr_receipt_schema(self, user_token):
        # Build a simple PNG with printed receipt-ish text
        try:
            from PIL import Image, ImageDraw
        except ImportError:
            pytest.skip("PIL not installed")
        img = Image.new("RGB", (400, 300), "white")
        d = ImageDraw.Draw(img)
        d.text((10, 10), "IOCL FUEL STATION", fill="black")
        d.text((10, 50), "AMOUNT Rs 2500", fill="black")
        d.text((10, 90), "RATE Rs 105", fill="black")
        d.text((10, 130), "LITRES 23.8", fill="black")
        d.text((10, 170), "PETROL", fill="black")
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        buf.seek(0)

        files = {"file": ("receipt.png", buf, "image/png")}
        r = requests.post(f"{API}/ocr/receipt", headers=_hdr(user_token), files=files, timeout=60)
        assert r.status_code == 200, f"OCR failed: {r.status_code} {r.text[:500]}"
        data = r.json()
        # schema check
        for k in ["amount", "rate", "litres", "station", "fuel_type", "refuelled_at"]:
            assert k in data


# ---------- Cleanup ----------
@pytest.fixture(scope="session", autouse=True)
def _cleanup(admin_token):
    yield
    for vid in TestVehicles.created_ids:
        try:
            requests.delete(f"{API}/vehicles/{vid}", headers=_hdr(admin_token))
        except Exception:
            pass
