"""Backend regression for FuelTrack multi-tenant SaaS (Phase 0-3).

Covers: auth roles, tenant isolation, public signup, invitations, plans,
entitlements, super-admin console, impersonation, legal editor, export/delete.
"""
import uuid

import pytest
import requests

from conftest import (
    API,
    LEGACY_ADMIN,
    RAKESH,
    SUPER_ADMIN,
    login,
    new_session,
    purge_tenant,
    signup_tenant,
)


# ---------- Auth roles ----------
class TestAuthRoles:
    def test_legacy_admin_login_roles(self):
        b = login(LEGACY_ADMIN)
        u = b["user"]
        assert u["role"] == "account_owner"
        assert u["account_id"] == "default"
        assert u["is_admin"] is True
        assert u["is_super_admin"] is False
        me = new_session(b["token"]).get(f"{API}/auth/me", timeout=60)
        assert me.status_code == 200
        m = me.json()
        assert m["is_admin"] is True and m["is_super_admin"] is False
        assert m["account_id"] == "default"
        assert "password_hash" not in m

    def test_super_admin_login_roles(self):
        b = login(SUPER_ADMIN)
        u = b["user"]
        assert u["role"] == "super_admin"
        assert u.get("account_id") is None
        assert u["is_super_admin"] is True
        me = new_session(b["token"]).get(f"{API}/auth/me", timeout=60).json()
        assert me["is_super_admin"] is True
        assert me.get("account_id") is None

    def test_bad_password_401(self):
        r = requests.post(f"{API}/auth/login", json={"email": LEGACY_ADMIN["email"], "password": "wrong"}, timeout=60)
        assert r.status_code == 401

    def test_non_super_admin_blocked_from_super_routes(self, admin_client):
        for path in ("/super/stats", "/super/accounts", "/super/plans", "/super/audit"):
            r = admin_client.get(f"{API}{path}", timeout=60)
            assert r.status_code == 403, f"{path} returned {r.status_code} for account_owner"

    def test_unauthenticated_blocked(self):
        for path in ("/vehicles", "/super/stats", "/entitlements", "/account/export"):
            r = requests.get(f"{API}{path}", timeout=60)
            assert r.status_code in (401, 403), f"{path} -> {r.status_code}"


# ---------- Tenant isolation ----------
class TestTenantIsolation:
    def test_rakesh_sees_only_own_data(self, rakesh_client, super_client):
        v = rakesh_client.get(f"{API}/vehicles", timeout=60)
        assert v.status_code == 200
        vehicles = v.json()
        assert len(vehicles) >= 1
        aid = rakesh_client.get(f"{API}/auth/me", timeout=60).json()["account_id"]
        assert aid and aid != "default"
        accounts = {a["id"]: a for a in super_client.get(f"{API}/super/accounts", timeout=60).json()}
        # what the tenant sees must equal what the platform records for that tenant
        assert len(vehicles) == accounts[aid]["vehicle_count"], (
            f"tenant sees {len(vehicles)} vehicles, platform records {accounts[aid]['vehicle_count']}"
        )
        assert accounts["default"]["vehicle_count"] > len(vehicles), "not enough legacy data to prove isolation"

        r = rakesh_client.get(f"{API}/refuels", timeout=60)
        assert r.status_code == 200
        assert len(r.json()) == accounts[aid]["refuel_count"]

        s = rakesh_client.get(f"{API}/reports/summary", timeout=60)
        assert s.status_code == 200
        summary = s.json()
        # summary vehicle rows must not exceed rakesh's vehicle count
        rows = summary.get("vehicles") if isinstance(summary, dict) else None
        if isinstance(rows, list):
            assert len(rows) <= len(vehicles)

        d = rakesh_client.get(f"{API}/documents/status", timeout=60)
        assert d.status_code == 200
        docs = d.json()
        rows = docs.get("vehicles") if isinstance(docs, dict) else docs
        if isinstance(rows, list):
            assert len(rows) <= len(vehicles)

    def test_default_account_still_sees_legacy_data(self, admin_client, rakesh_client, super_client):
        a = admin_client.get(f"{API}/vehicles", timeout=60)
        assert a.status_code == 200
        legacy = a.json()
        accounts = {x["id"]: x for x in super_client.get(f"{API}/super/accounts", timeout=60).json()}
        assert len(legacy) == accounts["default"]["vehicle_count"] >= 1
        rakesh_ids = {x["id"] for x in rakesh_client.get(f"{API}/vehicles", timeout=60).json()}
        legacy_ids = {x["id"] for x in legacy}
        assert not (rakesh_ids & legacy_ids), "vehicle leak between tenants"

    # NOTE: cross-tenant write probes live in test_tenant_security.py, which uses
    # throwaway tenants so seeded/legacy data is never mutated.

    def test_cross_tenant_refuel_visibility(self, rakesh_client, admin_client):
        legacy_refuels = admin_client.get(f"{API}/refuels", timeout=60).json()
        rakesh_refuels = rakesh_client.get(f"{API}/refuels", timeout=60).json()
        legacy_ids = {x["id"] for x in legacy_refuels}
        assert not ({x["id"] for x in rakesh_refuels} & legacy_ids)


