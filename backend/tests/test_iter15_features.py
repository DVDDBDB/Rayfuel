"""Iteration 15 — EV charging, timeline/ownership/green reports, AI endpoints, entitlements."""
import uuid

import pytest
import requests

from conftest import API, new_session, signup_tenant, purge_tenant, upgrade_to_pro

HDR = lambda t: {"Authorization": f"Bearer {t}"}


# ---------- Two throwaway tenants (free plan: 1 vehicle each) ----------
@pytest.fixture(scope="module")
def tenants():
    tok_a, _, acct_a, creds_a = signup_tenant("EVA")
    tok_b, _, acct_b, creds_b = signup_tenant("EVB")
    # Upgrade tenant A to Pro so gated AI features (insights, annual) are unlocked.
    upgrade_to_pro(acct_a["id"], "pro")
    data = {"a": {"token": tok_a, "creds": creds_a, "account": acct_a},
            "b": {"token": tok_b, "creds": creds_b, "account": acct_b}}
    yield data
    purge_tenant(tok_a, creds_a["email"])
    purge_tenant(tok_b, creds_b["email"])


@pytest.fixture(scope="module")
def ev_vehicle(tenants):
    c = new_session(tenants["a"]["token"])
    payload = {
        "number": f"TEST-EV-{uuid.uuid4().hex[:5].upper()}",
        "name": "TEST_EV Car",
        "fuel_type": "Petrol",
        "powertrain": "Electric",
        "initial_odometer": 1000,
        "purchase_price": 1200000,
        "purchase_date": "2024-07-01",
        "insurance_annual": 24000,
        "depreciation_pct_annual": 10.0,
        "battery_capacity_kwh": 40.0,
    }
    r = c.post(f"{API}/vehicles", json=payload, timeout=60)
    assert r.status_code == 200, f"{r.status_code} {r.text[:300]}"
    v = r.json()
    assert v["powertrain"] == "Electric"
    assert v["purchase_price"] == 1200000
    assert v["insurance_annual"] == 24000
    assert v["depreciation_pct_annual"] == 10.0
    assert v["battery_capacity_kwh"] == 40.0
    # Seed two charging sessions here so every xdist worker's copy of this
    # module-scoped fixture has identical data (loadscope splits classes across workers).
    s1 = c.post(f"{API}/charging", json={
        "vehicle_id": v["id"], "session_at": "2025-01-05T10:00:00Z",
        "odometer": 1200, "kwh": 20, "cost": 200, "location_type": "home",
    }, timeout=60)
    assert s1.status_code == 200, s1.text[:300]
    s2 = c.post(f"{API}/charging", json={
        "vehicle_id": v["id"], "session_at": "2025-02-05T10:00:00Z",
        "odometer": 1500, "kwh": 30, "cost": 450, "location_type": "public",
        "provider": "TEST_Tata Power",
    }, timeout=60)
    assert s2.status_code == 200, s2.text[:300]
    v["_sessions"] = [s1.json(), s2.json()]
    return v


@pytest.fixture(scope="module")
def petrol_vehicle(tenants):
    c = new_session(tenants["b"]["token"])
    r = c.post(f"{API}/vehicles", json={
        "number": f"TEST-PT-{uuid.uuid4().hex[:5].upper()}",
        "name": "TEST_Petrol Car",
        "fuel_type": "Petrol",
        "initial_odometer": 500,
    }, timeout=60)
    assert r.status_code == 200, f"{r.status_code} {r.text[:300]}"
    v = r.json()
    # back-compat defaults
    assert v.get("powertrain") == "Petrol"
    assert v.get("depreciation_pct_annual") == 15.0
    return v


