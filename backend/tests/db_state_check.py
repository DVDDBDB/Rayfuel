"""Ad-hoc DB hygiene / leftover check. Run: python tests/db_state_check.py"""
import os

from dotenv import dotenv_values
from pymongo import MongoClient

env = dotenv_values("/app/backend/.env")
cl = MongoClient(os.environ.get("MONGO_URL") or env["MONGO_URL"])[os.environ.get("DB_NAME") or env["DB_NAME"]]

print("users total:", cl.users.count_documents({}))
print("qamail users:", cl.users.count_documents({"email": {"$regex": "qamail.co"}}))
print("TEST_ accounts:", cl.accounts.count_documents({"name": {"$regex": "^TEST_"}}))
print("users without account_id:", cl.users.count_documents({"account_id": {"$in": [None]}, "role": {"$ne": "super_admin"}}))
print("users missing account_id field:", cl.users.count_documents({"account_id": {"$exists": False}, "role": {"$ne": "super_admin"}}))
print("password_resets total:", cl.password_resets.count_documents({}))
print("password_resets missing account_id:", cl.password_resets.count_documents({"account_id": {"$exists": False}}))
print("password_resets null account_id:", cl.password_resets.count_documents({"account_id": None}))
print("qamail password_resets:", cl.password_resets.count_documents({"email": {"$regex": "qamail.co"}}))
acc_ids = {a["id"] for a in cl.accounts.find({}, {"id": 1})}
print("orphan vehicles:", cl.vehicles.count_documents({"account_id": {"$nin": list(acc_ids)}}))
print("orphan refuels:", cl.refuels.count_documents({"account_id": {"$nin": list(acc_ids)}}))
print("orphan subscriptions:", cl.subscriptions.count_documents({"account_id": {"$nin": list(acc_ids)}}))
default = cl.accounts.find_one({"id": "default"})
print("default account:", bool(default), "vehicles:", cl.vehicles.count_documents({"account_id": "default"}))
print("vehicles indexes:", list(cl.vehicles.index_information().keys()))