# ---------- Public signup ----------
class TestSignup:
    created = []

    def test_signup_creates_account_and_owner(self):
        token, user, account, creds = signup_tenant("SIGNUP")
        self.__class__.created.append((token, creds["email"]))
        assert user["role"] == "account_owner"
        assert user["is_admin"] is True and user["is_super_admin"] is False
        assert account and account["id"] == user["account_id"]
        assert account["plan_id"] == "free"
        assert "password_hash" not in user
        # token works and tenant starts empty
        c = new_session(token)
        assert c.get(f"{API}/vehicles", timeout=60).json() == []
        assert c.get(f"{API}/refuels", timeout=60).json() == []

    def test_signup_requires_legal_acceptance(self):
        base = {
            "email": f"noaccept_{uuid.uuid4().hex[:6]}@qamail.co",
            "password": "pass1234",
            "name": "No Accept",
            "account_name": "TEST_NoAccept",
        }
        r1 = requests.post(f"{API}/auth/signup", json={**base, "accept_terms": False, "accept_privacy": True}, timeout=60)
        assert r1.status_code == 400
        r2 = requests.post(f"{API}/auth/signup", json={**base, "accept_terms": True, "accept_privacy": False}, timeout=60)
        assert r2.status_code == 400

    def test_signup_duplicate_email_400(self):
        r = requests.post(f"{API}/auth/signup", json={
            "email": RAKESH["email"], "password": "pass1234", "name": "Dup",
            "account_name": "TEST_Dup", "accept_terms": True, "accept_privacy": True,
        }, timeout=60)
        assert r.status_code == 400

    def test_signup_short_password_400(self):
        r = requests.post(f"{API}/auth/signup", json={
            "email": f"short_{uuid.uuid4().hex[:6]}@qamail.co", "password": "123", "name": "S",
            "account_name": "TEST_Short", "accept_terms": True, "accept_privacy": True,
        }, timeout=60)
        assert r.status_code == 400

    @classmethod
    def teardown_class(cls):
        for token, email in cls.created:
            purge_tenant(token, email)


# ---------- Invitations ----------
class TestInvitations:
    def test_invite_preview_accept_and_isolation(self, rakesh_client):
        email = f"driver_{uuid.uuid4().hex[:8]}@qamail.co"
        r = rakesh_client.post(f"{API}/members/invite", json={"email": email, "name": "QA Driver", "role": "driver"}, timeout=60)
        assert r.status_code == 200, r.text[:300]
        inv = r.json()
        assert inv["role"] == "driver"
        token = inv["token"]
        assert inv["invite_url"].endswith(token)

        # public preview
        p = requests.get(f"{API}/invitations/{token}", timeout=60)
        assert p.status_code == 200
        prev = p.json()
        assert prev["email"] == email and prev["role"] == "driver"
        assert prev["account_name"]

        # accept
        a = requests.post(f"{API}/invitations/accept", json={"token": token, "password": "driverpw123", "name": "QA Driver"}, timeout=60)
        assert a.status_code == 200, a.text[:300]
        ab = a.json()
        assert ab["token"]
        assert ab["user"]["role"] == "driver"
        rakesh_aid = rakesh_client.get(f"{API}/auth/me", timeout=60).json()["account_id"]
        assert ab["user"]["account_id"] == rakesh_aid

        # new member sees only rakesh's vehicles
        dc = new_session(ab["token"])
        driver_vehicles = dc.get(f"{API}/vehicles", timeout=60).json()
        rakesh_vehicles = rakesh_client.get(f"{API}/vehicles", timeout=60).json()
        assert {v["id"] for v in driver_vehicles} == {v["id"] for v in rakesh_vehicles}

        # token reuse rejected
        again = requests.post(f"{API}/invitations/accept", json={"token": token, "password": "driverpw123"}, timeout=60)
        assert again.status_code == 400

        # driver cannot use admin routes
        assert dc.get(f"{API}/members", timeout=60).status_code == 403

        # cleanup member
        members = rakesh_client.get(f"{API}/members", timeout=60).json()
        for m in members:
            if m["email"] == email:
                assert rakesh_client.delete(f"{API}/members/{m['id']}", timeout=60).status_code == 200

    def test_invite_existing_email_rejected(self, rakesh_client):
        r = rakesh_client.post(f"{API}/members/invite", json={"email": LEGACY_ADMIN["email"], "role": "driver"}, timeout=60)
        assert r.status_code == 400

    def test_bad_invite_token_404(self):
        assert requests.get(f"{API}/invitations/nope-{uuid.uuid4().hex}", timeout=60).status_code == 404