# ---------- Charging CRUD ----------
class TestCharging:
    def test_create_and_enrichment(self, tenants, ev_vehicle):
        c = new_session(tenants["a"]["token"])
        s1, s2 = ev_vehicle["_sessions"]
        assert s1["km_since_last"] == 200  # 1200 - initial 1000
        assert s1["cost_per_kwh"] == 10.0
        assert s1["cost_per_km"] == 1.0
        assert s1["kwh_per_100km"] == 10.0

        assert s2["km_since_last"] == 300
        assert s2["cost_per_kwh"] == 15.0
        assert s2["cost_per_km"] == 1.5
        assert s2["provider"] == "TEST_Tata Power"
        # persistence check
        g = c.get(f"{API}/charging?vehicle_id={ev_vehicle['id']}", timeout=60)
        assert g.status_code == 200
        ids = [x["id"] for x in g.json()]
        assert s1["id"] in ids and s2["id"] in ids
        assert all("_id" not in x for x in g.json())

    def test_foreign_vehicle_rejected(self, tenants, petrol_vehicle):
        c = new_session(tenants["a"]["token"])
        r = c.post(f"{API}/charging", json={
            "vehicle_id": petrol_vehicle["id"], "odometer": 10, "kwh": 5, "cost": 50,
        }, timeout=60)
        assert r.status_code == 400, f"expected 400 got {r.status_code} {r.text[:200]}"

    def test_list_is_tenant_scoped(self, tenants, ev_vehicle):
        cb = new_session(tenants["b"]["token"])
        r = cb.get(f"{API}/charging", timeout=60)
        assert r.status_code == 200
        assert all(x["vehicle_id"] != ev_vehicle["id"] for x in r.json())

    def test_date_range_filter(self, tenants, ev_vehicle):
        c = new_session(tenants["a"]["token"])
        r = c.get(f"{API}/charging?date_from=2025-02-01&date_to=2025-02-28", timeout=60)
        assert r.status_code == 200
        rows = r.json()
        assert len(rows) == 1 and rows[0]["session_at"].startswith("2025-02")

    def test_update_delete_same_and_cross_tenant(self, tenants, ev_vehicle):
        ca = new_session(tenants["a"]["token"])
        cb = new_session(tenants["b"]["token"])
        made = ca.post(f"{API}/charging", json={
            "vehicle_id": ev_vehicle["id"], "session_at": "2025-03-05T10:00:00Z",
            "odometer": 1700, "kwh": 20, "cost": 300,
        }, timeout=60).json()
        cid = made["id"]
        # cross-tenant
        assert cb.put(f"{API}/charging/{cid}", json={"cost": 1}, timeout=60).status_code == 404
        assert cb.delete(f"{API}/charging/{cid}", timeout=60).status_code == 404
        # same-tenant update
        up = ca.put(f"{API}/charging/{cid}", json={"cost": 400, "provider": "TEST_Ather"}, timeout=60)
        assert up.status_code == 200
        assert up.json()["cost"] == 400 and up.json()["provider"] == "TEST_Ather"
        got = [x for x in ca.get(f"{API}/charging", timeout=60).json() if x["id"] == cid][0]
        assert got["cost"] == 400
        # same-tenant delete
        assert ca.delete(f"{API}/charging/{cid}", timeout=60).status_code == 200
        assert cid not in [x["id"] for x in ca.get(f"{API}/charging", timeout=60).json()]


# ---------- Timeline ----------
class TestTimeline:
    def test_timeline_includes_charging(self, tenants, ev_vehicle):
        c = new_session(tenants["a"]["token"])
        r = c.get(f"{API}/reports/vehicle-timeline/{ev_vehicle['id']}", timeout=60)
        assert r.status_code == 200, r.text[:300]
        body = r.json()
        kinds = {e.get("kind") or e.get("type") for e in body.get("events", [])}
        assert "charging" in kinds, f"kinds={kinds}"
        totals = body.get("totals", {})
        assert "charging" in totals, totals
        assert totals["charging"] == 650  # 200 + 450
        assert totals.get("charging_count") == 2
        assert totals.get("km", 0) >= 300
        assert totals["total"] == 650 + totals["service"]

    def test_timeline_cross_tenant_404(self, tenants, ev_vehicle):
        cb = new_session(tenants["b"]["token"])
        r = cb.get(f"{API}/reports/vehicle-timeline/{ev_vehicle['id']}", timeout=60)
        assert r.status_code == 404


