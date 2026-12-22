from datetime import UTC, datetime

import pytest

from api import create_app
from api.extensions import db

# Wednesday 2026-06-17, 09:00 UTC (12:00 in Kampala).
FROZEN_NOW = datetime(2026, 6, 17, 9, 0, tzinfo=UTC)


@pytest.fixture
def app():
    app = create_app("testing", CLOCK=lambda: FROZEN_NOW)
    with app.app_context():
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


class Api:
    """Thin helper around the test client that remembers a bearer token."""

    def __init__(self, client, token=None, user=None):
        self.client, self.token, self.user = client, token, user

    def _headers(self):
        return {"Authorization": f"Bearer {self.token}"} if self.token else {}

    def get(self, url, **kw):
        return self.client.get(url, headers=self._headers(), **kw)

    def post(self, url, json=None):
        return self.client.post(url, json=json, headers=self._headers())

    def patch(self, url, json=None):
        return self.client.patch(url, json=json, headers=self._headers())

    def put(self, url, json=None):
        return self.client.put(url, json=json, headers=self._headers())

    def delete(self, url):
        return self.client.delete(url, headers=self._headers())


@pytest.fixture
def signup(client):
    counter = {"n": 0}

    def _signup(role="customer", **extra):
        counter["n"] += 1
        body = {"name": f"User {counter['n']}", "email": f"user{counter['n']}@example.com",
                "password": "secret123", "role": role}
        if role == "caterer":
            body["restaurant"] = f"Restaurant {counter['n']}"
        body.update(extra)
        res = client.post("/api/v1/auth/signup", json=body)
        assert res.status_code == 201, res.get_json()
        data = res.get_json()
        return Api(client, data["token"], data["user"])

    return _signup


@pytest.fixture
def caterer(signup):
    return signup("caterer")


@pytest.fixture
def customer(signup):
    return signup("customer")


@pytest.fixture
def make_meal(caterer):
    def _make(name="Rolex", price=4000, api=None, **extra):
        res = (api or caterer).post("/api/v1/meals", json={"name": name, "price": price, **extra})
        assert res.status_code == 201, res.get_json()
        return res.get_json()["meal"]
    return _make