# ---------- Plans ----------
class TestPlans:
    def test_public_plans(self):
        r = requests.get(f"{API}/plans", timeout=60)
        assert r.status_code == 200
        plans = {p["id"]: p for p in r.json()}
        for pid in ("free", "pro", "business"):
            assert pid in plans, f"missing plan {pid}"
            assert "_id" not in plans[pid]
        assert plans["free"]["vehicle_limit"] == 1 and plans["free"]["member_limit"] == 5
        assert plans["pro"]["vehicle_limit"] == 5 and plans["pro"]["member_limit"] == 20
        assert plans["business"]["vehicle_limit"] == 50 and plans["business"]["member_limit"] == 20

    def test_super_plan_crud(self, super_client):
        r = super_client.get(f"{API}/super/plans", timeout=60)
        assert r.status_code == 200
        assert len(r.json()) >= 3

        pid = f"test_plan_{uuid.uuid4().hex[:6]}"
        payload = {"id": pid, "name": "TEST_Plan", "price_monthly": 111, "vehicle_limit": 7, "member_limit": 9}
        c = super_client.post(f"{API}/super/plans", json=payload, timeout=60)
        assert c.status_code == 200, c.text[:300]
        created = c.json()
        assert created["vehicle_limit"] == 7 and created["price_monthly"] == 111

        listed = {p["id"]: p for p in super_client.get(f"{API}/super/plans", timeout=60).json()}
        assert listed[pid]["name"] == "TEST_Plan"

        upd = super_client.post(f"{API}/super/plans", json={**payload, "name": "TEST_Plan v2", "vehicle_limit": 8}, timeout=60)
        assert upd.status_code == 200 and upd.json()["vehicle_limit"] == 8

        d = super_client.delete(f"{API}/super/plans/{pid}", timeout=60)
        assert d.status_code == 200
        assert pid not in {p["id"] for p in super_client.get(f"{API}/super/plans", timeout=60).json()}

    def test_free_plan_cannot_be_deleted(self, super_client):
        r = super_client.delete(f"{API}/super/plans/free", timeout=60)
        assert r.status_code == 400
        assert requests.get(f"{API}/plans", timeout=60).status_code == 200
        assert "free" in {p["id"] for p in requests.get(f"{API}/plans", timeout=60).json()}