# ---------- Ownership costs / TCO ----------
class TestOwnershipCosts:
    def test_math_and_shape(self, tenants, ev_vehicle):
        c = new_session(tenants["a"]["token"])
        r = c.get(f"{API}/reports/ownership-costs/{ev_vehicle['id']}", timeout=60)
        assert r.status_code == 200, r.text[:300]
        b = r.json()
        assert b["operating"]["charging"] == 650
        assert b["operating"]["fuel"] == 0
        assert b["operating"]["total"] == round(650 + b["operating"]["service"], 2)
        assert b["km"] == 300  # 1500 - 1200
        assert b["tco"]["total"] == round(
            b["tco"]["operating"] + b["tco"]["insurance_amortised"] + b["tco"]["depreciation"], 2)
        yrs = b["months_owned"] / 12.0
        assert abs(b["tco"]["insurance_amortised"] - round(24000 * yrs, 2)) <= 1
        assert abs(b["tco"]["depreciation"] - round(1200000 * 0.10 * yrs, 2)) <= 5
        assert b["inputs"]["purchase_price"] == 1200000
        assert b["inputs"]["depreciation_pct_annual"] == 10.0
        assert b["operating"]["cost_per_km"] == round(b["operating"]["total"] / b["km"], 2)

    def test_cross_tenant_404(self, tenants, ev_vehicle):
        cb = new_session(tenants["b"]["token"])
        assert cb.get(f"{API}/reports/ownership-costs/{ev_vehicle['id']}", timeout=60).status_code == 404


# ---------- Green km saved ----------
class TestGreenKm:
    def test_ev_tenant(self, tenants, ev_vehicle):
        c = new_session(tenants["a"]["token"])
        r = c.get(f"{API}/reports/green-km-saved", timeout=60)
        assert r.status_code == 200, r.text[:300]
        b = r.json()
        rows = [v for v in b["vehicles"] if v["vehicle_id"] == ev_vehicle["id"]]
        assert rows, b
        row = rows[0]
        assert row["kwh"] == 50
        assert row["km"] == 300
        assert row["litres_saved"] == round(300 / 18.0, 2)
        # NOTE: co2 saved can floor at 0 because grid factor 0.82 kg/kWh is very pessimistic
        assert row["co2_kg_saved"] >= 0
        assert row["money_saved"] > 0
        assert b["totals"]["kwh"] == 50
        assert b["baseline_kmpl"] == 18.0

    def test_non_ev_tenant_empty(self, tenants, petrol_vehicle):
        cb = new_session(tenants["b"]["token"])
        r = cb.get(f"{API}/reports/green-km-saved", timeout=60)
        assert r.status_code == 200
        assert r.json()["vehicles"] == []


# ---------- Entitlements ----------
class TestEntitlements:
    def test_feature_flags_extended(self, tenants):
        # Tenant B stays on the Free plan so we can assert free-plan defaults.
        c = new_session(tenants["b"]["token"])
        r = c.get(f"{API}/entitlements", timeout=60)
        assert r.status_code == 200, r.text[:300]
        body = r.json()
        ff = ((body.get("plan") or {}).get("feature_flags")) or {}
        for k in ["ai_ask", "ai_insights", "ai_annual_summary", "ev_charging", "component_tracking",
                  "vehicle_health", "tco_analytics", "timeline_view", "green_km_saved", "themes",
                  "advanced_dashboard"]:
            assert k in ff, f"missing flag {k}: {ff}"
        # free plan defaults
        assert ff["ai_ask"] is True
        assert ff["ai_insights"] is False
        assert ff["ai_annual_summary"] is False


