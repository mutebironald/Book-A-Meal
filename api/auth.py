"""JWT issuing/verification and route guards."""
from datetime import UTC, datetime
from functools import wraps

import jwt
from flask import current_app, g, request

from .errors import APIError
from .extensions import db
from .models import User


def issue_token(user):
    now = datetime.now(UTC)  # wall clock, never the (test) app clock
    payload = {
        "sub": str(user.id),
        "role": user.role,
        "iat": now,
        "exp": now + current_app.config["JWT_EXPIRES"],
    }
    return jwt.encode(payload, current_app.config["SECRET_KEY"], algorithm="HS256")


def _user_from_request():
    header = request.headers.get("Authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise APIError(401, "Sign in to continue.", code="missing_token")
    try:
        payload = jwt.decode(token, current_app.config["SECRET_KEY"], algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        raise APIError(401, "Your session has expired. Please sign in again.", code="token_expired") from None
    except jwt.InvalidTokenError:
        raise APIError(401, "Your session is invalid. Please sign in again.", code="invalid_token") from None
    user = db.session.get(User, int(payload["sub"]))
    if user is None:
        raise APIError(401, "This account no longer exists.", code="invalid_token")
    return user


def login_required(role=None):
    """Require a valid bearer token; optionally require a role."""
    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            g.user = _user_from_request()
            if role and g.user.role != role:
                raise APIError(403, f"Only {role}s can do that.")
            return view(*args, **kwargs)
        return wrapper
    return decorator
