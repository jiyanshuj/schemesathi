"""Shared Atlas configuration. Local integration tests explicitly set their URI."""
import os
from pathlib import Path

from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.errors import PyMongoError

load_dotenv(Path(__file__).with_name(".env"))
MONGO_URI = os.getenv("MONGO_URI") or os.getenv("MONGODB_URI")
MONGO_DB = os.getenv("MONGO_DB") or os.getenv("DB_NAME") or "SchemeSathi"
if not MONGO_URI:
    raise RuntimeError("Set MONGO_URI to the MongoDB Atlas connection string.")
try:
    client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000, connectTimeoutMS=5000,
                         socketTimeoutMS=15000, connect=False, tz_aware=True)
    db = client[MONGO_DB]
except (PyMongoError, ValueError):
    raise RuntimeError("Invalid MongoDB configuration. Check the URI, database and DNS.") from None