# ---------- AI endpoints (Claude Sonnet 5) ----------
class TestAI:
    def test_ask_validation_and_happy_path(self, tenants, ev_vehicle):
        c = new_session(tenants["a"]["token"])
        assert c.post(f"{API}/ai/ask", json={"question": "  "}, timeout=120).status_code == 400
        r = c.post(f"{API}/ai/ask", json={"question": "How much have I spent on charging?"}, timeout=180)
        if r.status_code in (502, 503):
            r = c.post(f"{API}/ai/ask", json={"question": "How much have I spent on charging?"}, timeout=180)
        assert r.status_code == 200, f"{r.status_code} {r.text[:400]}"
        b = r.json()
        for k in ["id", "question", "answer", "records_used", "created_at", "vehicle_id"]:
            assert k in b, b.keys()
        assert isinstance(b["answer"], str) and len(b["answer"]) > 10
        assert isinstance(b["records_used"], list) and len(b["records_used"]) > 0

    def test_ask_no_vehicles_404(self):
        tok, _, _, creds = signup_tenant("NOVEH")
        try:
            c = new_session(tok)
            r = c.post(f"{API}/ai/ask", json={"question": "anything?"}, timeout=120)
            assert r.status_code == 404, f"{r.status_code} {r.text[:200]}"
        finally:
            purge_tenant(tok, creds["email"])

    def test_history_scoped(self, tenants, ev_vehicle):
        ca = new_session(tenants["a"]["token"])
        cb = new_session(tenants["b"]["token"])
        ra = ca.get(f"{API}/ai/history", timeout=60)
        assert ra.status_code == 200
        assert len(ra.json()) >= 1
        rb = cb.get(f"{API}/ai/history", timeout=60)
        assert rb.status_code == 200
        assert rb.json() == []
        rv = ca.get(f"{API}/ai/history?vehicle_id={ev_vehicle['id']}", timeout=60)
        assert rv.status_code == 200
        assert all(t.get("vehicle_id") == ev_vehicle["id"] for t in rv.json())

    def test_insights_cross_tenant_404(self, tenants, ev_vehicle):
        cb = new_session(tenants["b"]["token"])
        assert cb.get(f"{API}/ai/insights/{ev_vehicle['id']}", timeout=180).status_code == 404

    def test_insights_shape(self, tenants, ev_vehicle):
        c = new_session(tenants["a"]["token"])
        r = c.get(f"{API}/ai/insights/{ev_vehicle['id']}", timeout=240)
        if r.status_code in (502, 503):
            r = c.get(f"{API}/ai/insights/{ev_vehicle['id']}", timeout=240)
        assert r.status_code == 200, f"{r.status_code} {r.text[:400]}"
        b = r.json()
        for k in ["health_score", "health_explanation", "mileage_anomalies", "duplicate_refuels",
                  "repeated_repairs", "premature_wear", "cost_trend", "cost_trend_note",
                  "service_interval_suggestion", "records_used", "vehicle_id"]:
            assert k in b, f"missing {k}: {list(b.keys())}"
        assert isinstance(b["health_score"], int) and 0 <= b["health_score"] <= 100
        assert isinstance(b["mileage_anomalies"], list)

    def test_annual_summary(self, tenants, ev_vehicle):
        c = new_session(tenants["a"]["token"])
        r = c.get(f"{API}/ai/annual-summary/{ev_vehicle['id']}?year=2025", timeout=240)
        if r.status_code in (502, 503):
            r = c.get(f"{API}/ai/annual-summary/{ev_vehicle['id']}?year=2025", timeout=240)
        assert r.status_code == 200, f"{r.status_code} {r.text[:400]}"
        b = r.json()
        assert b["year"] == 2025 and b["vehicle_id"] == ev_vehicle["id"]
        assert isinstance(b["markdown"], str) and len(b["markdown"]) > 20
        assert isinstance(b["records_used"], int) and b["records_used"] >= 2

    def test_annual_summary_cross_tenant_404(self, tenants, ev_vehicle):
        cb = new_session(tenants["b"]["token"])
        assert cb.get(f"{API}/ai/annual-summary/{ev_vehicle['id']}?year=2025", timeout=120).status_code == 404