# ---------- Entitlements ----------
class TestEntitlements:
    created = []

    def test_free_plan_vehicle_limit_402(self):
        token, user, account, creds = signup_tenant("ENTV")
        self.__class__.created.append((token, creds["email"]))
        c = new_session(token)
        ent = c.get(f"{API}/entitlements", timeout=60)
        assert ent.status_code == 200
        e = ent.json()
        assert e["plan"]["id"] == "free"
        assert e["usage"]["vehicles"] == 0

        p1 = f"QA{uuid.uuid4().hex[:6].upper()}"
        v1 = c.post(f"{API}/vehicles", json={"number": p1, "name": "QA Car 1", "fuel_type": "Petrol"}, timeout=60)
        assert v1.status_code == 200, v1.text[:300]

        p2 = f"QA{uuid.uuid4().hex[:6].upper()}"
        v2 = c.post(f"{API}/vehicles", json={"number": p2, "name": "QA Car 2", "fuel_type": "Petrol"}, timeout=60)
        assert v2.status_code == 402, f"expected 402 got {v2.status_code}: {v2.text[:200]}"

        assert c.get(f"{API}/entitlements", timeout=60).json()["usage"]["vehicles"] == 1

    def test_free_plan_member_limit_402(self):
        token, user, account, creds = signup_tenant("ENTM")
        self.__class__.created.append((token, creds["email"]))
        c = new_session(token)
        # free member_limit = 5, account already has the owner -> 4 invites allowed
        for i in range(4):
            r = c.post(f"{API}/members/invite", json={"email": f"m{i}_{uuid.uuid4().hex[:6]}@qamail.co", "role": "driver"}, timeout=60)
            assert r.status_code == 200, f"invite {i} failed: {r.status_code} {r.text[:200]}"
        r5 = c.post(f"{API}/members/invite", json={"email": f"m5_{uuid.uuid4().hex[:6]}@qamail.co", "role": "driver"}, timeout=60)
        assert r5.status_code == 402, f"expected 402 got {r5.status_code}: {r5.text[:200]}"

    def test_duplicate_plate_in_same_tenant_400(self):
        token, user, account, creds = signup_tenant("DUPV")
        self.__class__.created.append((token, creds["email"]))
        c = new_session(token)
        plate = f"QA{uuid.uuid4().hex[:6].upper()}"
        assert c.post(f"{API}/vehicles", json={"number": plate, "name": "A", "fuel_type": "Petrol"}, timeout=60).status_code == 200
        r = c.post(f"{API}/vehicles", json={"number": plate, "name": "B", "fuel_type": "Petrol"}, timeout=60)
        assert r.status_code == 400, f"expected 400 got {r.status_code}"

    def test_same_plate_in_two_tenants(self, admin_client):
        """Two tenants should be able to register the same plate number."""
        legacy = admin_client.get(f"{API}/vehicles", timeout=60).json()
        plate = legacy[0]["number"]
        token, user, account, creds = signup_tenant("PLATE")
        self.__class__.created.append((token, creds["email"]))
        c = new_session(token)
        r = c.post(f"{API}/vehicles", json={"number": plate, "name": "QA Same Plate", "fuel_type": "Petrol"}, timeout=60)
        assert r.status_code == 200, (
            f"tenant could not reuse a plate owned by another tenant: {r.status_code} {r.text[:200]}"
        )

    @classmethod
    def teardown_class(cls):
        for token, email in cls.created:
            purge_tenant(token, email)


