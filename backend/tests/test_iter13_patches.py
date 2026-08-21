"""Iteration 13 probes:
1. POST /api/account/delete must purge password_resets for ALL member emails.
2. scope() must be fail-closed for an active non-super user with no account_id.
3. Legacy /api/admin/users + /api/admin/password-resets tenant scoping.
Run serially (-n 0) is not required, but each class is self-contained.
"""
import os
import uuid

import pytest
import requests
from dotenv import dotenv_values

from conftest import API, SUPER_ADMIN, login, new_session, purge_tenant, signup_tenant

backend_env = dotenv_values("/app/backend/.env")
JWT_SECRET = os.environ.get("JWT_SECRET") or backend_env.get("JWT_SECRET")
MONGO_URL = os.environ.get("MONGO_URL") or backend_env.get("MONGO_URL")
DB_NAME = os.environ.get("DB_NAME") or backend_env.get("DB_NAME")


def super_list_resets():
    tok = login(SUPER_ADMIN)["token"]
    r = new_session(tok).get(f"{API}/admin/password-resets", timeout=60)
    assert r.status_code == 200, r.text[:200]
    return [d["email"] for d in r.json()]


# ---------- 1. account/delete password_resets cleanup ----------
class TestAccountDeleteResetCleanup:
    def test_all_member_password_resets_removed(self):
        owner_tok, owner, _acc, creds = signup_tenant("PWRESET")
        s = new_session(owner_tok)
        member_email = f"pwr_{uuid.uuid4().hex[:8]}@qamail.co"
        inv = s.post(f"{API}/members/invite", json={"email": member_email, "role": "driver", "name": "Drv"}, timeout=60)
        assert inv.status_code == 200, inv.text[:300]
        acc = requests.post(
            f"{API}/invitations/accept",
            json={"token": inv.json()["token"], "password": "driverpw123", "name": "Drv"},
            timeout=60,
        )
        assert acc.status_code == 200, acc.text[:300]

        for em in (creds["email"], member_email):
            r = requests.post(f"{API}/auth/forgot-password", json={"email": em, "reason": "qa"}, timeout=60)
            assert r.status_code == 200, r.text[:200]

        emails = super_list_resets()
        assert creds["email"] in emails, "owner reset row missing after forgot-password"
        assert member_email in emails, "member reset row missing after forgot-password"

        purge_tenant(owner_tok, creds["email"])

        emails_after = super_list_resets()
        assert creds["email"] not in emails_after, "owner password_reset survived account deletion"
        assert member_email not in emails_after, "MEMBER password_reset survived account deletion"


# ---------- 2. scope() fail-closed ----------
class TestScopeFailClosed:
    state = {}

    @classmethod
    def teardown_class(cls):
        uid = cls.state.get("uid")
        if uid:
            from pymongo import MongoClient

            MongoClient(MONGO_URL)[DB_NAME].users.delete_one({"id": uid})

    def test_user_without_account_id_sees_nothing(self):
        import time

        import jwt as pyjwt
        from pymongo import MongoClient

        if not JWT_SECRET:
            pytest.skip("JWT_SECRET unavailable")
        cl = MongoClient(MONGO_URL)[DB_NAME]
        uid = str(uuid.uuid4())
        self.__class__.state["uid"] = uid
        cl.users.insert_one({
            "id": uid,
            "email": f"noaid_{uuid.uuid4().hex[:8]}@qamail.co",
            "name": "No Tenant",
            "role": "account_owner",
            "status": "active",
            "password_hash": "x",
            "created_at": "2026-01-01T00:00:00+00:00",
        })
        token = pyjwt.encode(
            {"sub": uid, "email": "noaid@qamail.co", "role": "account_owner", "exp": int(time.time()) + 3600},
            JWT_SECRET,
            algorithm="HS256",
        )
        s = new_session(token)
        for path in ("/vehicles", "/refuels", "/service-requests", "/service-bills", "/documents"):
            r = s.get(f"{API}{path}", timeout=60)
            assert r.status_code in (200, 403, 404), f"{path} -> {r.status_code} {r.text[:150]}"
            if r.status_code == 200:
                body = r.json()
                items = body if isinstance(body, list) else body.get("items", body)
                assert items == [] or items == {}, f"FAIL-OPEN: {path} leaked {len(items)} docs to a tenant-less user"


