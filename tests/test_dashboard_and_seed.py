from api.seed import seed_demo


def test_dashboard_summarises_today_and_trend(customer, caterer, make_meal):
    meal = make_meal("Pilau", 10000)
    [item] = caterer.put("/api/v1/menu/mine/wednesday", json={"meal_ids": [meal["id"]]}).get_json()["items"]
    orders = [customer.post("/api/v1/orders", json={"items": [{"menu_item_id": item["id"], "quantity": q}]})
              .get_json()["orders"][0] for q in (1, 2, 3)]
    caterer.patch(f"/api/v1/orders/{orders[0]['id']}", json={"status": "cancelled"})
    caterer.patch(f"/api/v1/orders/{orders[1]['id']}", json={"status": "preparing"})

    data = caterer.get("/api/v1/dashboard").get_json()
    assert data["today"]["day"] == "wednesday"
    assert data["today"]["orders"] == 2  # cancelled orders don't count
    assert data["today"]["revenue"] == 50000
    assert data["today"]["by_status"] == {"pending": 1, "preparing": 1, "ready": 0,
                                          "completed": 0, "cancelled": 1}
    assert data["today"]["meals_on_menu"] == 1 and data["meal_count"] == 1
    assert len(data["trend"]) == 7 and data["trend"][-1]["revenue"] == 50000
    assert data["top_meals"] == [{"name": "Pilau", "quantity": 5, "revenue": 50000}]


def test_dashboard_is_caterer_only(customer):
    assert customer.get("/api/v1/dashboard").status_code == 403


def test_seed_is_idempotent_and_loginable(app, client):
    assert seed_demo() is True
    assert seed_demo() is False
    res = client.post("/api/v1/auth/login", json={"email": "customer@example.com", "password": "password123"})
    assert res.status_code == 200
    token = client.post("/api/v1/auth/login", json={
        "email": "amina@example.com", "password": "password123"}).get_json()["token"]
    dash = client.get("/api/v1/dashboard", headers={"Authorization": f"Bearer {token}"})
    assert dash.status_code == 200 and dash.get_json()["meal_count"] == 5
