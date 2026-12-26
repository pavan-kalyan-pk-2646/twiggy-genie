from datetime import timedelta

from sqlalchemy import select

from app import clock
from app.db import session_scope
from app.models import AccessToken, User

from .conftest import NOON, code

REG = {"email": "Asha@Example.com", "password": "correct horse", "full_name": "Asha", "city": "bangalore"}


def test_register_login_logout(client):
    r = client.post("/api/auth/register", json=REG)
    assert r.status_code == 201 and r.json()["user"]["email"] == "asha@example.com" and r.json()["user"]["city"] == "Bengaluru"
    assert client.post("/api/auth/register", json=REG).status_code == 409
    r = client.post("/api/auth/login", json={"email": "asha@example.com", "password": "correct horse"})
    h = {"Authorization": f"Bearer {r.json()['token']}"}
    assert client.get("/api/me", headers=h).status_code == 200
    assert client.post("/api/auth/logout", headers=h).status_code == 204
    assert client.get("/api/me", headers=h).status_code == 401


def test_bad_logins_look_identical(client):
    client.post("/api/auth/register", json=REG)
    a = client.post("/api/auth/login", json={"email": "asha@example.com", "password": "wrong"})
    b = client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "wrong"})
    assert a.status_code == b.status_code == 401 and a.json() == b.json()


def test_secrets_are_hashed(client):
    raw = client.post("/api/auth/register", json=REG).json()["token"]
    with session_scope() as s:
        assert s.scalar(select(User)).password_hash.startswith("$argon2id$")
        assert raw not in s.scalar(select(AccessToken)).token_hash


def test_eval_token_contract(client):
    r = client.post("/api/eval/token", json={"diet": "veg", "allergens": ["peanuts"], "city": "Hyderabad", "budget": 500})
    assert r.status_code == 200 and list(r.json()) == ["token"]
    me = client.get("/api/me", headers={"Authorization": f"Bearer {r.json()['token']}"}).json()
    assert (me["diet"], me["allergens"], me["city"], me["default_budget"]) == ("veg", ["peanuts"], "Hyderabad", 500)
    r2 = client.post("/api/eval/token", json={"diet": "veg", "allergens": [], "city": "Hyderabad", "budget": 500})
    assert r2.json()["token"] != r.json()["token"]


def test_validation_and_expiry(client, customer):
    assert client.post("/api/eval/token", json={"diet": "keto"}).status_code == 422
    assert client.get("/api/me").status_code == 401
    assert client.get("/api/me", headers={"Authorization": "Bearer nonsense"}).status_code == 401
    c = customer()
    clock.freeze(NOON + timedelta(hours=25))
    assert c.get("/api/me").status_code == 401


def test_preferences_and_addresses(customer):
    c = customer()
    r = c.put("/api/me/preferences", json={"diet": "jain", "allergens": ["groundnut", "Kaju"], "default_budget": 400})
    assert r.json()["diet"] == "jain" and r.json()["allergens"] == ["peanuts", "tree_nuts"] and r.json()["default_budget"] == 400
    assert c.put("/api/me/preferences", json={"default_budget": None}).json()["default_budget"] is None
    a = c.post("/api/me/addresses", json={"label": "Work", "line1": "5 Tech Road", "city": "Mumbai", "is_default": True})
    assert a.status_code == 201
    me = c.get("/api/me").json()
    assert me["city"] == "Mumbai" and [x["label"] for x in me["addresses"] if x["is_default"]] == ["Work"]
    assert code(c.delete(f"/api/me/addresses/{a.json()['id']}")) == "DEFAULT_ADDRESS"


def test_cannot_touch_another_users_address(customer):
    a, b = customer(), customer()
    addr = a.get("/api/me").json()["addresses"][0]["id"]
    assert b.post(f"/api/me/addresses/{addr}/default").status_code == 404


