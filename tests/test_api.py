import fakeredis
import pytest
from fastapi.testclient import TestClient
from redis.exceptions import ConnectionError
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api import flag_routes
from app.database.base import Base
from app.database.session import get_db
from app.main import app
from app.models.user_group_membership import UserGroupMembership
from app.services import evaluation_engine
from app.services.rollout_service import is_user_in_rollout


@pytest.fixture
def api(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine)
    cache = fakeredis.FakeRedis(server=fakeredis.FakeServer(), decode_responses=True)
    monkeypatch.setattr(evaluation_engine, "redis_client", cache)
    monkeypatch.setattr(flag_routes, "redis_client", cache)

    def test_db():
        with sessions() as db:
            yield db

    monkeypatch.setitem(app.dependency_overrides, get_db, test_db)
    try:
        with TestClient(app) as client:
            yield client, sessions, cache
    finally:
        cache.close()
        engine.dispose()


def create_environment(client, name="production"):
    response = client.post("/environments", json={"name": name, "description": ""})
    assert response.status_code == 201
    return response.json()["id"]


def create_flag(client, environment_id, key="dark_mode"):
    response = client.post("/flags", json={
        "environment_id": environment_id, "key": key, "type": "boolean", "enabled": True,
    })
    assert response.status_code == 201
    return response.json()["id"]


def create_rule(client, flag_id, attribute, value):
    response = client.post("/targeting-rules", json={
        "flag_id": flag_id, "attribute": attribute, "operator": "=", "value": value,
    })
    assert response.status_code == 201
    return response.json()["id"]


def evaluate(client, context=None, *, environment="production", key="dark_mode"):
    response = client.post("/evaluate", json={
        "environment_name": environment, "flag_key": key, "user_context": context,
    })
    assert response.status_code == 200
    return response.json()


@pytest.mark.parametrize(("attribute", "value", "context"), [
    ("user_id", "42", {"user_id": 42}),
    ("group_name", "vip", {"groups": ["vip"]}),
    ("country", "India", {"country": "India"}),
])
def test_targeting_takes_precedence_over_rollout(api, attribute, value, context):
    client, _, _ = api
    flag_id = create_flag(client, create_environment(client))
    create_rule(client, flag_id, "rollout_percentage", "0")
    create_rule(client, flag_id, attribute, value)

    assert evaluate(client, context)["enabled"] is True
    assert evaluate(client, {"user_id": "unmatched"})["enabled"] is False
    assert evaluate(client)["enabled"] is False


def test_full_rollout_requires_user_id_and_respects_disabled_flag(api):
    client, _, _ = api
    flag_id = create_flag(client, create_environment(client))
    create_rule(client, flag_id, "rollout_percentage", "100")

    assert evaluate(client)["enabled"] is False
    assert evaluate(client, {"user_id": 42})["enabled"] is True

    create_rule(client, flag_id, "user_id", "42")
    assert client.put(f"/flags/{flag_id}", json={"enabled": False}).status_code == 200
    assert evaluate(client, {"user_id": 42})["enabled"] is False


def test_cached_flag_reevaluates_context_without_sql(api):
    client, sessions, cache = api
    flag_id = create_flag(client, create_environment(client))
    create_rule(client, flag_id, "country", "India")
    create_rule(client, flag_id, "group_name", "vip")
    with sessions.begin() as db:
        db.add(UserGroupMembership(user_id="member", group_name="vip"))

    assert evaluate(client, {"user_id": "42", "country": "India"})["enabled"] is True
    assert cache.get("production:dark_mode") is not None
    assert list(cache.scan_iter("production:dark_mode:*")) == []
    queries = []

    def record_query(conn, cursor, statement, parameters, context, executemany):
        queries.append(statement)

    with sessions() as db:
        engine = db.get_bind()
    event.listen(engine, "before_cursor_execute", record_query)
    try:
        assert evaluate(client, {"user_id": "42", "country": "Japan"})["enabled"] is False
        assert evaluate(client, {"user_id": "member"})["enabled"] is True
        assert evaluate(client, {"user_id": "another", "groups": ["vip"]})["enabled"] is True
    finally:
        event.remove(engine, "before_cursor_execute", record_query)
    assert queries == []


def test_rule_changes_invalidate_snapshot(api):
    client, _, cache = api
    flag_id = create_flag(client, create_environment(client))
    assert evaluate(client, {"user_id": "42"})["enabled"] is True

    rule_id = create_rule(client, flag_id, "user_id", "99")
    assert cache.get("production:dark_mode") is None
    assert evaluate(client, {"user_id": "42"})["enabled"] is False

    response = client.put(f"/targeting-rules/{rule_id}", json={
        "attribute": "user_id", "operator": "=", "value": "42",
    })
    assert response.status_code == 200
    assert cache.get("production:dark_mode") is None
    assert evaluate(client, {"user_id": "42"})["enabled"] is True

    assert client.delete(f"/targeting-rules/{rule_id}").status_code == 200
    assert cache.get("production:dark_mode") is None
    assert evaluate(client)["enabled"] is True