# ---------- Super admin console ----------
class TestSuperAdminConsole:
    created = []

    def test_stats(self, super_client):
        r = super_client.get(f"{API}/super/stats", timeout=60)
        assert r.status_code == 200
        s = r.json()
        for k in ("accounts_total", "users_total", "vehicles_total", "refuels_total", "monthly_recurring_revenue"):
            assert k in s, f"missing {k}"
        assert s["accounts_total"] >= 1 and s["users_total"] >= 3
        assert isinstance(s["monthly_recurring_revenue"], (int, float))

    def test_accounts_list_and_detail(self, super_client):
        r = super_client.get(f"{API}/super/accounts", timeout=60)
        assert r.status_code == 200
        accounts = r.json()
        assert accounts and all("_id" not in a for a in accounts)
        d = {a["id"]: a for a in accounts}
        assert "default" in d
        acc = d["default"]
        for k in ("subscription", "user_count", "vehicle_count"):
            assert k in acc
        assert acc["user_count"] >= 1 and acc["vehicle_count"] >= 1

        det = super_client.get(f"{API}/super/accounts/default", timeout=60)
        assert det.status_code == 200
        body = det.json()
        assert body["account"]["id"] == "default"
        assert isinstance(body["users"], list) and isinstance(body["vehicles"], list)
        assert all("password_hash" not in u for u in body["users"])
        assert super_client.get(f"{API}/super/accounts/does-not-exist", timeout=60).status_code == 404

    def test_search_accounts(self, super_client):
        r = super_client.get(f"{API}/super/accounts", params={"q": "Rakesh"}, timeout=60)
        assert r.status_code == 200
        assert any("rakesh" in a["name"].lower() for a in r.json())

    def test_suspend_and_reactivate_account(self, super_client):
        token, user, account, creds = signup_tenant("SUSP")
        self.__class__.created.append((token, creds["email"]))
        aid = account["id"]

        s = super_client.post(f"{API}/super/accounts/{aid}/status", json={"status": "suspended"}, timeout=60)
        assert s.status_code == 200 and s.json()["status"] == "suspended"
        # suspended user cannot log in
        bad = requests.post(f"{API}/auth/login", json=creds, timeout=60)
        assert bad.status_code == 403, f"suspended user login returned {bad.status_code}"
        # existing token must also stop working
        assert new_session(token).get(f"{API}/vehicles", timeout=60).status_code == 403

        a = super_client.post(f"{API}/super/accounts/{aid}/status", json={"status": "active"}, timeout=60)
        assert a.status_code == 200
        ok = requests.post(f"{API}/auth/login", json=creds, timeout=60)
        assert ok.status_code == 200
        self.__class__.created[-1] = (ok.json()["token"], creds["email"])

    def test_default_account_cannot_be_suspended(self, super_client):
        r = super_client.post(f"{API}/super/accounts/default/status", json={"status": "suspended"}, timeout=60)
        assert r.status_code == 400
        assert super_client.get(f"{API}/super/accounts/default", timeout=60).json()["account"]["status"] == "active"

    def test_status_unknown_account_404(self, super_client):
        r = super_client.post(f"{API}/super/accounts/{uuid.uuid4()}/status", json={"status": "suspended"}, timeout=60)
        assert r.status_code == 404

    def test_assign_subscription_changes_entitlements(self, super_client):
        token, user, account, creds = signup_tenant("SUBS")
        self.__class__.created.append((token, creds["email"]))
        aid = account["id"]
        r = super_client.post(f"{API}/super/accounts/{aid}/subscription", json={"plan_id": "pro", "status": "active"}, timeout=60)
        assert r.status_code == 200, r.text[:300]
        sub = r.json()
        assert sub["plan_id"] == "pro" and sub["account_id"] == aid and sub["status"] == "active"

        ent = new_session(token).get(f"{API}/entitlements", timeout=60).json()
        assert ent["plan"]["id"] == "pro", ent["plan"]
        assert ent["subscription"]["plan_id"] == "pro"

        # pro allows 5 vehicles — 2nd vehicle must now succeed
        c = new_session(token)
        for i in range(2):
            v = c.post(f"{API}/vehicles", json={"number": f"QA{uuid.uuid4().hex[:6].upper()}", "name": f"V{i}", "fuel_type": "Petrol"}, timeout=60)
            assert v.status_code == 200, f"pro plan vehicle {i} rejected: {v.status_code} {v.text[:200]}"

        assert super_client.post(f"{API}/super/accounts/{aid}/subscription", json={"plan_id": "nope"}, timeout=60).status_code == 400
        assert super_client.post(f"{API}/super/accounts/{uuid.uuid4()}/subscription", json={"plan_id": "pro"}, timeout=60).status_code == 404

    def test_impersonation_and_audit(self, super_client):
        r = super_client.post(f"{API}/super/impersonate/default", timeout=60)
        assert r.status_code == 200, r.text[:300]
        b = r.json()
        assert b["as_email"] == LEGACY_ADMIN["email"]
        assert b["account_name"]
        imp = new_session(b["token"]).get(f"{API}/auth/me", timeout=60)
        assert imp.status_code == 200
        assert imp.json()["account_id"] == "default"
        assert imp.json()["email"] == LEGACY_ADMIN["email"]

        audit = super_client.get(f"{API}/super/audit", params={"action": "impersonate", "limit": 20}, timeout=60)
        assert audit.status_code == 200
        events = audit.json()
        assert events, "no impersonate audit events"
        assert events[0]["action"] == "impersonate"
        assert events[0]["actor_email"] == SUPER_ADMIN["email"]
        assert events[0]["account_id"] == "default"
        assert all("_id" not in e for e in events)

        assert super_client.post(f"{API}/super/impersonate/{uuid.uuid4()}", timeout=60).status_code == 404

    def test_audit_log_records_admin_actions(self, super_client):
        r = super_client.get(f"{API}/super/audit", params={"limit": 200}, timeout=60)
        assert r.status_code == 200
        actions = {e["action"] for e in r.json()}
        for expected in ("impersonate", "plan_upsert", "assign_plan", "super_view_account"):
            assert expected in actions, f"audit missing action {expected}: {sorted(actions)}"

    @classmethod
    def teardown_class(cls):
        for token, email in cls.created:
            purge_tenant(token, email)