# ---------- Cascade delete ----------
class TestCascade:
    def test_vehicle_delete_removes_charging(self):
        tok, _, _, creds = signup_tenant("CASC")
        try:
            c = new_session(tok)
            v = c.post(f"{API}/vehicles", json={
                "number": f"TEST-CS-{uuid.uuid4().hex[:5].upper()}", "name": "TEST_Casc",
                "fuel_type": "Petrol", "powertrain": "Electric", "initial_odometer": 100,
            }, timeout=60).json()
            cs = c.post(f"{API}/charging", json={
                "vehicle_id": v["id"], "odometer": 200, "kwh": 10, "cost": 100,
            }, timeout=60)
            assert cs.status_code == 200, cs.text[:200]
            assert c.delete(f"{API}/vehicles/{v['id']}", timeout=60).status_code == 200
            left = c.get(f"{API}/charging", timeout=60).json()
            assert [x for x in left if x["vehicle_id"] == v["id"]] == []
        finally:
            purge_tenant(tok, creds["email"])


# ---------- Regression tests for iteration-15 fixes ----------
class TestFixedBugs:
    def test_tco_with_date_only_purchase_date(self):
        """Regression: _months_since() now treats date-only purchase_date as
        UTC midnight so TCO insurance + depreciation are non-zero for the UI
        path (<input type=date> sends YYYY-MM-DD)."""
        tok, _, _, creds = signup_tenant("TCO")
        try:
            c = new_session(tok)
            v = c.post(f"{API}/vehicles", json={
                "number": f"TEST-TC-{uuid.uuid4().hex[:5].upper()}", "name": "TEST_Tco",
                "fuel_type": "Petrol", "initial_odometer": 0,
                "purchase_price": 900000, "purchase_date": "2024-01-01",
                "insurance_annual": 18000, "depreciation_pct_annual": 12,
            }, timeout=60).json()
            b = c.get(f"{API}/reports/ownership-costs/{v['id']}", timeout=60).json()
            assert b["months_owned"] > 12, b
            assert b["tco"]["depreciation"] > 0, b["tco"]
            assert b["tco"]["insurance_amortised"] > 0, b["tco"]
        finally:
            purge_tenant(tok, creds["email"])

    def test_km_and_money_saved_with_out_of_order_odometer(self):
        """Regression: _km_from_odometers uses max-min so mis-typed readings
        don't collapse km to 0, and money_saved is floored at 0."""
        tok, _, _, creds = signup_tenant("ODO")
        try:
            c = new_session(tok)
            v = c.post(f"{API}/vehicles", json={
                "number": f"TEST-OD-{uuid.uuid4().hex[:5].upper()}", "name": "TEST_Odo",
                "fuel_type": "Petrol", "powertrain": "Electric", "initial_odometer": 0,
            }, timeout=60).json()
            for at, odo in [("2025-01-01T10:00:00Z", 500), ("2025-02-01T10:00:00Z", 900),
                            ("2025-03-01T10:00:00Z", 100)]:  # last reading mis-entered
                c.post(f"{API}/charging", json={
                    "vehicle_id": v["id"], "session_at": at, "odometer": odo, "kwh": 10, "cost": 150,
                }, timeout=60)
            own = c.get(f"{API}/reports/ownership-costs/{v['id']}", timeout=60).json()
            green = c.get(f"{API}/reports/green-km-saved", timeout=60).json()
            assert own["km"] > 0, own
            assert green["totals"]["money_saved"] >= 0, green["totals"]
        finally:
            purge_tenant(tok, creds["email"])
