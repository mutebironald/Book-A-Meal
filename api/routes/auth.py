from flask import Blueprint, g
from sqlalchemy import select

from ..auth import issue_token, login_required
from ..errors import APIError, ValidationError
from ..extensions import db
from ..models import ROLES, User
from ..validation import Validator, json_body

bp = Blueprint("auth", __name__, url_prefix="/api/v1/auth")


def _session(user, status=200):
    return {"user": user.to_dict(), "token": issue_token(user)}, status


@bp.post("/signup")
def signup():
    data = json_body()
    v = (Validator(data)
         .string("name", max_len=80)
         .email()
         .password()
         .choice("role", ROLES, default="customer"))
    if data.get("role") == "caterer":
        v.string("restaurant", min_len=2, max_len=120)
    clean = v.done()

    if db.session.scalar(select(User).where(User.email == clean["email"])):
        raise ValidationError({"email": "An account with this email already exists."},
                              message="That email is already registered.")

    user = User(name=clean["name"], email=clean["email"], role=clean["role"],
                restaurant=clean.get("restaurant"))
    user.set_password(clean["password"])
    db.session.add(user)
    db.session.commit()
    return _session(user, 201)


@bp.post("/login")
def login():
    data = json_body()
    email = str(data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    user = db.session.scalar(select(User).where(User.email == email)) if email else None
    if not user or not isinstance(password, str) or not user.check_password(password):
        # Same message for unknown email and wrong password, to avoid account enumeration.
        raise APIError(401, "Incorrect email or password.", code="invalid_credentials")
    return _session(user)


@bp.get("/me")
@login_required()
def me():
    return {"user": g.user.to_dict()}
