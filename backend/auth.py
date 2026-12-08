"""
Simple offline auth: username/password stored locally (bcrypt-hashed) in SQLite.
Uses a lightweight signed token (JWT via python-jose) with a locally generated
secret persisted to disk, so no external service is ever contacted.
"""
import os
import secrets
from datetime import datetime, timedelta

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import jwt, JWTError
import bcrypt

from database import get_db, now

security = HTTPBearer()

SECRET_PATH = os.path.join(os.path.dirname(__file__), "data", ".secret")
os.makedirs(os.path.dirname(SECRET_PATH), exist_ok=True)
if not os.path.exists(SECRET_PATH):
    with open(SECRET_PATH, "w") as f:
        f.write(secrets.token_hex(32))
with open(SECRET_PATH) as f:
    SECRET_KEY = f.read().strip()

ALGORITHM = "HS256"
TOKEN_EXPIRE_HOURS = 24 * 7


def hash_password(password: str) -> str:
    # bcrypt has a hard 72-byte input limit; truncate defensively.
    pw_bytes = password.encode("utf-8")[:72]
    return bcrypt.hashpw(pw_bytes, bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, hashed: str) -> bool:
    pw_bytes = password.encode("utf-8")[:72]
    return bcrypt.checkpw(pw_bytes, hashed.encode("utf-8"))


def create_token(user_id: int, username: str) -> str:
    payload = {
        "sub": str(user_id),
        "username": username,
        "exp": datetime.utcnow() + timedelta(hours=TOKEN_EXPIRE_HOURS),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def register_user(username: str, password: str):
    with get_db() as db:
        existing = db.execute(
            "SELECT id FROM users WHERE username=?", (username,)
        ).fetchone()
        if existing:
            raise HTTPException(400, "Username already exists")
        db.execute(
            "INSERT INTO users (username, password_hash, created_at) VALUES (?,?,?)",
            (username, hash_password(password), now()),
        )
        user = db.execute(
            "SELECT id, username FROM users WHERE username=?", (username,)
        ).fetchone()
        return user


def authenticate_user(username: str, password: str):
    with get_db() as db:
        user = db.execute(
            "SELECT * FROM users WHERE username=?", (username,)
        ).fetchone()
        if not user or not verify_password(password, user["password_hash"]):
            raise HTTPException(401, "Invalid username or password")
        return user


def get_current_user(creds: HTTPAuthorizationCredentials = Depends(security)):
    token = creds.credentials
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = int(payload["sub"])
        username = payload["username"]
        return {"id": user_id, "username": username}
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token"
        )
