from datetime import timedelta

import jwt


def test_health(client):
    assert client.get("/api/v1/health").get_json() == {"status": "ok"}


def test_signup_returns_user_and_token(client):
    res = client.post("/api/v1/auth/signup", json={
        "name": "Grace", "email": "Grace@Example.com ", "password": "secret123"})
    assert res.status_code == 201
    body = res.get_json()
    assert body["user"]["email"] == "grace@example.com"
    assert body["user"]["role"] == "customer"
    assert "password" not in str(body["user"]) and "hash" not in str(body["user"])
    assert body["token"]


def test_caterer_signup_requires_restaurant(client):
    res = client.post("/api/v1/auth/signup", json={
        "name": "Amina", "email": "a@example.com", "password": "secret123", "role": "caterer"})
    assert res.status_code == 422
    assert "restaurant" in res.get_json()["error"]["fields"]


def test_signup_reports_every_invalid_field(client):
    res = client.post("/api/v1/auth/signup", json={"email": "nope", "password": "short", "role": "admin"})
    fields = res.get_json()["error"]["fields"]
    assert res.status_code == 422
    assert set(fields) == {"name", "email", "password", "role"}


def test_password_needs_letter_and_number(client):
    res = client.post("/api/v1/auth/signup", json={
        "name": "X", "email": "x@example.com", "password": "abcdefghij"})
    assert res.get_json()["error"]["fields"]["password"].startswith("Must contain")


def test_duplicate_email_is_rejected(client, customer):
    res = client.post("/api/v1/auth/signup", json={
        "name": "Again", "email": customer.user["email"].upper(), "password": "secret123"})
    assert res.status_code == 422
    assert "email" in res.get_json()["error"]["fields"]


def test_login_and_me(client, customer):
    res = client.post("/api/v1/auth/login", json={"email": customer.user["email"], "password": "secret123"})
    assert res.status_code == 200
    token = res.get_json()["token"]
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.get_json()["user"]["id"] == customer.user["id"]


def test_login_does_not_reveal_which_part_was_wrong(client, customer):
    wrong_pw = client.post("/api/v1/auth/login",
                           json={"email": customer.user["email"], "password": "nope12345"})
    no_user = client.post("/api/v1/auth/login", json={"email": "ghost@example.com", "password": "nope12345"})
    assert wrong_pw.status_code == no_user.status_code == 401
    assert wrong_pw.get_json() == no_user.get_json()


def test_requests_without_or_with_bad_tokens_are_rejected(client, app):
    assert client.get("/api/v1/auth/me").get_json()["error"]["code"] == "missing_token"
    bad = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer garbage"})
    assert bad.status_code == 401 and bad.get_json()["error"]["code"] == "invalid_token"

    expired = jwt.encode({"sub": "1", "exp": 0}, app.config["SECRET_KEY"], algorithm="HS256")
    res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert res.get_json()["error"]["code"] == "token_expired"


def test_token_signed_with_another_key_is_rejected(client, customer):
    forged = jwt.encode({"sub": str(customer.user["id"])}, "x" * 40, algorithm="HS256")
    res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {forged}"})
    assert res.status_code == 401


def test_non_json_body_is_a_400(client):
    res = client.post("/api/v1/auth/login", data="email=x", content_type="application/x-www-form-urlencoded")
    assert res.status_code == 400


def test_unknown_route_is_json_404(client):
    res = client.get("/api/v1/nope")
    assert res.status_code == 404 and res.get_json()["error"]["code"] == "not_found"


def test_token_expiry_is_configurable(app, customer):
    payload = jwt.decode(customer.token, app.config["SECRET_KEY"], algorithms=["HS256"])
    assert timedelta(seconds=payload["exp"] - payload["iat"]) == app.config["JWT_EXPIRES"]
