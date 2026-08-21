import os
import uuid

import pytest
import requests
from dotenv import dotenv_values

frontend_env = dotenv_values("/app/frontend/.env")
_base = os.environ.get("REACT_APP_BACKEND_URL") or frontend_env.get("REACT_APP_BACKEND_URL")
if not _base:
    raise RuntimeError("REACT_APP_BACKEND_URL missing")
BASE_URL = _base.rstrip("/")
API = f"{BASE_URL}/api"

LEGACY_ADMIN = {"email": "admin@fueltrack.app", "password": "admin123"}
SUPER_ADMIN = {"email": "superadmin@fueltrack.app", "password": "super123"}
RAKESH = {"email": "rakesh@test.com", "password": "pass1234"}


def new_session(token=None):
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    if token:
        s.headers.update({"Authorization": f"Bearer {token}"})
    return s


def login(creds):
    r = requests.post(f"{API}/auth/login", json=creds, timeout=60)
    if r.status_code != 200:
        pytest.fail(f"Login failed for {creds['email']}: {r.status_code} {r.text[:300]}")
    body = r.json()
    if body.get("mfa_required"):
        pytest.fail(f"Unexpected MFA challenge for {creds['email']}")
    if not body.get("token"):
        pytest.fail(f"Login response missing token for {creds['email']}: {body}")
    return body


def signup_tenant(prefix="TEST"):
    """Create a throwaway tenant. Returns (token, user, account, creds)."""
    email = f"{prefix.lower()}_{uuid.uuid4().hex[:8]}@qamail.co"
    payload = {
        "email": email,
        "password": "pass1234",
        "name": f"{prefix} Owner",
        "account_name": f"TEST_{prefix} Garage",
        "accept_terms": True,
        "accept_privacy": True,
        "marketing_opt_in": False,
    }
    r = requests.post(f"{API}/auth/signup", json=payload, timeout=60)
    if r.status_code != 200:
        pytest.fail(f"signup failed: {r.status_code} {r.text[:300]}")
    b = r.json()
    return b["token"], b["user"], b.get("account"), {"email": email, "password": "pass1234"}


def purge_tenant(token, email):
    """Self-service delete of a throwaway tenant."""
    try:
        requests.post(
            f"{API}/account/delete",
            json={"confirm_email": email, "reason": "qa cleanup"},
            headers={"Authorization": f"Bearer {token}"},
            timeout=60,
        )
    except Exception:
        pass

def upgrade_to_pro(account_id: str, plan_id: str = "pro"):
    """Elevate a throwaway tenant to the Pro plan via super admin so tests can
    exercise gated AI features. Requires SUPER_ADMIN creds to be valid."""
    login_body = login(SUPER_ADMIN)
    token = login_body["token"]
    # If super admin has MFA enabled, complete challenge (test creds don't in preview)
    r = requests.post(
        f"{API}/super/accounts/{account_id}/subscription",
        json={"plan_id": plan_id, "status": "active"},
        headers={"Authorization": f"Bearer {token}"},
        timeout=60,
    )
    if r.status_code != 200:
        pytest.fail(f"upgrade_to_pro failed: {r.status_code} {r.text[:300]}")
    return r.json()




@pytest.fixture(scope="class")
def admin_token():
    return login(LEGACY_ADMIN)["token"]


@pytest.fixture(scope="class")
def super_token():
    return login(SUPER_ADMIN)["token"]


@pytest.fixture(scope="class")
def rakesh_token():
    return login(RAKESH)["token"]


@pytest.fixture(scope="class")
def admin_client(admin_token):
    return new_session(admin_token)


@pytest.fixture(scope="class")
def super_client(super_token):
    return new_session(super_token)


@pytest.fixture(scope="class")
def rakesh_client(rakesh_token):
    return new_session(rakesh_token)
