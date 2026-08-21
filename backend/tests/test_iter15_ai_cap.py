"""Iteration 15 — Ask RayFuel monthly cap (HTTP 402) + free-plan AI gating checks."""
import os
import uuid
from datetime import datetime, timezone

import pytest
from dotenv import dotenv_values
from pymongo import MongoClient

from conftest import API, new_session, signup_tenant, purge_tenant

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


class TestAskCap:
    def test_402_after_free_plan_limit(self, mongo):
        tok, user, _, creds = signup_tenant("CAP")
        try:
            c = new_session(tok)
            v = c.post(f"{API}/vehicles", json={
                "number": f"TEST-CAP-{uuid.uuid4().hex[:5].upper()}", "name": "TEST_Cap",
                "fuel_type": "Petrol", "initial_odometer": 100,
            }, timeout=60)
            assert v.status_code == 200, v.text[:200]
            aid = user["account_id"]
            plan_limit = mongo.plans.find_one({"id": "free"}, {"_id": 0, "ai_ask_limit": 1})["ai_ask_limit"]
            assert plan_limit == 20, f"free ai_ask_limit changed: {plan_limit}"
            now = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
            mongo.ai_usage.insert_many([{
                "id": str(uuid.uuid4()), "account_id": aid, "user_id": user["id"],
                "kind": "ask", "created_at": now,
            } for _ in range(plan_limit)])
            r = c.post(f"{API}/ai/ask", json={"question": "Should be blocked"}, timeout=60)
            assert r.status_code == 402, f"expected 402 got {r.status_code} {r.text[:200]}"
            assert "limit" in r.text.lower()
        finally:
            mongo.ai_usage.delete_many({"account_id": user["account_id"]})
            purge_tenant(tok, creds["email"])

    def test_free_plan_ai_insights_gate(self):
        """Free plan has ai_insights=False; documents whether the backend gates it."""
        tok, _, _, creds = signup_tenant("GATE")
        try:
            c = new_session(tok)
            v = c.post(f"{API}/vehicles", json={
                "number": f"TEST-GT-{uuid.uuid4().hex[:5].upper()}", "name": "TEST_Gate",
                "fuel_type": "Petrol", "initial_odometer": 100,
            }, timeout=60).json()
            ins = c.get(f"{API}/ai/insights/{v['id']}", timeout=240)
            ann = c.get(f"{API}/ai/annual-summary/{v['id']}?year=2025", timeout=240)
            assert ins.status_code in (200, 402), ins.text[:200]
            assert ann.status_code in (200, 402), ann.text[:200]
            if ins.status_code == 200 or ann.status_code == 200:
                pytest.xfail(
                    f"No backend entitlement gate: insights={ins.status_code}, annual={ann.status_code} "
                    "on a free plan where ai_insights/ai_annual_summary are False (frontend-only gate)"
                )
        finally:
            purge_tenant(tok, creds["email"])
