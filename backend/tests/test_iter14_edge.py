"""Edge probes: super-admin POST /api/admin/users tenant stamping."""
import uuid

import requests
from pymongo import MongoClient
from dotenv import dotenv_values

from conftest import API, SUPER_ADMIN, login, new_session

env = dotenv_values("/app/backend/.env")
cl = MongoClient(env["MONGO_URL"])[env["DB_NAME"]]


def test_super_admin_created_user_account_id():
    s = new_session(login(SUPER_ADMIN)["token"])
    email = f"i14sup_{uuid.uuid4().hex[:8]}@qamail.co"
    r = s.post(f"{API}/admin/users", json={"name": "Sup", "email": email, "password": "pass1234", "role": "user"}, timeout=60)
    try:
        assert r.status_code in (200, 400), r.text[:300]
        if r.status_code == 200:
            body = r.json()
            print("SUPER-CREATED USER account_id =", body.get("account_id"), "role =", body.get("role"))
            assert body.get("account_id"), "super admin created a TENANT-LESS (orphan) user via POST /admin/users"
    finally:
        cl.users.delete_many({"email": email})
