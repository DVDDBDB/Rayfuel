"""Iteration 16 verification — TCO date-only parsing, green-km max-min helper,
unified timeline charging totals, and plan-gating + metering of /ai/insights and
/ai/annual-summary."""
import os
import uuid

import pytest
from datetime import datetime, timezone
from dotenv import dotenv_values
from pymongo import MongoClient

from conftest import API, new_session, signup_tenant, purge_tenant, upgrade_to_pro

_env = dotenv_values("/app/backend/.env")
MONGO_URL = os.environ.get("MONGO_URL") or _env.get("MONGO_URL")
DB_NAME = os.environ.get("DB_NAME") or _env.get("DB_NAME")


@pytest.fixture(scope="module")
def mongo():
    if not MONGO_URL or not DB_NAME:
        pytest.skip("MONGO_URL/DB_NAME unavailable")
    cl = MongoClient(MONGO_URL)
    yield cl[DB_NAME]
    cl.close()


def _mk_vehicle(client, **extra):
    payload = {
        "number": f"TEST-16-{uuid.uuid4().hex[:5].upper()}",
        "name": "TEST_Iter16",
        "fuel_type": "Petrol",
        "powertrain": "Petrol",
        "initial_odometer": 1000,
    }
    payload.update(extra)
    r = client.post(f"{API}/vehicles", json=payload, timeout=60)
    assert r.status_code == 200, f"vehicle create failed: {r.status_code} {r.text[:300]}"
    return r.json()


# ---------- TCO: date-only purchase_date parsing ----------
class TestOwnershipCostsDateParsing:
    def test_date_only_and_iso_equivalence(self):
        tok, _, _, creds = signup_tenant("TCO16")
        try:
            c = new_session(tok)
            v = _mk_vehicle(
                c,
                purchase_date="2024-01-01",
                purchase_price=1000000,
                insurance_annual=24000,
                depreciation_pct_annual=15.0,
            )
            r = c.get(f"{API}/reports/ownership-costs/{v['id']}", timeout=60)
            assert r.status_code == 200, r.text[:300]
            d = r.json()
            assert d["months_owned"] > 12, f"months_owned={d['months_owned']} for 2024-01-01"
            assert d["tco"]["insurance_amortised"] > 0, d["tco"]
            assert d["tco"]["depreciation"] > 0, d["tco"]
            assert d["inputs"]["purchase_date"] == "2024-01-01"
            date_only = d

            # switch to full ISO Z form; math must match
            u = c.put(
                f"{API}/vehicles/{v['id']}",
                json={
                    "number": v["number"], "name": v["name"], "fuel_type": "Petrol",
                    "powertrain": "Petrol", "initial_odometer": v.get("initial_odometer", 1000),
                    "purchase_date": "2024-01-01T00:00:00Z", "purchase_price": 1000000,
                    "insurance_annual": 24000, "depreciation_pct_annual": 15.0,
                },
                timeout=60,
            )
            assert u.status_code == 200, u.text[:300]
            iso_d = c.get(f"{API}/reports/ownership-costs/{v['id']}", timeout=60).json()
            assert iso_d["months_owned"] == date_only["months_owned"], (iso_d["months_owned"], date_only["months_owned"])
            assert iso_d["tco"]["total"] == date_only["tco"]["total"]
        finally:
            purge_tenant(tok, creds["email"])

    def test_missing_purchase_date_falls_back_to_created_at(self):
        tok, _, _, creds = signup_tenant("TCO16B")
        try:
            c = new_session(tok)
            v = _mk_vehicle(c)
            d = c.get(f"{API}/reports/ownership-costs/{v['id']}", timeout=60).json()
            assert d["months_owned"] >= 0
            assert d["tco"]["depreciation"] == 0.0  # no purchase price
            assert d["operating"]["total"] == 0
        finally:
            purge_tenant(tok, creds["email"])


# ---------- Green km saved: out-of-order odometers ----------
class TestGreenKmSaved:
    def test_out_of_order_odometers_use_max_minus_min(self):
        tok, _, _, creds = signup_tenant("GREEN16")
        try:
            c = new_session(tok)
            v = _mk_vehicle(c, fuel_type="EV", powertrain="Electric", initial_odometer=100,
                            battery_capacity_kwh=40)
            for odo, kwh, cost, day in ((500, 20, 300, "05"), (900, 25, 400, "10"), (100, 5, 60, "15")):
                r = c.post(f"{API}/charging", json={
                    "vehicle_id": v["id"], "odometer": odo, "kwh": kwh, "cost": cost,
                    "location_type": "home", "session_at": f"2026-01-{day}T10:00:00Z",
                }, timeout=60)
                assert r.status_code == 200, r.text[:300]
            r = c.get(f"{API}/reports/green-km-saved", timeout=60)
            assert r.status_code == 200, r.text[:300]
            d = r.json()
            assert len(d["vehicles"]) == 1, d
            row = d["vehicles"][0]
            assert row["km"] == 800, f"expected max-min=800 got {row['km']}"
            assert row["kwh"] == 50
            assert row["money_saved"] >= 0
            assert d["totals"]["money_saved"] >= 0
            assert d["totals"]["km"] == 800
        finally:
            purge_tenant(tok, creds["email"])


