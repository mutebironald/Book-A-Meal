from collections import OrderedDict
from datetime import timedelta

from flask import Blueprint, current_app, g, request
from sqlalchemy import select
from sqlalchemy.orm import joinedload, selectinload

from ..auth import login_required
from ..clock import local_day_bounds_utc, now_local, today_name
from ..errors import APIError, ValidationError
from ..extensions import db
from ..models import (
    CATERER_TRANSITIONS,
    CUSTOMER_TRANSITIONS,
    ORDER_STATUSES,
    Meal,
    MenuItem,
    Order,
    OrderItem,
    utcnow,
)
from ..validation import Validator, json_body

bp = Blueprint("orders", __name__, url_prefix="/api/v1/orders")

MAX_LINES = 20
MAX_QUANTITY = 20


def _load_options():
    return (joinedload(Order.customer), joinedload(Order.caterer), selectinload(Order.items))


@bp.post("")
@login_required("customer")
def place_order():
    data = json_body()
    note = Validator(data).string("note", required=False, max_len=280, default="").done().get("note", "")
    lines = data.get("items")
    if not isinstance(lines, list) or not lines:
        raise ValidationError({"items": "Add at least one meal to your order."})
    if len(lines) > MAX_LINES:
        raise ValidationError({"items": f"An order can have at most {MAX_LINES} different meals."})

    # Merge duplicate lines and validate quantities.
    quantities = OrderedDict()
    for index, line in enumerate(lines):
        clean = (Validator(line if isinstance(line, dict) else {})
                 .integer("menu_item_id", minimum=1)
                 .integer("quantity", minimum=1, maximum=MAX_QUANTITY)
                 .errors)
        if clean:
            raise ValidationError({f"items[{index}]": clean})
        item_id, qty = int(line["menu_item_id"]), int(line["quantity"])
        quantities[item_id] = quantities.get(item_id, 0) + qty
        if quantities[item_id] > MAX_QUANTITY:
            raise ValidationError({f"items[{index}]": {"quantity": f"Must be at most {MAX_QUANTITY}."}})

    menu_items = {mi.id: mi for mi in db.session.scalars(
        select(MenuItem).options(joinedload(MenuItem.meal).joinedload(Meal.caterer))
        .where(MenuItem.id.in_(quantities))).all()}
    missing = [i for i in quantities if i not in menu_items]
    if missing:
        raise ValidationError({"items": f"These meals are no longer on the menu: {missing}."})
    today = today_name()
    not_today = [i for i in quantities if menu_items[i].day != today]
    if not_today:
        raise ValidationError({"items": f"You can only order from today's ({today}) menu."})

    # One order per caterer, with a price snapshot so later edits don't rewrite history.
    by_caterer = OrderedDict()
    for item_id, qty in quantities.items():
        meal = menu_items[item_id].meal
        order = by_caterer.get(meal.caterer_id)
        if order is None:
            order = by_caterer[meal.caterer_id] = Order(
                customer_id=g.user.id, caterer_id=meal.caterer_id, note=note, total=0)
        order.items.append(OrderItem(meal_id=meal.id, meal_name=meal.name,
                                     unit_price=meal.price, quantity=qty))
        order.total += meal.price * qty

    db.session.add_all(by_caterer.values())
    db.session.commit()
    return {"orders": [o.to_dict() for o in by_caterer.values()]}, 201


@bp.get("")
@login_required()
def list_orders():
    query = select(Order).options(*_load_options()).order_by(Order.created_at.desc(), Order.id.desc())
    if g.user.is_caterer:
        query = query.where(Order.caterer_id == g.user.id)
    else:
        query = query.where(Order.customer_id == g.user.id)

    status = request.args.get("status")
    if status:
        statuses = [s for s in status.split(",") if s]
        bad = [s for s in statuses if s not in ORDER_STATUSES]
        if bad:
            raise ValidationError({"status": f"Unknown status: {', '.join(bad)}."})
        query = query.where(Order.status.in_(statuses))
    if request.args.get("date") == "today":
        start, end = local_day_bounds_utc(now_local().date())
        query = query.where(Order.created_at >= start, Order.created_at < end)

    orders = db.session.scalars(query.limit(200)).unique().all()
    return {"orders": [o.to_dict() for o in orders]}


def _visible_order(order_id):
    order = db.session.scalar(select(Order).options(*_load_options()).where(Order.id == order_id))
    if order is None or g.user.id not in (order.customer_id, order.caterer_id):
        raise APIError(404, "Order not found.")
    return order


@bp.get("/<int:order_id>")
@login_required()
def get_order(order_id):
    return {"order": _visible_order(order_id).to_dict()}


@bp.patch("/<int:order_id>")
@login_required()
def update_status(order_id):
    order = _visible_order(order_id)
    new_status = Validator(json_body()).choice("status", ORDER_STATUSES).done()["status"]

    if g.user.id == order.caterer_id:
        allowed = CATERER_TRANSITIONS.get(order.status, set())
    else:
        allowed = CUSTOMER_TRANSITIONS.get(order.status, set())
        window = timedelta(minutes=current_app.config["CANCEL_WINDOW_MINUTES"])
        if new_status == "cancelled" and utcnow() - order.created_at > window:
            raise APIError(409, "This order can no longer be cancelled.", code="cancel_window_passed")

    if new_status not in allowed:
        raise APIError(409, f"An order that is {order.status} can't be marked {new_status}.",
                       code="invalid_transition")
    order.status = new_status
    db.session.commit()
    return {"order": order.to_dict()}
