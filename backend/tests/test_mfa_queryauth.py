"""Residual MFA-gap probe: get_user_from_token (query-param auth used by /api/files)
does not check the mfa_pending claim. Run serially (-n 0): temporarily enables MFA
on the seeded super admin; teardown always disables it.
"""
import base64
import uuid

import pyotp
import pytest
import requests

from conftest import API, SUPER_ADMIN, login, new_session, purge_tenant, signup_tenant

PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAFAAH/q842iQAAAABJRU5ErkJggg=="
)


class TestMfaPendingQueryParamAuth:
    state = {}

    @classmethod
    def teardown_class(cls):
        secret, token = cls.state.get("secret"), cls.state.get("full_token")
        if secret and token:
            try:
                requests.post(
                    f"{API}/admin/mfa/disable",
                    json={"code": pyotp.TOTP(secret).now()},
                    headers={"Authorization": f"Bearer {token}"},
                    timeout=60,
                )
            except Exception:
                pass
        tok, creds = cls.state.get("tenant_token"), cls.state.get("tenant_creds")
        if tok and creds:
            purge_tenant(tok, creds["email"])

    def test_tmp_token_rejected_on_files_query_param(self):
        # A victim tenant with one uploaded receipt
        tok, _u, _acc, creds = signup_tenant("MFAFILE")
        self.__class__.state["tenant_token"] = tok
        self.__class__.state["tenant_creds"] = creds
        s = new_session(tok)
        v = s.post(f"{API}/vehicles", json={"number": f"QA{uuid.uuid4().hex[:6].upper()}", "name": "V", "fuel_type": "Petrol"}, timeout=60)
        assert v.status_code == 200, v.text[:200]
        r = s.post(f"{API}/refuels", json={"vehicle_id": v.json()["id"], "odometer": 100, "litres": 5, "rate": 100, "amount": 500}, timeout=60)
        assert r.status_code == 200, r.text[:200]
        up = requests.post(
            f"{API}/refuels/{r.json()['id']}/receipt",
            files={"file": ("r.png", PNG, "image/png")},
            headers={"Authorization": f"Bearer {tok}"},
            timeout=90,
        )
        assert up.status_code == 200, up.text[:200]
        path = up.json()["receipt_path"]

        # Enable MFA on the super admin
        sa_token = login(SUPER_ADMIN)["token"]
        self.__class__.state["full_token"] = sa_token
        sc = new_session(sa_token)
        setup = sc.get(f"{API}/admin/mfa/setup", timeout=60)
        assert setup.status_code == 200, setup.text[:200]
        secret = setup.json()["secret"]
        self.__class__.state["secret"] = secret
        en = sc.post(f"{API}/admin/mfa/enable", json={"secret": secret, "code": pyotp.TOTP(secret).now()}, timeout=60)
        assert en.status_code == 200, en.text[:200]

        challenge = requests.post(f"{API}/auth/login", json=SUPER_ADMIN, timeout=60).json()
        assert challenge.get("mfa_required") is True and challenge.get("tmp_token")
        tmp = challenge["tmp_token"]

        # Bearer header path (already fixed in get_current_user)
        hdr = requests.get(f"{API}/files/{path}", headers={"Authorization": f"Bearer {tmp}"}, timeout=60)
        # Query-param path (get_user_from_token)
        qp = requests.get(f"{API}/files/{path}", params={"auth": tmp}, timeout=60)
        assert hdr.status_code == 401, f"tmp_token accepted on /files via Bearer ({hdr.status_code})"
        assert qp.status_code == 401, (
            f"MFA BYPASS: mfa_pending tmp_token served a foreign tenant's file via ?auth= ({qp.status_code})"
        )