def test_flag_rename_update_and_delete_invalidate_snapshot(api):
    client, _, cache = api
    flag_id = create_flag(client, create_environment(client))
    assert evaluate(client)["enabled"] is True

    response = client.put(f"/flags/{flag_id}", json={
        "key": "new_key", "enabled": False, "default_value": "off",
    })
    assert response.status_code == 200
    assert cache.get("production:dark_mode") is None
    assert evaluate(client)["success"] is False
    result = evaluate(client, key="new_key")
    assert result["enabled"] is False
    assert result["value"] == "off"
    assert cache.get("production:new_key") is not None

    assert client.delete(f"/flags/{flag_id}").status_code == 200
    assert cache.get("production:new_key") is None
    assert evaluate(client, key="new_key")["success"] is False


def test_flag_create_invalidates_existing_snapshot(api):
    client, _, cache = api
    environment_id = create_environment(client)
    cache.set("production:dark_mode", "{}")

    create_flag(client, environment_id)

    assert cache.get("production:dark_mode") is None
    assert evaluate(client)["enabled"] is True


def test_invalidation_prevents_an_in_flight_cache_fill_from_restoring_stale_data(api, monkeypatch):
    client, _, cache = api
    flag_id = create_flag(client, create_environment(client))
    load = evaluation_engine._load_flag_snapshot

    def load_before_update(db, flag_key, environment_name):
        snapshot = load(db, flag_key, environment_name)
        assert client.put(f"/flags/{flag_id}", json={"enabled": False}).status_code == 200
        return snapshot

    with monkeypatch.context() as patch:
        patch.setattr(evaluation_engine, "_load_flag_snapshot", load_before_update)
        assert evaluate(client)["enabled"] is True

    assert cache.get("production:dark_mode") is None
    assert evaluate(client)["enabled"] is False


def test_environment_rename_and_delete_invalidate_snapshots(api):
    client, _, cache = api
    environment_id = create_environment(client)
    flag_id = create_flag(client, environment_id)
    create_rule(client, flag_id, "country", "India")
    assert client.put(f"/flags/{flag_id}", json={"default_value": "on"}).status_code == 200
    create_flag(client, environment_id, "another")
    create_flag(client, create_environment(client, "staging"))
    assert evaluate(client)["success"] is True
    assert evaluate(client, key="another")["success"] is True
    assert evaluate(client, environment="staging")["success"] is True

    response = client.put(f"/environments/{environment_id}", json={
        "name": "renamed", "description": "",
    })
    assert response.status_code == 200
    assert cache.get("production:dark_mode") is None
    assert cache.get("production:another") is None
    assert evaluate(client)["success"] is False
    assert evaluate(client, environment="renamed")["success"] is True
    assert evaluate(client, environment="renamed", key="another")["success"] is True

    assert client.delete(f"/environments/{environment_id}").status_code == 200
    assert cache.get("renamed:dark_mode") is None
    assert cache.get("renamed:another") is None
    assert evaluate(client, environment="renamed")["success"] is False
    assert cache.get("staging:dark_mode") is not None


def test_redis_connection_errors_are_logged_and_evaluation_falls_back(api, caplog):
    client, _, cache = api
    flag_id = create_flag(client, create_environment(client))
    cache.connection_pool.connection_kwargs["server"].connected = False

    assert evaluate(client)["enabled"] is True
    assert client.put(f"/flags/{flag_id}", json={"enabled": False}).status_code == 200
    assert evaluate(client)["enabled"] is False
    assert any(
        record.exc_info and isinstance(record.exc_info[1], ConnectionError)
        for record in caplog.records
    )


def test_redis_has_short_socket_timeouts():
    settings = evaluation_engine.redis_client.connection_pool.connection_kwargs
    assert 0 < settings["socket_timeout"] <= 1
    assert 0 < settings["socket_connect_timeout"] <= 1


def test_rollout_buckets_are_stable_and_expand_monotonically():
    users = [str(number) for number in range(10_000)]
    included_at_25 = {user for user in users if is_user_in_rollout(user, "dark_mode", 25)}
    included_at_50 = {user for user in users if is_user_in_rollout(user, "dark_mode", 50)}
    assert 2300 <= len(included_at_25) <= 2700
    assert included_at_25 < included_at_50
