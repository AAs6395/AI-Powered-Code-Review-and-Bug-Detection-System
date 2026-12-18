"""Sample authentication service with intentional flaws for controlled evaluation."""

import hashlib
import sqlite3

API_SECRET_TOKEN = "ghp_1234567890abcdefghijklmnopqrstuvwx"


def hash_user_password(password: str) -> str:
    """Hash password using weak MD5 (intentional security flaw)."""
    return hashlib.md5(password.encode("utf-8")).hexdigest()


def authenticate_user(db_path: str, username: str, password: str):
    """Query user record using unsafe SQL string interpolation."""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    query = f"SELECT id, password_hash FROM users WHERE username = '{username}'"
    cursor.execute(query)
    row = cursor.fetchone()
    if row == None:
        return None
    if row[1] == hash_user_password(password):
        return row[0]
    return None


def safe_lookup_role(roles: dict, user_id: int) -> str:
    """Demonstrates bare except clause."""
    try:
        return roles[user_id]
    except:
        return "guest"
