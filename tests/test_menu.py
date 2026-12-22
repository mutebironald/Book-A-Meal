def test_caterer_builds_a_day_and_public_sees_it(client, caterer, make_meal):
    a, b = make_meal("Pilau", 10000), make_meal("Rolex", 4000)
    res = caterer.put("/api/v1/menu/mine/wednesday", json={"meal_ids": [a["id"], b["id"]]})
    assert res.status_code == 200
    assert [i["meal"]["name"] for i in res.get_json()["items"]] == ["Pilau", "Rolex"]

    # Frozen clock: today is Wednesday.
    public = client.get("/api/v1/menu").get_json()
    assert public["day"] == public["today"] == "wednesday" and public["orderable"] is True
    assert {i["meal"]["name"] for i in public["items"]} == {"Pilau", "Rolex"}
    assert public["items"][0]["caterer"]["restaurant"] == caterer.user["restaurant"]

    tuesday = client.get("/api/v1/menu?day=tuesday").get_json()
    assert tuesday["items"] == [] and tuesday["orderable"] is False


def test_put_replaces_the_day(caterer, make_meal):
    a, b = make_meal("A meal"), make_meal("B meal")
    caterer.put("/api/v1/menu/mine/monday", json={"meal_ids": [a["id"], b["id"]]})
    res = caterer.put("/api/v1/menu/mine/monday", json={"meal_ids": [b["id"]]})
    assert [i["meal"]["id"] for i in res.get_json()["items"]] == [b["id"]]
    week = caterer.get("/api/v1/menu/mine").get_json()
    assert list(week["days"]) == ["monday", "tuesday", "wednesday", "thursday", "friday",
                                  "saturday", "sunday"]
    assert [i["meal"]["id"] for i in week["days"]["monday"]] == [b["id"]]
    assert week["today"] == "wednesday"


def test_cannot_put_other_caterers_meals_on_menu(signup, caterer, make_meal):
    foreign = make_meal("Theirs", api=signup("caterer"))
    res = caterer.put("/api/v1/menu/mine/monday", json={"meal_ids": [foreign["id"]]})
    assert res.status_code == 422


def test_bad_day_and_bad_payload(client, caterer):
    assert client.get("/api/v1/menu?day=funday").status_code == 404
    assert caterer.put("/api/v1/menu/mine/funday", json={"meal_ids": []}).status_code == 404
    assert caterer.put("/api/v1/menu/mine/monday", json={"meal_ids": "1"}).status_code == 422


def test_deleting_a_meal_removes_it_from_menus(client, caterer, make_meal):
    meal = make_meal()
    caterer.put("/api/v1/menu/mine/wednesday", json={"meal_ids": [meal["id"]]})
    caterer.delete(f"/api/v1/meals/{meal['id']}")
    assert client.get("/api/v1/menu").get_json()["items"] == []
