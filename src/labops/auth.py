import base64
import binascii
import hashlib
import hmac
import json
import secrets
import time
from fastapi import HTTPException
from sqlalchemy import select
from .database import Membership, User


def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 260000).hex()
    return salt + ":" + digest


def verify_password(password, encoded):
    return hmac.compare_digest(password_hash(password, encoded.split(":")[0]), encoded)


def token_for(user, secret):
    payload = base64.urlsafe_b64encode(json.dumps({"sub": user.id, "exp": int(time.time()) + 8 * 3600}).encode()).decode().rstrip("=")
    signature = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return payload + "." + signature


def authenticate(token, secret, session):
    try:
        payload, signature = token.split(".")
        expected = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature, expected):
            raise ValueError()
        data = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        if data["exp"] < time.time():
            raise ValueError()
        user = session.get(User, data["sub"])
        if not user:
            raise ValueError()
        return user
    except (ValueError, KeyError, TypeError, binascii.Error, json.JSONDecodeError):
        raise HTTPException(401, "Session expired. Please sign in again.")


def require_lab(session, user, lab_id, manager=False):
    membership = session.get(Membership, (user.id, lab_id))
    if not membership or (manager and membership.role not in {"manager", "admin"}):
        raise HTTPException(403, "You do not have access to this lab or action")
    return membership