def test_rate_limit(client, monkeypatch):
    from app.api.deps import limiter
    from app.config import get_settings
    limiter.reset()
    monkeypatch.setattr(get_settings(), "auth_rate_limit_per_minute", 3)
    codes = [client.post("/api/auth/login", json={"email": "a@example.com", "password": "x"}).status_code for _ in range(5)]
    limiter.reset()
    assert codes == [401, 401, 401, 429, 429]


def test_forwarded_header_cannot_dodge_the_limit(client, monkeypatch):
    from app.api.deps import limiter
    from app.config import get_settings
    limiter.reset()
    monkeypatch.setattr(get_settings(), "auth_rate_limit_per_minute", 2)
    codes = [client.post("/api/auth/login", json={"email": "a@example.com", "password": "x"}, headers={"X-Forwarded-For": f"9.9.9.{n}"}).status_code for n in range(3)]
    limiter.reset()
    assert codes[-1] == 429


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/health/ready").status_code == 200


def test_session_is_committed_before_the_response_is_sent(world, client):
    """A fast client must be able to use its new token at once, so the commit cannot wait until after the response."""
    from sqlalchemy import event
    from app.db import get_engine
    order = []
    mark = lambda _conn: order.append("commit")  # noqa: E731
    app = client.app

    async def watch(scope, receive, send):
        async def spy(message):
            if message["type"] == "http.response.start":
                order.append("response")
            await send(message)
        await app(scope, receive, spy)

    from fastapi.testclient import TestClient
    event.listen(get_engine(), "commit", mark)
    try:
        r = TestClient(watch).post("/api/auth/register", json={"email": "fast@example.com", "password": "longpass99", "full_name": "F", "city": "Hyderabad"})
    finally:
        event.remove(get_engine(), "commit", mark)
    assert r.status_code == 201 and order.index("commit") < order.index("response")


def test_eval_token_accepts_the_published_example(client):
    body = {"id": "evaluation-user-001", "diet": "veg", "allergens": [], "city": "Hyderabad", "budget": 500}
    a, b = (client.post("/api/eval/token", json=body) for _ in range(2))
    assert a.status_code == b.status_code == 200 and list(a.json()) == ["token"]
    ids = {client.get("/api/me", headers={"Authorization": f"Bearer {r.json()['token']}"}).json()["id"] for r in (a, b)}
    assert len(ids) == 2 and "evaluation-user-001" not in ids  # a fresh user each time, never a shared one


def test_edit_address_moves_the_delivery_point(client, customer):
    c, other = customer(), customer()
    a = c.get("/api/me").json()["addresses"][0]
    assert a["precision"] == "city"
    me = c.put(f"/api/me/addresses/{a['id']}", json={"label": "Home", "line1": "Flat 4", "area": "koramangala", "city": "bangalore"}).json()
    assert me["city"] == "Bengaluru" and (me["addresses"][0]["label"], me["addresses"][0]["precision"], me["addresses"][0]["is_default"]) == ("Home", "area", True)
    exact = c.put(f"/api/me/addresses/{a['id']}", json={"label": "Home", "line1": "Flat 4", "area": "Koramangala", "city": "Bengaluru", "latitude": 12.93, "longitude": 77.62}).json()
    assert exact["addresses"][0]["precision"] == "exact"
    assert other.put(f"/api/me/addresses/{a['id']}", json={"line1": "Mine now", "city": "Pune"}).status_code == 404


def test_areas_and_locate(client):
    assert client.get("/api/areas?q=kora").json() == [{"city": "Bengaluru", "area": "Koramangala"}]
    assert {x["city"] for x in client.get("/api/areas?q=&city=Pune").json()} == {"Pune"}
    here = client.post("/api/locate", json={"latitude": 17.4401, "longitude": 78.3489}).json()
    assert (here["served"], here["city"], here["area"]) == (True, "Hyderabad", "Gachibowli")
    assert client.post("/api/locate", json={"latitude": 51.5, "longitude": -0.12}).json()["served"] is False
