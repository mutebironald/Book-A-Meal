def test_caterer_can_crud_meals(caterer):
    res = caterer.post("/api/v1/meals", json={"name": "Luwombo", "price": "18000", "description": "Stew"})
    assert res.status_code == 201
    meal = res.get_json()["meal"]
    assert meal["price"] == 18000 and meal["description"] == "Stew"

    assert [m["name"] for m in caterer.get("/api/v1/meals").get_json()["meals"]] == ["Luwombo"]

    res = caterer.patch(f"/api/v1/meals/{meal['id']}", json={"price": 20000})
    assert res.get_json()["meal"] == {**meal, "price": 20000}

    assert caterer.delete(f"/api/v1/meals/{meal['id']}").status_code == 204
    assert caterer.get(f"/api/v1/meals/{meal['id']}").status_code == 404


def test_customers_cannot_manage_meals(customer):
    assert customer.get("/api/v1/meals").status_code == 403
    assert customer.post("/api/v1/meals", json={"name": "X", "price": 1}).status_code == 403


def test_meal_validation(caterer):
    res = caterer.post("/api/v1/meals", json={"name": "", "price": -5, "image_url": "ftp://x"})
    assert res.status_code == 422
    assert set(res.get_json()["error"]["fields"]) == {"name", "price", "image_url"}
    assert caterer.post("/api/v1/meals", json={"name": "Fish", "price": 12.5}).status_code == 422
    assert caterer.post("/api/v1/meals", json={"name": "Fish", "price": True}).status_code == 422


def test_meal_names_are_unique_per_caterer_case_insensitive(caterer, signup, make_meal):
    make_meal("Rolex")
    res = caterer.post("/api/v1/meals", json={"name": "rolex", "price": 100})
    assert res.status_code == 422
    # A different caterer may use the same name.
    make_meal("Rolex", api=signup("caterer"))


def test_caterers_cannot_see_or_touch_each_others_meals(signup, make_meal):
    other = signup("caterer")
    meal = make_meal("Secret sauce")
    assert other.get("/api/v1/meals").get_json()["meals"] == []
    assert other.get(f"/api/v1/meals/{meal['id']}").status_code == 404
    assert other.patch(f"/api/v1/meals/{meal['id']}", json={"price": 1}).status_code == 404
    assert other.delete(f"/api/v1/meals/{meal['id']}").status_code == 404


def test_empty_update_is_rejected(caterer, make_meal):
    meal = make_meal()
    assert caterer.patch(f"/api/v1/meals/{meal['id']}", json={}).status_code == 400


def test_rename_to_existing_name_is_rejected(caterer, make_meal):
    make_meal("A meal")
    b = make_meal("B meal")
    assert caterer.patch(f"/api/v1/meals/{b['id']}", json={"name": "a MEAL"}).status_code == 422
    assert caterer.patch(f"/api/v1/meals/{b['id']}", json={"name": "B meal"}).status_code == 200
