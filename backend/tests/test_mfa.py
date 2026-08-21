"""MFA (TOTP) for Super Admin — run serially (-n 0); it temporarily enables MFA
on the seeded super admin account and disables it again in teardown.
"""
import time

import pyotp
import pytest
import requests

from conftest import API, SUPER_ADMIN, login, new_session


class TestSuperAdminMfa:
    state = {}

    @classmethod
    def teardown_class(cls):
        """Always leave the super admin with MFA disabled."""
        secret = cls.state.get("secret")
        token = cls.state.get("token")
        if not secret or not token:
            return
        try:
            requests.post(
                f"{API}/admin/mfa/disable",
                json={"code": pyotp.TOTP(secret).now()},
                headers={"Authorization": f"Bearer {token}"},
                timeout=60,
            )
        except Exception:
            pass

    def test_setup_returns_secret(self):
        token = login(SUPER_ADMIN)["token"]
        self.__class__.state["token"] = token
        c = new_session(token)
        r = c.get(f"{API}/admin/mfa/setup", timeout=60)
        assert r.status_code == 200, r.text[:300]
        b = r.json()
        assert b["secret"] and len(b["secret"]) >= 16
        assert b["otpauth_url"].startswith("otpauth://totp/")
        assert SUPER_ADMIN["email"].replace("@", "%40") in b["otpauth_url"] or SUPER_ADMIN["email"] in b["otpauth_url"]
        self.__class__.state["secret"] = b["secret"]

    def test_setup_requires_super_admin(self, admin_client):
        r = admin_client.get(f"{API}/admin/mfa/setup", timeout=60)
        assert r.status_code == 403

    def test_enable_rejects_bad_code(self):
        c = new_session(self.state["token"])
        r = c.post(f"{API}/admin/mfa/enable", json={"secret": self.state["secret"], "code": "000000"}, timeout=60)
        assert r.status_code == 400

    def test_enable_with_valid_code(self):
        c = new_session(self.state["token"])
        code = pyotp.TOTP(self.state["secret"]).now()
        r = c.post(f"{API}/admin/mfa/enable", json={"secret": self.state["secret"], "code": code}, timeout=60)
        assert r.status_code == 200, r.text[:300]
        assert r.json()["ok"] is True

    def test_login_now_requires_mfa(self):
        r = requests.post(f"{API}/auth/login", json=SUPER_ADMIN, timeout=60)
        assert r.status_code == 200
        b = r.json()
        assert b.get("mfa_required") is True, b
        assert b.get("tmp_token")
        assert "token" not in b
        self.__class__.state["tmp_token"] = b["tmp_token"]

    def test_tmp_token_cannot_access_api(self):
        """SECURITY: the mfa_pending token must not authorise protected routes."""
        tmp = self.state["tmp_token"]
        r = new_session(tmp).get(f"{API}/super/stats", timeout=60)
        assert r.status_code in (401, 403), (
            f"MFA BYPASS: mfa_pending tmp_token authorised /super/stats ({r.status_code})"
        )

    def test_verify_wrong_code_401(self):
        r = requests.post(f"{API}/auth/mfa/verify", json={"tmp_token": self.state["tmp_token"], "code": "123456"}, timeout=60)
        assert r.status_code == 401

    def test_verify_correct_code_returns_jwt(self):
        totp = pyotp.TOTP(self.state["secret"])
        r = requests.post(f"{API}/auth/mfa/verify", json={"tmp_token": self.state["tmp_token"], "code": totp.now()}, timeout=60)
        assert r.status_code == 200, r.text[:300]
        b = r.json()
        assert b["token"] and b["user"]["is_super_admin"] is True
        assert "mfa_totp_secret" not in b["user"] and "password_hash" not in b["user"]
        real = new_session(b["token"])
        assert real.get(f"{API}/super/stats", timeout=60).status_code == 200
        self.__class__.state["token"] = b["token"]

    def test_verify_rejects_non_mfa_token(self):
        r = requests.post(f"{API}/auth/mfa/verify", json={"tmp_token": self.state["token"], "code": "123456"}, timeout=60)
        assert r.status_code == 400

    def test_disable_requires_valid_code_then_works(self):
        c = new_session(self.state["token"])
        bad = c.post(f"{API}/admin/mfa/disable", json={"code": "000000"}, timeout=60)
        assert bad.status_code == 400
        # avoid reusing the same 30s window as enable/verify
        time.sleep(1)
        ok = c.post(f"{API}/admin/mfa/disable", json={"code": pyotp.TOTP(self.state["secret"]).now()}, timeout=60)
        assert ok.status_code == 200, ok.text[:300]
        after = requests.post(f"{API}/auth/login", json=SUPER_ADMIN, timeout=60)
        assert after.status_code == 200
        assert not after.json().get("mfa_required")
        assert after.json().get("token")
        self.__class__.state.pop("secret", None)

    def test_audit_records_mfa_events(self):
        c = new_session(login(SUPER_ADMIN)["token"])
        events = c.get(f"{API}/super/audit", params={"limit": 200}, timeout=60).json()
        actions = {e["action"] for e in events}
        assert "mfa_enable" in actions and "mfa_disable" in actions, sorted(actions)