# ---------- Legal editor ----------
class TestLegal:
    SLUGS = ["terms", "privacy", "billing", "refund", "cookies", "data-deletion",
             "ai-disclaimer", "aup", "grievance", "location", "marketing", "invited-member"]

    def test_list_legal_pages_public(self):
        r = requests.get(f"{API}/legal", timeout=60)
        assert r.status_code == 200
        pages = r.json()
        slugs = {p["slug"] for p in pages}
        missing = set(self.SLUGS) - slugs
        assert not missing, f"missing legal pages: {missing}"
        assert len(pages) >= 12
        assert all("_id" not in p for p in pages)

    def test_super_admin_can_edit_legal_page(self, super_client):
        marker = f"QA content {uuid.uuid4().hex[:6]}"
        original = requests.get(f"{API}/legal/cookies", timeout=60).json()
        r = super_client.patch(f"{API}/admin/legal/cookies", json={"title": "TEST Cookie Policy", "content_md": marker}, timeout=60)
        assert r.status_code == 200, r.text[:300]
        pub = requests.get(f"{API}/legal/cookies", timeout=60)
        assert pub.status_code == 200
        body = pub.json()
        assert body["title"] == "TEST Cookie Policy"
        assert body["content_md"] == marker
        # restore
        super_client.patch(f"{API}/admin/legal/cookies", json={
            "title": original.get("title") or "Cookie Policy",
            "content_md": original.get("content_md") or "",
        }, timeout=60)

    def test_non_super_admin_cannot_edit_legal(self, admin_client):
        r = admin_client.patch(f"{API}/admin/legal/terms", json={"content_md": "nope"}, timeout=60)
        assert r.status_code == 403

    def test_unknown_slug_404(self):
        assert requests.get(f"{API}/legal/not-a-real-page", timeout=60).status_code == 404

    def test_operator_config(self, super_client, admin_client):
        r = requests.get(f"{API}/legal/config/operator", timeout=60)
        assert r.status_code == 200
        original = r.json()
        assert isinstance(original, dict)
        upd = {**original, "support_email": "qa-support@qamail.co", "jurisdiction": "India"}
        p = super_client.patch(f"{API}/admin/legal/config/operator", json=upd, timeout=60)
        assert p.status_code == 200, p.text[:300]
        after = requests.get(f"{API}/legal/config/operator", timeout=60).json()
        assert after["support_email"] == "qa-support@qamail.co"
        assert admin_client.patch(f"{API}/admin/legal/config/operator", json=upd, timeout=60).status_code == 403
        super_client.patch(f"{API}/admin/legal/config/operator", json=original, timeout=60)


# ---------- DPDP export / delete ----------
class TestExportAndDelete:
    def test_export_returns_tenant_json_only(self, rakesh_client, admin_client):
        r = rakesh_client.get(f"{API}/account/export", timeout=60)
        assert r.status_code == 200
        e = r.json()
        for k in ("exported_at", "account", "users", "vehicles", "refuels", "service_requests",
                  "service_bills", "service_logs", "vehicle_documents", "notifications"):
            assert k in e, f"export missing {k}"
        aid = e["account"]["id"]
        assert aid != "default"
        assert all(u["account_id"] == aid for u in e["users"])
        assert all(v["account_id"] == aid for v in e["vehicles"])
        assert all("password_hash" not in u for u in e["users"])

    def test_default_account_cannot_self_delete(self, admin_client):
        r = admin_client.post(f"{API}/account/delete", json={"confirm_email": LEGACY_ADMIN["email"]}, timeout=60)
        assert r.status_code == 400
        assert admin_client.get(f"{API}/vehicles", timeout=60).status_code == 200

    def test_delete_requires_matching_email_then_wipes(self, super_client):
        token, user, account, creds = signup_tenant("DEL")
        c = new_session(token)
        aid = account["id"]
        c.post(f"{API}/vehicles", json={"number": f"QA{uuid.uuid4().hex[:6].upper()}", "name": "Doomed", "fuel_type": "Petrol"}, timeout=60)

        bad = c.post(f"{API}/account/delete", json={"confirm_email": "wrong@qamail.co"}, timeout=60)
        assert bad.status_code == 400
        assert c.get(f"{API}/vehicles", timeout=60).status_code == 200

        ok = c.post(f"{API}/account/delete", json={"confirm_email": creds["email"], "reason": "qa"}, timeout=60)
        assert ok.status_code == 200, ok.text[:300]
        # user and data gone
        assert requests.post(f"{API}/auth/login", json=creds, timeout=60).status_code == 401
        assert super_client.get(f"{API}/super/accounts/{aid}", timeout=60).status_code == 404
        events = super_client.get(f"{API}/super/audit", params={"account_id": aid}, timeout=60).json()
        assert any(e["action"] == "account_deleted" for e in events), "no account_deleted audit event"
