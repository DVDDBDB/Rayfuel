"""Iteration 14 probes for the newly tenant-scoped legacy /api/admin/* block.

Covers (per review request):
- GET /api/admin/users tenant-scoped; super admin global.
- POST /api/admin/users stamps account_id + normalises legacy roles.
- approve/suspend/activate/DELETE/password: 404 cross-tenant, 200 same-tenant.
- GET /api/admin/password-resets scoped; forgot-password stamps account_id.
- fulfill/dismiss: 404 cross-tenant, 200 same-tenant.
- POST /api/auth/register stamps account_id='default'.
"""
import os
import uuid

import pytest
import requests
from dotenv import dotenv_values

from conftest import API, SUPER_ADMIN, login, new_session, purge_tenant, signup_tenant

backend_env = dotenv_values("/app/backend/.env")
MONGO_URL = os.environ.get("MONGO_URL") or backend_env.get("MONGO_URL")
DB_NAME = os.environ.get("DB_NAME") or backend_env.get("DB_NAME")


def mongo():
    from pymongo import MongoClient

    return MongoClient(MONGO_URL)[DB_NAME]


def qa_email(prefix):
    return f"{prefix}_{uuid.uuid4().hex[:8]}@qamail.co"


class TestAdminUsersScoping:
    state = {}

    @classmethod
    def setup_class(cls):
        atk_tok, atk_user, _a, atk_creds = signup_tenant("I14ATK")
        vic_tok, vic_user, _b, vic_creds = signup_tenant("I14VIC")
        cls.state["atk"] = {"token": atk_tok, "user": atk_user, **atk_creds}
        cls.state["vic"] = {"token": vic_tok, "user": vic_user, **vic_creds}
        cls.state["extra_emails"] = []

    @classmethod
    def teardown_class(cls):
        cl = mongo()
        for key in ("atk", "vic"):
            d = cls.state.get(key)
            if not d:
                continue
            purge_tenant(d["token"], d["email"])
            aid = d["user"].get("account_id")
            cl.users.delete_many({"email": d["email"]})
            cl.password_resets.delete_many({"email": d["email"]})
            if aid:
                for coll in ("vehicles", "refuels", "users", "invitations", "subscriptions", "password_resets"):
                    cl[coll].delete_many({"account_id": aid})
                cl.accounts.delete_many({"id": aid})
        for em in cls.state.get("extra_emails", []):
            cl.users.delete_many({"email": em})
            cl.password_resets.delete_many({"email": em})

    # --- GET /admin/users ---
    def test_list_users_only_same_tenant(self):
        atk = self.state["atk"]
        s = new_session(atk["token"])
        r = s.get(f"{API}/admin/users", timeout=60)
        assert r.status_code == 200, r.text[:200]
        docs = r.json()
        assert docs, "own tenant user missing from /admin/users"
        aid = atk["user"]["account_id"]
        assert all(u.get("account_id") == aid for u in docs), \
            f"cross-tenant leak: {[u.get('email') for u in docs if u.get('account_id') != aid][:5]}"
        assert atk["email"] in [u["email"] for u in docs]
        assert all("password_hash" not in u and "mfa_totp_secret" not in u and "_id" not in u for u in docs)

    def test_super_admin_sees_all_tenants(self):
        s = new_session(login(SUPER_ADMIN)["token"])
        r = s.get(f"{API}/admin/users", timeout=60)
        assert r.status_code == 200
        emails = [u["email"] for u in r.json()]
        assert self.state["atk"]["email"] in emails
        assert self.state["vic"]["email"] in emails
        assert "admin@fueltrack.app" in emails

    # --- POST /admin/users ---
    def test_create_user_stamps_account_id_and_normalises_roles(self):
        atk = self.state["atk"]
        s = new_session(atk["token"])
        aid = atk["user"]["account_id"]
        for role_in, role_out in (("user", "driver"), ("admin", "account_admin"), ("viewer", "viewer")):
            email = qa_email("i14new")
            r = s.post(f"{API}/admin/users", json={
                "name": "New U", "email": email, "password": "pass1234", "role": role_in,
            }, timeout=60)
            assert r.status_code == 200, r.text[:300]
            body = r.json()
            self.state["extra_emails"].append(email)
            assert body.get("account_id") == aid, f"account_id not stamped: {body}"
            assert body.get("role") == role_out, f"role {role_in} -> {body.get('role')}, expected {role_out}"
            assert "password_hash" not in body and "_id" not in body
            # persisted: appears in the tenant's own list
            lst = s.get(f"{API}/admin/users", timeout=60).json()
            match = [u for u in lst if u["email"] == email]
            assert match and match[0]["role"] == role_out and match[0]["account_id"] == aid
            # and can log in
            lr = requests.post(f"{API}/auth/login", json={"email": email, "password": "pass1234"}, timeout=60)
            assert lr.status_code == 200 and lr.json().get("token"), lr.text[:200]

    def test_create_user_duplicate_email_rejected(self):
        s = new_session(self.state["atk"]["token"])
        r = s.post(f"{API}/admin/users", json={
            "name": "Dup", "email": self.state["vic"]["email"], "password": "pass1234", "role": "driver",
        }, timeout=60)
        assert r.status_code == 400, r.text[:200]

    # --- lifecycle actions cross-tenant ---
    def test_lifecycle_actions_404_cross_tenant(self):
        vic_uid = self.state["vic"]["user"]["id"]
        s = new_session(self.state["atk"]["token"])
        for path in ("approve", "suspend", "activate"):
            r = s.post(f"{API}/admin/users/{vic_uid}/{path}", json={}, timeout=60)
            assert r.status_code == 404, f"{path} cross-tenant -> {r.status_code}"
        r = s.post(f"{API}/admin/users/{vic_uid}/password", json={"new_password": "pwned12345"}, timeout=60)
        assert r.status_code == 404, f"password cross-tenant -> {r.status_code}"
        r = s.delete(f"{API}/admin/users/{vic_uid}", timeout=60)
        assert r.status_code == 404, f"delete cross-tenant -> {r.status_code}"
        # victim untouched
        chk = requests.post(f"{API}/auth/login", json=self.state["vic"], timeout=60)
        assert chk.status_code == 200 and chk.json().get("token"), "victim login broken after attack"
        vd = mongo().users.find_one({"id": vic_uid})
        assert vd is not None and vd.get("status") == "active"

    # --- lifecycle actions same-tenant ---
    def test_lifecycle_actions_same_tenant_work(self):
        s = new_session(self.state["atk"]["token"])
        email = qa_email("i14life")
        r = s.post(f"{API}/admin/users", json={
            "name": "Life", "email": email, "password": "pass1234", "role": "driver",
        }, timeout=60)
        assert r.status_code == 200, r.text[:300]
        uid = r.json()["id"]
        self.state["extra_emails"].append(email)

        assert s.post(f"{API}/admin/users/{uid}/suspend", json={}, timeout=60).status_code == 200
        assert mongo().users.find_one({"id": uid})["status"] == "suspended"
        lr = requests.post(f"{API}/auth/login", json={"email": email, "password": "pass1234"}, timeout=60)
        assert lr.status_code == 403

        assert s.post(f"{API}/admin/users/{uid}/activate", json={}, timeout=60).status_code == 200
        assert mongo().users.find_one({"id": uid})["status"] == "active"

        pr = s.post(f"{API}/admin/users/{uid}/password", json={"new_password": "newpass987"}, timeout=60)
        assert pr.status_code == 200, pr.text[:200]
        lr = requests.post(f"{API}/auth/login", json={"email": email, "password": "newpass987"}, timeout=60)
        assert lr.status_code == 200 and lr.json().get("token")

        dr = s.delete(f"{API}/admin/users/{uid}", timeout=60)
        assert dr.status_code == 200, dr.text[:200]
        assert mongo().users.find_one({"id": uid}) is None
        assert s.delete(f"{API}/admin/users/{uid}", timeout=60).status_code == 404

    def test_approve_same_tenant_pending_user(self):
        """Pending users only come from legacy /auth/register (Default Account),
        so approve is exercised as the legacy admin on a default-tenant user."""
        from conftest import LEGACY_ADMIN

        email = qa_email("i14reg")
        rr = requests.post(f"{API}/auth/register", json={
            "email": email, "password": "pass1234", "name": "Reg U",
        }, timeout=60)
        assert rr.status_code == 200, rr.text[:300]
        self.state["extra_emails"].append(email)
        doc = mongo().users.find_one({"email": email})
        assert doc["account_id"] == "default", f"register did not stamp default account: {doc.get('account_id')}"
        assert doc["status"] == "pending"
        uid = doc["id"]

        # foreign tenant cannot approve the default-account pending user
        atk = new_session(self.state["atk"]["token"])
        assert atk.post(f"{API}/admin/users/{uid}/approve", json={}, timeout=60).status_code == 404

        legacy = new_session(login(LEGACY_ADMIN)["token"])
        ar = legacy.post(f"{API}/admin/users/{uid}/approve", json={}, timeout=60)
        assert ar.status_code == 200, ar.text[:200]
        assert mongo().users.find_one({"id": uid})["status"] == "active"
        # second approve -> already active -> 404
        assert legacy.post(f"{API}/admin/users/{uid}/approve", json={}, timeout=60).status_code == 404
        legacy.delete(f"{API}/admin/users/{uid}", timeout=60)

    def test_cannot_suspend_or_delete_self(self):
        s = new_session(self.state["atk"]["token"])
        uid = self.state["atk"]["user"]["id"]
        assert s.post(f"{API}/admin/users/{uid}/suspend", json={}, timeout=60).status_code == 400
        assert s.delete(f"{API}/admin/users/{uid}", timeout=60).status_code == 400

    def test_short_password_rejected(self):
        s = new_session(self.state["atk"]["token"])
        uid = self.state["atk"]["user"]["id"]
        r = s.post(f"{API}/admin/users/{uid}/password", json={"new_password": "123"}, timeout=60)
        assert r.status_code == 400, r.text[:200]