# ---------- Unified timeline totals ----------
class TestVehicleTimelineTotals:
    def test_totals_include_charging(self):
        tok, _, _, creds = signup_tenant("TL16")
        try:
            c = new_session(tok)
            v = _mk_vehicle(c, fuel_type="EV", powertrain="PHEV", initial_odometer=1000)
            assert c.post(f"{API}/charging", json={
                "vehicle_id": v["id"], "odometer": 1200, "kwh": 10, "cost": 150,
                "session_at": "2026-02-01T09:00:00Z",
            }, timeout=60).status_code == 200
            assert c.post(f"{API}/charging", json={
                "vehicle_id": v["id"], "odometer": 1500, "kwh": 12, "cost": 200,
                "session_at": "2026-02-05T09:00:00Z",
            }, timeout=60).status_code == 200
            r = c.get(f"{API}/reports/vehicle-timeline/{v['id']}", timeout=60)
            assert r.status_code == 200, r.text[:300]
            t = r.json()["totals"]
            assert "charging" in t and "charging_count" in t, t
            assert t["charging"] == 350, t
            assert t["charging_count"] == 2, t
            assert t["total"] == 350, t
            assert t["km"] == 300, t
            kinds = {e["kind"] for e in r.json()["events"]}
            assert "charging" in kinds, kinds
        finally:
            purge_tenant(tok, creds["email"])


# ---------- AI feature gating + shared metering ----------
class TestAiGating:
    def test_free_plan_insights_and_annual_402(self):
        tok, _, _, creds = signup_tenant("AIG16")
        try:
            c = new_session(tok)
            v = _mk_vehicle(c)
            ins = c.get(f"{API}/ai/insights/{v['id']}", timeout=120)
            assert ins.status_code == 402, f"{ins.status_code} {ins.text[:300]}"
            assert "upgrade" in ins.text.lower(), ins.text[:300]
            ann = c.get(f"{API}/ai/annual-summary/{v['id']}?year=2025", timeout=120)
            assert ann.status_code == 402, f"{ann.status_code} {ann.text[:300]}"
            assert "upgrade" in ann.text.lower(), ann.text[:300]
        finally:
            purge_tenant(tok, creds["email"])

    def test_pro_plan_insights_metered_by_shared_cap(self, mongo):
        tok, user, _, creds = signup_tenant("AIM16")
        aid = user["account_id"]
        try:
            c = new_session(tok)
            v = _mk_vehicle(c)
            upgrade_to_pro(aid)
            plan = mongo.plans.find_one({"id": "pro"}, {"_id": 0})
            assert (plan.get("feature_flags") or {}).get("ai_insights") is True, plan.get("feature_flags")
            limit = int(plan.get("ai_ask_limit") or 0)
            assert limit > 0, plan
            now = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
            mongo.ai_usage.insert_many([{
                "id": str(uuid.uuid4()), "account_id": aid, "user_id": user["id"],
                "kind": "ask", "created_at": now,
            } for _ in range(limit)])
            ins = c.get(f"{API}/ai/insights/{v['id']}", timeout=120)
            assert ins.status_code == 402, f"insights not metered: {ins.status_code} {ins.text[:300]}"
            assert "ai usage limit" in ins.text.lower(), ins.text[:300]
            ann = c.get(f"{API}/ai/annual-summary/{v['id']}?year=2025", timeout=120)
            assert ann.status_code == 402, f"annual not metered: {ann.status_code} {ann.text[:300]}"
            ask = c.post(f"{API}/ai/ask", json={"question": "blocked?"}, timeout=120)
            assert ask.status_code == 402, ask.text[:300]
        finally:
            mongo.ai_usage.delete_many({"account_id": aid})
            purge_tenant(tok, creds["email"])

    def test_pro_plan_insights_success_shape(self, mongo):
        tok, user, _, creds = signup_tenant("AIS16")
        aid = user["account_id"]
        try:
            c = new_session(tok)
            v = _mk_vehicle(c)
            upgrade_to_pro(aid)
            mongo.ai_usage.delete_many({"account_id": aid})
            r = c.get(f"{API}/ai/insights/{v['id']}", timeout=300)
            assert r.status_code == 200, f"{r.status_code} {r.text[:400]}"
            d = r.json()
            assert isinstance(d, dict) and d, d
            for k in ("health_score", "health_explanation", "mileage_anomalies", "duplicate_refuels"):
                assert k in d, list(d.keys())
            assert isinstance(d["health_score"], (int, float))
            # usage was metered for this successful call
            assert mongo.ai_usage.count_documents({"account_id": aid}) >= 1
        finally:
            mongo.ai_usage.delete_many({"account_id": aid})
            purge_tenant(tok, creds["email"])
