"""Relational storage. SQLite for development; PostgreSQL in production."""
import os
import sqlite3
import json
from pathlib import Path
from contextlib import contextmanager
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
DATABASE_URL = os.getenv("DATABASE_URL", "")
POSTGRES = DATABASE_URL.startswith(("postgres://", "postgresql://"))
SQLITE_PATH = os.getenv("SQLITE_PATH", str(ROOT / "twiggy.db"))

class Connection:
    def __init__(self, raw):
        self.raw = raw

    def execute(self, sql, params=()):
        if POSTGRES:
            sql = sql.replace("?", "%s")
        return self.raw.execute(sql, params)

    def many(self, sql, rows):
        if POSTGRES:
            with self.raw.cursor() as cur:
                cur.executemany(sql.replace("?", "%s"), rows)
        else:
            self.raw.executemany(sql, rows)

@contextmanager
def database(write=False):
    if POSTGRES:
        import psycopg
        from psycopg.rows import dict_row
        raw = psycopg.connect(DATABASE_URL.replace("postgres://", "postgresql://", 1), row_factory=dict_row)
    else:
        raw = sqlite3.connect(SQLITE_PATH, timeout=20)
        raw.row_factory = sqlite3.Row
        raw.execute("PRAGMA foreign_keys=ON")
        raw.execute("PRAGMA busy_timeout=20000")
    try:
        if write and not POSTGRES:
            raw.execute("BEGIN IMMEDIATE")
        yield Connection(raw)
        raw.commit()
    except BaseException:
        raw.rollback()
        raise
    finally:
        raw.close()

def lock_user(db, uid):
    # PostgreSQL row locks serialize all changes to one user's cart/order.
    return db.execute("SELECT * FROM users WHERE id=?" + (" FOR UPDATE" if POSTGRES else ""), (uid,)).fetchone()

SCHEMA = [
    """CREATE TABLE IF NOT EXISTS users (
        id TEXT PRIMARY KEY, email TEXT UNIQUE NOT NULL, password_hash TEXT,
        name TEXT NOT NULL, profile TEXT NOT NULL, cart_version INTEGER NOT NULL DEFAULT 0,
        cart_constraints TEXT NOT NULL DEFAULT '{}', chat_state TEXT NOT NULL DEFAULT '{}'
    )""",
    """CREATE TABLE IF NOT EXISTS tokens (
        token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        expires_at DOUBLE PRECISION NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS restaurants (
        id TEXT PRIMARY KEY, name TEXT NOT NULL, city TEXT NOT NULL, cuisine TEXT NOT NULL,
        description TEXT NOT NULL, lat DOUBLE PRECISION NOT NULL, lng DOUBLE PRECISION NOT NULL,
        rating DOUBLE PRECISION NOT NULL, open_hours TEXT NOT NULL, is_open INTEGER NOT NULL,
        price_band INTEGER NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS dishes (
        id TEXT PRIMARY KEY, restaurant_id TEXT NOT NULL REFERENCES restaurants(id), name TEXT NOT NULL,
        veg_type TEXT NOT NULL, jain_friendly INTEGER NOT NULL, spice_level INTEGER NOT NULL,
        allergens TEXT NOT NULL, price INTEGER NOT NULL, prep_minutes INTEGER NOT NULL,
        rating DOUBLE PRECISION NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS cart_items (
        user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE, dish_id TEXT NOT NULL REFERENCES dishes(id),
        quantity INTEGER NOT NULL CHECK(quantity BETWEEN 1 AND 50), PRIMARY KEY(user_id,dish_id)
    )""",
    """CREATE TABLE IF NOT EXISTS confirmations (
        id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), cart_version INTEGER NOT NULL,
        snapshot TEXT NOT NULL, expires_at DOUBLE PRECISION NOT NULL, used INTEGER NOT NULL DEFAULT 0
    )""",
    """CREATE TABLE IF NOT EXISTS orders (
        id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), confirmation_id TEXT UNIQUE NOT NULL,
        snapshot TEXT NOT NULL, created_at DOUBLE PRECISION NOT NULL, cancelled INTEGER NOT NULL DEFAULT 0
    )""",
    "CREATE INDEX IF NOT EXISTS menu_restaurant ON dishes(restaurant_id)",
    "CREATE INDEX IF NOT EXISTS restaurant_city ON restaurants(city)",
    "CREATE INDEX IF NOT EXISTS order_user ON orders(user_id)",
    "CREATE INDEX IF NOT EXISTS confirmation_user ON confirmations(user_id)"
]

def initialize():
    with database(write=True) as db:
        if POSTGRES:
            db.execute("SELECT pg_advisory_xact_lock(638814)")
        for statement in SCHEMA:
            db.execute(statement)
        restaurants = json.loads((ROOT / "data/restaurants.json").read_text(encoding="utf-8"))
        dishes = json.loads((ROOT / "data/dishes.json").read_text(encoding="utf-8"))
        if db.execute("SELECT COUNT(*) AS n FROM restaurants").fetchone()["n"] == 0:
            db.many("INSERT INTO restaurants VALUES (?,?,?,?,?,?,?,?,?,?,?)", [
                (r["id"], r["name"], r["city"], r["cuisine"], r["description"], r["lat"], r["lng"],
                 r["rating"], r["open_hours"], int(r["is_open"]), r["price_band"]) for r in restaurants])
            db.many("INSERT INTO dishes VALUES (?,?,?,?,?,?,?,?,?,?)", [
                (d["id"], d["restaurant_id"], d["name"], d["veg_type"], int(d["jain_friendly"]),
                 d["spice_level"], json.dumps(d["allergens"]), d["price"], d["prep_minutes"], d["rating"]) for d in dishes])
