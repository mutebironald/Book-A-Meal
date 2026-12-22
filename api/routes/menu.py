from flask import Blueprint, g, request
from sqlalchemy import select
from sqlalchemy.orm import joinedload

from ..auth import login_required
from ..clock import today_name
from ..errors import APIError, ValidationError
from ..extensions import db
from ..models import DAYS, Meal, MenuItem
from ..validation import json_body

bp = Blueprint("menu", __name__, url_prefix="/api/v1/menu")


def _day_or_404(day):
    day = (day or "").lower()
    if day not in DAYS:
        raise APIError(404, f"Unknown day '{day}'. Use one of: {', '.join(DAYS)}.")
    return day


@bp.get("")
def public_menu():
    """Everything on offer for a weekday (default: today), across all caterers."""
    today = today_name()
    day = _day_or_404(request.args.get("day") or today)
    items = db.session.scalars(
        select(MenuItem)
        .join(MenuItem.meal)
        .options(joinedload(MenuItem.meal).joinedload(Meal.caterer))
        .where(MenuItem.day == day)
        .order_by(Meal.caterer_id, Meal.name)
    ).all()
    return {"day": day, "today": today, "orderable": day == today,
            "items": [i.to_dict() for i in items]}


@bp.get("/mine")
@login_required("caterer")
def my_week():
    """The signed-in caterer's whole week, keyed by day."""
    items = db.session.scalars(
        select(MenuItem).join(MenuItem.meal)
        .options(joinedload(MenuItem.meal))
        .where(Meal.caterer_id == g.user.id)
        .order_by(Meal.name)
    ).all()
    week = {day: [] for day in DAYS}
    for item in items:
        week[item.day].append(item.to_dict(include_caterer=False))
    return {"today": today_name(), "days": week}


@bp.put("/mine/<day>")
@login_required("caterer")
def set_day(day):
    """Replace the caterer's menu for one day with the given meal ids."""
    day = _day_or_404(day)
    meal_ids = json_body().get("meal_ids")
    if not isinstance(meal_ids, list) or not all(isinstance(i, int) and not isinstance(i, bool)
                                                 for i in meal_ids):
        raise ValidationError({"meal_ids": "Must be a list of meal ids."})
    wanted = set(meal_ids)

    owned = set(db.session.scalars(
        select(Meal.id).where(Meal.caterer_id == g.user.id, Meal.id.in_(wanted))).all())
    missing = wanted - owned
    if missing:
        raise ValidationError({"meal_ids": f"Unknown meal ids: {sorted(missing)}."})

    current = db.session.scalars(
        select(MenuItem).join(MenuItem.meal)
        .where(Meal.caterer_id == g.user.id, MenuItem.day == day)).all()
    current_ids = {item.meal_id for item in current}
    for item in current:
        if item.meal_id not in wanted:
            db.session.delete(item)
    for meal_id in wanted - current_ids:
        db.session.add(MenuItem(meal_id=meal_id, day=day))
    db.session.commit()

    items = db.session.scalars(
        select(MenuItem).join(MenuItem.meal)
        .where(Meal.caterer_id == g.user.id, MenuItem.day == day).order_by(Meal.name)).all()
    return {"day": day, "items": [i.to_dict(include_caterer=False) for i in items]}
