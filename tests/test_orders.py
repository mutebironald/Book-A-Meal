from datetime import timedelta

import pytest

from api.extensions import db
from api.models import Order


@pytest.fixture
def todays_menu(caterer, make_meal):
    meals = [make_meal("Pilau", 10000), make_meal("Juice", 3000)]
    items = caterer.put("/api/v1/menu/mine/wednesday",
                        json={"meal_ids": [m["id"] for m in meals]}).get_json()["items"]
    return {i["meal"]["name"]: i["id"] for i in items}


def test_customer_places_order_and_caterer_sees_it(customer, caterer, todays_menu):
    res = customer.post("/api/v1/orders", json={"note": "No onions", "items": [
        {"menu_item_id": todays_menu["Pilau"], "quantity": 2},
        {"menu_item_id": todays_menu["Juice"], "quantity": 1},
        {"menu_item_id": todays_menu["Juice"], "quantity": 1},  # merged with the line above
    ]})
    assert res.status_code == 201
    [order] = res.get_json()["orders"]
    assert order["total"] == 2 * 10000 + 2 * 3000
    assert order["status"] == "pending" and order["note"] == "No onions"
    assert {i["name"]: i["quantity"] for i in order["items"]} == {"Pilau": 2, "Juice": 2}

    assert [o["id"] for o in customer.get("/api/v1/orders").get_json()["orders"]] == [order["id"]]
    assert [o["id"] for o in caterer.get("/api/v1/orders").get_json()["orders"]] == [order["id"]]
    assert caterer.get("/api/v1/orders?date=today&status=pending").get_json()["orders"]


def test_cart_spanning_caterers_creates_one_order_each(customer, signup, todays_menu, make_meal):
    other = signup("caterer")
    fish = make_meal("Fish", 25000, api=other)
    res = other.put("/api/v1/menu/mine/wednesday", json={"meal_ids": [fish["id"]]})
    [fish_item] = res.get_json()["items"]
    res = customer.post("/api/v1/orders", json={"items": [
        {"menu_item_id": todays_menu["Pilau"], "quantity": 1},
        {"menu_item_id": fish_item["id"], "quantity": 1}]})
    assert sorted(o["total"] for o in res.get_json()["orders"]) == [10000, 25000]


def test_price_is_snapshotted(customer, caterer, todays_menu):
    customer.post("/api/v1/orders", json={"items": [{"menu_item_id": todays_menu["Pilau"], "quantity": 1}]})
    meal_id = caterer.get("/api/v1/meals").get_json()["meals"][1]["id"]  # sorted: Juice, Pilau
    caterer.patch(f"/api/v1/meals/{meal_id}", json={"price": 99999, "name": "Pilau deluxe"})
    [order] = customer.get("/api/v1/orders").get_json()["orders"]
    assert order["total"] == 10000 and order["items"][0]["name"] == "Pilau"


def test_cannot_order_from_another_days_menu(customer, caterer, make_meal):
    meal = make_meal()
    [item] = caterer.put("/api/v1/menu/mine/friday", json={"meal_ids": [meal["id"]]}).get_json()["items"]
    res = customer.post("/api/v1/orders", json={"items": [{"menu_item_id": item["id"], "quantity": 1}]})
    assert res.status_code == 422 and "today" in res.get_json()["error"]["fields"]["items"]


@pytest.mark.parametrize("items", [[], None, [{"menu_item_id": 999, "quantity": 1}],
                                   [{"menu_item_id": 1, "quantity": 0}],
                                   [{"menu_item_id": 1, "quantity": 21}], ["junk"]])
def test_order_validation(customer, todays_menu, items):
    assert customer.post("/api/v1/orders", json={"items": items}).status_code == 422


def test_caterers_cannot_place_orders(caterer, todays_menu):
    line = {"menu_item_id": todays_menu["Pilau"], "quantity": 1}
    res = caterer.post("/api/v1/orders", json={"items": [line]})
    assert res.status_code == 403


def _place(customer, todays_menu):
    return customer.post("/api/v1/orders", json={
        "items": [{"menu_item_id": todays_menu["Pilau"], "quantity": 1}]}).get_json()["orders"][0]


def test_caterer_moves_order_through_statuses(customer, caterer, todays_menu):
    order = _place(customer, todays_menu)
    for status in ("preparing", "ready", "completed"):
        res = caterer.patch(f"/api/v1/orders/{order['id']}", json={"status": status})
        assert res.status_code == 200 and res.get_json()["order"]["status"] == status
    res = caterer.patch(f"/api/v1/orders/{order['id']}", json={"status": "pending"})
    assert res.status_code == 409


def test_customer_can_cancel_pending_order_only(customer, caterer, todays_menu):
    first = _place(customer, todays_menu)
    assert customer.patch(f"/api/v1/orders/{first['id']}", json={"status": "cancelled"}).status_code == 200

    second = _place(customer, todays_menu)
    caterer.patch(f"/api/v1/orders/{second['id']}", json={"status": "preparing"})
    assert customer.patch(f"/api/v1/orders/{second['id']}", json={"status": "cancelled"}).status_code == 409
    # Customers can't advance orders.
    third = _place(customer, todays_menu)
    assert customer.patch(f"/api/v1/orders/{third['id']}", json={"status": "ready"}).status_code == 409


def test_cancel_window(customer, todays_menu, app):
    order = _place(customer, todays_menu)
    row = db.session.get(Order, order["id"])
    row.created_at -= timedelta(minutes=app.config["CANCEL_WINDOW_MINUTES"] + 1)
    db.session.commit()
    res = customer.patch(f"/api/v1/orders/{order['id']}", json={"status": "cancelled"})
    assert res.status_code == 409 and res.get_json()["error"]["code"] == "cancel_window_passed"


def test_orders_are_private(customer, signup, todays_menu):
    order = _place(customer, todays_menu)
    stranger, other_caterer = signup("customer"), signup("caterer")
    for api in (stranger, other_caterer):
        assert api.get(f"/api/v1/orders/{order['id']}").status_code == 404
        assert api.get("/api/v1/orders").get_json()["orders"] == []


def test_order_history_survives_meal_deletion(customer, caterer, todays_menu):
    _place(customer, todays_menu)
    for meal in caterer.get("/api/v1/meals").get_json()["meals"]:
        caterer.delete(f"/api/v1/meals/{meal['id']}")
    [order] = customer.get("/api/v1/orders").get_json()["orders"]
    assert order["items"][0]["name"] == "Pilau" and order["items"][0]["meal_id"] is None


def test_unknown_status_filter(customer):
    assert customer.get("/api/v1/orders?status=lost").status_code == 422
