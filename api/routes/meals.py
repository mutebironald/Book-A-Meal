from flask import Blueprint, g
from sqlalchemy import func, select

from ..auth import login_required
from ..errors import APIError, ValidationError
from ..extensions import db
from ..models import Meal
from ..validation import Validator, json_body

bp = Blueprint("meals", __name__, url_prefix="/api/v1/meals")

MAX_PRICE = 10_000_000


def _own_meal(meal_id):
    meal = db.session.get(Meal, meal_id)
    # 404 (not 403) for other caterers' meals, so ids don't leak.
    if meal is None or meal.caterer_id != g.user.id:
        raise APIError(404, "Meal not found.")
    return meal


def _ensure_unique_name(name, exclude_id=None):
    query = select(Meal.id).where(Meal.caterer_id == g.user.id,
                                  func.lower(Meal.name) == name.lower())
    if exclude_id:
        query = query.where(Meal.id != exclude_id)
    if db.session.scalar(query):
        raise ValidationError({"name": "You already have a meal with this name."})


@bp.get("")
@login_required("caterer")
def list_meals():
    meals = db.session.scalars(
        select(Meal).where(Meal.caterer_id == g.user.id).order_by(Meal.name)).all()
    return {"meals": [m.to_dict() for m in meals]}


@bp.post("")
@login_required("caterer")
def create_meal():
    clean = (Validator(json_body())
             .string("name", min_len=2, max_len=80)
             .integer("price", minimum=1, maximum=MAX_PRICE)
             .string("description", required=False, max_len=500, default="")
             .url("image_url")
             .done())
    _ensure_unique_name(clean["name"])
    meal = Meal(caterer_id=g.user.id, **clean)
    db.session.add(meal)
    db.session.commit()
    return {"meal": meal.to_dict()}, 201


@bp.get("/<int:meal_id>")
@login_required("caterer")
def get_meal(meal_id):
    return {"meal": _own_meal(meal_id).to_dict()}


@bp.patch("/<int:meal_id>")
@bp.put("/<int:meal_id>")
@login_required("caterer")
def update_meal(meal_id):
    meal = _own_meal(meal_id)
    data = json_body()
    v = Validator(data)
    # Partial update: only validate fields that were sent.
    if "name" in data:
        v.string("name", min_len=2, max_len=80)
    if "price" in data:
        v.integer("price", minimum=1, maximum=MAX_PRICE)
    if "description" in data:
        v.string("description", required=False, max_len=500, default="")
    if "image_url" in data:
        v.url("image_url")
    clean = v.done()
    if "image_url" in data and "image_url" not in clean:
        clean["image_url"] = None  # an empty value clears the image
    if not clean:
        raise APIError(400, "Send at least one of: name, price, description, image_url.")
    if "name" in clean:
        _ensure_unique_name(clean["name"], exclude_id=meal.id)
    for key, value in clean.items():
        setattr(meal, key, value)
    db.session.commit()
    return {"meal": meal.to_dict()}


@bp.delete("/<int:meal_id>")
@login_required("caterer")
def delete_meal(meal_id):
    meal = _own_meal(meal_id)
    db.session.delete(meal)
    db.session.commit()
    return "", 204
