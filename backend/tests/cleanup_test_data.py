"""One-off cleanup of QA-created tenants (accounts named TEST_* / emails @qamail.co)."""
import asyncio
import os

from dotenv import dotenv_values
from motor.motor_asyncio import AsyncIOMotorClient

env = dotenv_values("/app/backend/.env")
MONGO_URL = os.environ.get("MONGO_URL") or env.get("MONGO_URL")
DB_NAME = os.environ.get("DB_NAME") or env.get("DB_NAME")

COLLS = [
    "refuels", "service_requests", "service_bills", "service_logs", "vehicle_documents",
    "notifications", "push_subscriptions", "vehicles", "invitations", "users", "subscriptions",
]


async def main():
    client = AsyncIOMotorClient(MONGO_URL)
    db = client[DB_NAME]
    accounts = await db.accounts.find({"name": {"$regex": "^TEST_"}}, {"_id": 0, "id": 1, "name": 1}).to_list(1000)
    ids = [a["id"] for a in accounts]
    print("QA accounts to purge:", len(ids))
    for coll in COLLS:
        r = await db[coll].delete_many({"account_id": {"$in": ids}})
        if r.deleted_count:
            print(f"  {coll}: {r.deleted_count}")
    r = await db.users.delete_many({"email": {"$regex": "@qamail\\.co$"}})
    print("  stray qa users:", r.deleted_count)
    r = await db.invitations.delete_many({"email": {"$regex": "@qamail\\.co$"}})
    print("  stray qa invitations:", r.deleted_count)
    r = await db.accounts.delete_many({"id": {"$in": ids}})
    print("  accounts:", r.deleted_count)
    r = await db.plans.delete_many({"id": {"$regex": "^test_plan_"}})
    print("  stray test plans:", r.deleted_count)
    # orphan subscriptions (account deleted but subscription row kept -> inflates MRR)
    live = {a["id"] async for a in db.accounts.find({}, {"id": 1})}
    r = await db.subscriptions.delete_many({"account_id": {"$nin": list(live)}})
    print("  orphan subscriptions:", r.deleted_count)
    # sanity: legacy data intact
    print("default vehicles:", await db.vehicles.count_documents({"account_id": "default"}))
    hacked = await db.vehicles.count_documents({"name": "HACKED_BY_QA"})
    print("HACKED_BY_QA vehicles left:", hacked)
    print("PWNED vehicles left:", await db.vehicles.count_documents({"name": "PWNED"}))
    client.close()


asyncio.run(main())