class TestPasswordResetScoping:
    state = {}

    @classmethod
    def setup_class(cls):
        atk_tok, atk_user, _a, atk_creds = signup_tenant("I14RATK")
        vic_tok, vic_user, _b, vic_creds = signup_tenant("I14RVIC")
        cls.state["atk"] = {"token": atk_tok, "user": atk_user, **atk_creds}
        cls.state["vic"] = {"token": vic_tok, "user": vic_user, **vic_creds}

    @classmethod
    def teardown_class(cls):
        cl = mongo()
        for key in ("atk", "vic"):
            d = cls.state.get(key)
            if not d:
                continue
            purge_tenant(d["token"], d["email"])
            aid = d["user"].get("account_id")
            cl.users.delete_many({"email": d["email"]})
            cl.password_resets.delete_many({"email": d["email"]})
            if aid:
                for coll in ("vehicles", "refuels", "users", "invitations", "subscriptions", "password_resets"):
                    cl[coll].delete_many({"account_id": aid})
                cl.accounts.delete_many({"id": aid})

    def test_forgot_password_stamps_account_id(self):
        vic = self.state["vic"]
        r = requests.post(f"{API}/auth/forgot-password", json={"email": vic["email"], "reason": "qa"}, timeout=60)
        assert r.status_code == 200, r.text[:200]
        row = mongo().password_resets.find_one({"email": vic["email"]})
        assert row is not None, "reset row not created"
        assert row.get("account_id") == vic["user"]["account_id"], f"account_id not stamped: {row.get('account_id')}"
        self.state["vic_rid"] = row["id"]

    def test_list_resets_scoped(self):
        atk = self.state["atk"]
        requests.post(f"{API}/auth/forgot-password", json={"email": atk["email"], "reason": "qa"}, timeout=60)
        s = new_session(atk["token"])
        r = s.get(f"{API}/admin/password-resets", timeout=60)
        assert r.status_code == 200, r.text[:200]
        docs = r.json()
        emails = [d["email"] for d in docs]
        assert atk["email"] in emails, "own reset row missing"
        assert self.state["vic"]["email"] not in emails, "CROSS-TENANT LEAK in /admin/password-resets"
        aid = atk["user"]["account_id"]
        assert all(d.get("account_id") == aid for d in docs)
        assert all("_id" not in d for d in docs)

    def test_super_admin_sees_all_resets(self):
        s = new_session(login(SUPER_ADMIN)["token"])
        r = s.get(f"{API}/admin/password-resets", timeout=60)
        assert r.status_code == 200
        emails = [d["email"] for d in r.json()]
        assert self.state["atk"]["email"] in emails and self.state["vic"]["email"] in emails

    def test_fulfill_and_dismiss_cross_tenant_404(self):
        vic = self.state["vic"]
        rid = mongo().password_resets.find_one({"email": vic["email"], "status": "pending"})["id"]
        s = new_session(self.state["atk"]["token"])
        r = s.post(f"{API}/admin/password-resets/{rid}/fulfill", json={"new_password": "pwned12345"}, timeout=60)
        assert r.status_code == 404, f"cross-tenant fulfill -> {r.status_code}"
        r2 = s.post(f"{API}/admin/password-resets/{rid}/dismiss", json={}, timeout=60)
        assert r2.status_code == 404, f"cross-tenant dismiss -> {r2.status_code}"
        # victim password unchanged and row still pending
        chk = requests.post(f"{API}/auth/login", json={"email": vic["email"], "password": vic["password"]}, timeout=60)
        assert chk.status_code == 200 and chk.json().get("token"), "victim password was changed!"
        assert mongo().password_resets.find_one({"id": rid})["status"] == "pending"

    def test_fulfill_same_tenant_works(self):
        atk = self.state["atk"]
        s = new_session(atk["token"])
        email = qa_email("i14rmem")
        inv = s.post(f"{API}/members/invite", json={"email": email, "role": "driver", "name": "Mem"}, timeout=60)
        assert inv.status_code == 200, inv.text[:300]
        acc = requests.post(f"{API}/invitations/accept", json={
            "token": inv.json()["token"], "password": "driverpw123", "name": "Mem",
        }, timeout=60)
        assert acc.status_code == 200, acc.text[:300]
        assert requests.post(f"{API}/auth/forgot-password", json={"email": email}, timeout=60).status_code == 200
        rid = mongo().password_resets.find_one({"email": email, "status": "pending"})["id"]
        fr = s.post(f"{API}/admin/password-resets/{rid}/fulfill", json={"new_password": "resetpw999"}, timeout=60)
        assert fr.status_code == 200, fr.text[:300]
        assert mongo().password_resets.find_one({"id": rid})["status"] == "fulfilled"
        lr = requests.post(f"{API}/auth/login", json={"email": email, "password": "resetpw999"}, timeout=60)
        assert lr.status_code == 200 and lr.json().get("token"), lr.text[:200]
        # already-handled row -> 404
        assert s.post(f"{API}/admin/password-resets/{rid}/fulfill", json={"new_password": "again12345"}, timeout=60).status_code == 404

    def test_dismiss_same_tenant_works(self):
        atk = self.state["atk"]
        s = new_session(atk["token"])
        row = mongo().password_resets.find_one({"email": atk["email"], "status": "pending"})
        if not row:
            requests.post(f"{API}/auth/forgot-password", json={"email": atk["email"]}, timeout=60)
            row = mongo().password_resets.find_one({"email": atk["email"], "status": "pending"})
        assert row, "no pending row for own tenant"
        r = s.post(f"{API}/admin/password-resets/{row['id']}/dismiss", json={}, timeout=60)
        assert r.status_code == 200, r.text[:200]
        assert mongo().password_resets.find_one({"id": row["id"]})["status"] == "dismissed"
        assert s.post(f"{API}/admin/password-resets/{row['id']}/dismiss", json={}, timeout=60).status_code == 404