# ---------- 3. legacy /api/admin/* scoping ----------
class TestLegacyAdminEndpointsScoping:
    state = {}

    @classmethod
    def teardown_class(cls):
        for key in ("atk", "vic"):
            d = cls.state.get(key)
            if d:
                purge_tenant(d["token"], d["email"])
        from pymongo import MongoClient

        cl = MongoClient(MONGO_URL)[DB_NAME]
        if cls.state.get("orphan_user_email"):
            cl.users.delete_many({"email": cls.state["orphan_user_email"]})
        for key in ("atk", "vic"):
            d = cls.state.get(key)
            if d:
                aid = d["user"].get("account_id")
                cl.users.delete_many({"email": d["email"]})
                if aid:
                    for coll in ("vehicles", "refuels", "users", "invitations", "subscriptions", "accounts"):
                        cl[coll].delete_many({"account_id": aid} if coll != "accounts" else {"id": aid})
                cl.password_resets.delete_many({"email": d["email"]})

    @pytest.fixture(scope="class", autouse=True)
    def setup(self):
        atk_tok, atk_user, _a, atk_creds = signup_tenant("ADMATK")
        vic_tok, vic_user, _b, vic_creds = signup_tenant("ADMVIC")
        self.__class__.state["atk"] = {"token": atk_tok, "email": atk_creds["email"], "user": atk_user}
        self.__class__.state["vic"] = {
            "token": vic_tok, "email": vic_creds["email"], "user": vic_user, "password": vic_creds["password"],
        }
        yield

    def test_admin_users_list_is_tenant_scoped(self):
        s = new_session(self.state["atk"]["token"])
        r = s.get(f"{API}/admin/users", timeout=60)
        assert r.status_code in (200, 403), r.text[:200]
        if r.status_code == 403:
            return
        emails = [u.get("email") for u in r.json()]
        leaked = [e for e in emails if e and e != self.state["atk"]["email"]]
        assert not leaked, f"CROSS-TENANT LEAK: /admin/users returned {len(leaked)} foreign users e.g. {leaked[:5]}"

    def test_admin_users_list_never_leaks_mfa_secret(self):
        tok = login(SUPER_ADMIN)["token"]
        r = new_session(tok).get(f"{API}/admin/users", timeout=60)
        assert r.status_code == 200
        with_secret = [u.get("email") for u in r.json() if "mfa_totp_secret" in u]
        assert not with_secret, f"mfa_totp_secret exposed for {with_secret}"

    def test_password_resets_list_scoped(self):
        vic = self.state["vic"]
        requests.post(f"{API}/auth/forgot-password", json={"email": vic["email"]}, timeout=60)
        s = new_session(self.state["atk"]["token"])
        r = s.get(f"{API}/admin/password-resets", timeout=60)
        assert r.status_code in (200, 403), r.text[:200]
        if r.status_code == 403:
            return
        emails = [d.get("email") for d in r.json()]
        assert vic["email"] not in emails, "CROSS-TENANT LEAK: /admin/password-resets exposes other tenants' requests"

    def test_cannot_suspend_or_activate_foreign_user(self):
        vic = self.state["vic"]
        s = new_session(self.state["atk"]["token"])
        r = s.post(f"{API}/admin/users/{vic['user']['id']}/suspend", json={}, timeout=60)
        assert r.status_code in (403, 404), f"DoS: attacker suspended a foreign tenant's owner ({r.status_code})"
        r2 = s.post(f"{API}/admin/users/{vic['user']['id']}/activate", json={}, timeout=60)
        assert r2.status_code in (403, 404), f"attacker activated a foreign tenant's user ({r2.status_code})"

    def test_admin_create_user_gets_account_id(self):
        s = new_session(self.state["atk"]["token"])
        email = f"admcreate_{uuid.uuid4().hex[:8]}@qamail.co"
        r = s.post(f"{API}/admin/users", json={"name": "X", "email": email, "password": "pass1234", "role": "user"}, timeout=60)
        if r.status_code == 200:
            self.__class__.state["orphan_user_email"] = email
            assert r.json().get("account_id"), "POST /admin/users created a tenant-less (orphan) user"
        else:
            assert r.status_code in (403, 404), r.text[:200]

    def test_cannot_reset_foreign_user_password(self):
        vic = self.state["vic"]
        s = new_session(self.state["atk"]["token"])
        r = s.post(f"{API}/admin/users/{vic['user']['id']}/password", json={"new_password": "pwned12345"}, timeout=60)
        assert r.status_code in (403, 404), f"TAKEOVER: attacker set foreign user's password ({r.status_code})"
        # victim's original password must still work
        chk = requests.post(f"{API}/auth/login", json={"email": vic["email"], "password": vic["password"]}, timeout=60)
        assert chk.status_code == 200 and chk.json().get("token"), "victim can no longer log in"

    def test_cannot_delete_foreign_user(self):
        vic = self.state["vic"]
        s = new_session(self.state["atk"]["token"])
        r = s.delete(f"{API}/admin/users/{vic['user']['id']}", timeout=60)
        assert r.status_code in (403, 404), f"DESTRUCTIVE: attacker deleted a foreign tenant's owner ({r.status_code})"
