from collections import Counter
from datetime import timedelta

from flask import Blueprint, g
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from ..auth import login_required
from ..clock import local_day_bounds_utc, now_local, to_local_date, today_name
from ..extensions import db
from ..models import DAYS, Meal, MenuItem, Order

bp = Blueprint("dashboard", __name__, url_prefix="/api/v1/dashboard")

TREND_DAYS = 7
TOP_MEALS_DAYS = 30


@bp.get("")
@login_required("caterer")
def dashboard():
    today = now_local().date()
    since, _ = local_day_bounds_utc(today - timedelta(days=TOP_MEALS_DAYS - 1))
    orders = db.session.scalars(
        select(Order).options(selectinload(Order.items))
        .where(Order.caterer_id == g.user.id, Order.created_at >= since)).all()

    trend = {today - timedelta(days=i): {"orders": 0, "revenue": 0}
             for i in reversed(range(TREND_DAYS))}
    status_today = Counter()
    top = Counter()
    revenue_by_meal = Counter()

    for order in orders:
        local_date = to_local_date(order.created_at)
        if local_date == today:
            status_today[order.status] += 1
        if order.status == "cancelled":
            continue
        if local_date in trend:
            trend[local_date]["orders"] += 1
            trend[local_date]["revenue"] += order.total
        for item in order.items:
            top[item.meal_name] += item.quantity
            revenue_by_meal[item.meal_name] += item.quantity * item.unit_price

    meals_on_menu_today = db.session.scalar(
        select(func.count(MenuItem.id)).join(MenuItem.meal)
        .where(Meal.caterer_id == g.user.id, MenuItem.day == today_name()))
    meal_count = db.session.scalar(select(func.count(Meal.id)).where(Meal.caterer_id == g.user.id))

    todays = trend[today]
    return {
        "today": {
            "date": today.isoformat(),
            "day": today_name(),
            "orders": todays["orders"],
            "revenue": todays["revenue"],
            "by_status": {s: status_today.get(s, 0)
                          for s in ("pending", "preparing", "ready", "completed", "cancelled")},
            "meals_on_menu": meals_on_menu_today,
        },
        "meal_count": meal_count,
        "trend": [{"date": d.isoformat(), "day": DAYS[d.weekday()], **v} for d, v in trend.items()],
        "top_meals": [{"name": name, "quantity": qty, "revenue": revenue_by_meal[name]}
                      for name, qty in top.most_common(5)],
    }
