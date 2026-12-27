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
from app.models.flag import Flag
from app.models.flag_version import FlagVersion
from app.models.targeting_rule import TargetingRule
from app.services import auth_rate_limit, evaluation_engine
from app.services.rollout_service import is_user_in_rollout


@pytest.fixture
def api(monkeypatch):
    configure_auth(monkeypatch)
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
    monkeypatch.setattr(auth_rate_limit, "redis_client", cache)

    def test_db():
        with sessions() as db:
            yield db

    monkeypatch.setitem(app.dependency_overrides, get_db, test_db)
    try:
        with TestClient(app) as client:
            assert register(client, "phase-tests@example.com").status_code == 201
            client.headers.update(bearer(login(client, "phase-tests@example.com")))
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
    }, headers={"X-API-Key": EVALUATION_KEY})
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
        assert evaluate(client, {"user_id": "member"})["enabled"] is False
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


@pytest.mark.parametrize("value", ["abc", "-1", "101", "10.5", 10.5, True, None])
def test_invalid_rollout_percentage_is_rejected_on_create_and_update(api, value):
    client, _, _ = api
    flag_id = create_flag(client, create_environment(client))
    payload = {"attribute": "rollout_percentage", "operator": "=", "value": value}

    assert client.post("/targeting-rules", json={**payload, "flag_id": flag_id}).status_code == 422
    rule_id = create_rule(client, flag_id, "country", "India")
    assert client.put(f"/targeting-rules/{rule_id}", json=payload).status_code == 422
    assert evaluate(client, {"country": "India"})["enabled"] is True


def test_one_rollout_rule_per_flag(api):
    client, _, _ = api
    environment_id = create_environment(client)
    flag_id = create_flag(client, environment_id)
    payload = {"attribute": "rollout_percentage", "operator": "equals", "value": 100}
    response = client.post("/targeting-rules", json={**payload, "flag_id": flag_id})
    assert response.status_code == 201
    rollout_id = response.json()["id"]
    assert client.put(f"/targeting-rules/{rollout_id}", json=payload).status_code == 200
    payload["value"] = "0"
    assert client.post("/targeting-rules", json={**payload, "flag_id": flag_id}).status_code == 409

    other_id = create_rule(client, flag_id, "country", "India")
    assert client.put(f"/targeting-rules/{other_id}", json=payload).status_code == 409
    assert evaluate(client, {"user_id": 42})["enabled"] is True

    second_flag_id = create_flag(client, environment_id, "second")
    assert client.post("/targeting-rules", json={**payload, "flag_id": second_flag_id}).status_code == 201


def test_unknown_operator_is_rejected_on_create_and_update(api):
    client, _, _ = api
    flag_id = create_flag(client, create_environment(client))
    payload = {"attribute": "country", "operator": "banana", "value": "India"}

    assert client.post("/targeting-rules", json={**payload, "flag_id": flag_id}).status_code == 422
    rule_id = create_rule(client, flag_id, "country", "India")
    assert client.put(f"/targeting-rules/{rule_id}", json=payload).status_code == 422


@pytest.mark.parametrize(("attribute", "operator", "value"), [
    ("rollout_percentage", "=", "abc"),
    ("country", "banana", "India"),
])
def test_invalid_rules_already_in_the_database_do_not_enable_flags(api, attribute, operator, value):
    client, sessions, _ = api
    flag_id = create_flag(client, create_environment(client))
    with sessions.begin() as db:
        db.add(TargetingRule(flag_id=flag_id, attribute=attribute, operator=operator, value=value))

    result = evaluate(client, {"user_id": 42, "country": "India"})
    assert result["success"] is True
    assert result["enabled"] is False


def test_duplicate_flag_keys_return_conflict_within_an_environment(api):
    client, _, _ = api
    environment_id = create_environment(client)
    create_flag(client, environment_id)
    assert client.post("/flags", json={
        "environment_id": environment_id, "key": "dark_mode", "type": "boolean",
    }).status_code == 409

    second_flag_id = create_flag(client, environment_id, "second")
    assert client.put(f"/flags/{second_flag_id}", json={"key": "dark_mode"}).status_code == 409
    assert evaluate(client, key="second")["success"] is True
    create_flag(client, create_environment(client, "staging"))


def test_duplicate_environment_names_return_conflict(api):
    client, _, _ = api
    create_environment(client)
    payload = {"name": "production", "description": ""}
    assert client.post("/environments", json=payload).status_code == 409

    environment_id = create_environment(client, "staging")
    flag_id = create_flag(client, environment_id)
    assert evaluate(client, environment="staging")["success"] is True
    assert client.put(f"/environments/{environment_id}", json=payload).status_code == 409
    assert client.get(f"/flags/{flag_id}").status_code == 200
    assert evaluate(client, environment="staging")["success"] is True


@pytest.mark.parametrize("field", ["enabled", "key", "type"])
def test_flag_update_rejects_explicit_nulls(api, field):
    client, _, _ = api
    flag_id = create_flag(client, create_environment(client))

    assert client.put(f"/flags/{flag_id}", json={field: None}).status_code == 422
    assert client.put(f"/flags/{flag_id}", json={"description": None}).status_code == 200


@pytest.mark.parametrize("name", ["", "  ", "has:delimiter"])
def test_environment_names_and_flag_keys_reject_blank_values_and_colons(api, name):
    client, _, _ = api
    environment_id = create_environment(client)
    flag_id = create_flag(client, environment_id)
    env_payload = {"name": name, "description": ""}
    flag_payload = {"key": name, "environment_id": environment_id, "type": "boolean"}

    assert client.post("/environments", json=env_payload).status_code == 422
    assert client.put(f"/environments/{environment_id}", json=env_payload).status_code == 422
    assert client.post("/flags", json=flag_payload).status_code == 422
    assert client.put(f"/flags/{flag_id}", json={"key": name}).status_code == 422


def test_versions_capture_flag_fields_and_rule_mutations(api):
    client, _, _ = api
    flag_id = create_flag(client, create_environment(client))
    rule_id = create_rule(client, flag_id, "country", "India")
    assert client.put(f"/flags/{flag_id}", json={"default_value": "blue"}).status_code == 200
    assert client.put(f"/targeting-rules/{rule_id}", json={
        "attribute": "country", "operator": "=", "value": "Japan",
    }).status_code == 200
    assert client.delete(f"/targeting-rules/{rule_id}").status_code == 200

    versions = client.get(f"/flags/{flag_id}/versions").json()
    assert [version["version"] for version in versions] == [5, 4, 3, 2, 1]
    assert versions[0]["snapshot"]["targeting_rules"] == []
    assert versions[1]["snapshot"]["targeting_rules"][0]["value"] == "Japan"
    assert versions[2]["snapshot"]["targeting_rules"][0]["value"] == "India"
    assert versions[2]["snapshot"]["enabled"] is True
    assert versions[2]["snapshot"]["default_value"] == "blue"
    assert versions[2]["old_value"] is None
    assert versions[2]["new_value"] == "blue"
    assert versions[-1]["snapshot"]["targeting_rules"] == []


def test_legacy_versions_remain_readable_and_first_edit_records_a_baseline(api):
    client, sessions, _ = api
    environment_id = create_environment(client)
    with sessions.begin() as db:
        flag = Flag(environment_id=environment_id, key="dark_mode", type="boolean", default_value="old")
        db.add(flag)
        db.flush()
        flag_id = flag.id
        db.add(FlagVersion(
            flag_id=flag_id, version=1, old_value="true", new_value="false", changed_by="system",
        ))

    assert client.post(f"/flags/{flag_id}/rollback/1").status_code == 409
    assert client.put(f"/flags/{flag_id}", json={"default_value": "new"}).status_code == 200
    versions = client.get(f"/flags/{flag_id}/versions").json()
    assert [version["version"] for version in versions] == [3, 2, 1]
    assert versions[-1]["old_value"] == "true"
    assert versions[-1]["snapshot"] is None
    assert versions[1]["snapshot"]["default_value"] == "old"
    assert client.post(f"/flags/{flag_id}/rollback/2").json()["default_value"] == "old"


def test_rollback_restores_flag_and_rules_audits_and_clears_cache(api):
    client, _, cache = api
    flag_id = create_flag(client, create_environment(client))
    rule_id = create_rule(client, flag_id, "rollout_percentage", "100")
    assert client.put(f"/flags/{flag_id}", json={"default_value": "original"}).status_code == 200
    assert client.put(f"/flags/{flag_id}", json={
        "key": "renamed", "enabled": False, "default_value": "changed", "description": "new",
    }).status_code == 200
    assert client.delete(f"/targeting-rules/{rule_id}").status_code == 200
    create_rule(client, flag_id, "rollout_percentage", "0")
    assert evaluate(client, {"user_id": "42"}, key="renamed")["enabled"] is False

    response = client.post(f"/flags/{flag_id}/rollback/3")

    assert response.status_code == 200
    assert response.json()["key"] == "dark_mode"
    assert response.json()["description"] is None
    assert cache.get("production:renamed") is None
    assert cache.get("production:dark_mode") is None
    assert evaluate(client, {"user_id": "42"}, key="renamed")["success"] is False
    result = evaluate(client, {"user_id": "42"})
    assert result["enabled"] is True
    assert result["value"] == "original"
    assert client.get(f"/targeting-rules/{rule_id}").json()["value"] == "100"
    versions = client.get(f"/flags/{flag_id}/versions").json()
    assert versions[0]["version"] == 7
    assert versions[0]["snapshot"]["targeting_rules"][0]["value"] == "100"
    log = next(log for log in client.get("/audit-logs").json() if log["action"] == "ROLLBACK")
    assert log["flag_id"] == flag_id
    assert log["previous_state"]["key"] == "renamed"
    assert log["new_state"]["key"] == "dark_mode"


def test_rollback_conflict_does_not_change_flag_rules_or_history(api):
    client, _, _ = api
    environment_id = create_environment(client)
    flag_id = create_flag(client, environment_id)
    assert client.put(f"/flags/{flag_id}", json={"key": "renamed"}).status_code == 200
    rule_id = create_rule(client, flag_id, "country", "India")
    create_flag(client, environment_id)

    assert client.post(f"/flags/{flag_id}/rollback/1").status_code == 409
    assert client.post(f"/flags/{flag_id}/rollback/50").status_code == 404
    assert client.get(f"/flags/{flag_id}").json()["key"] == "renamed"
    assert client.get(f"/targeting-rules/{rule_id}").status_code == 200
    assert len(client.get(f"/flags/{flag_id}/versions").json()) == 3
    assert all(log["action"] != "ROLLBACK" for log in client.get("/audit-logs").json())


def test_environment_changes_and_cascaded_flags_are_audited(api):
    client, _, _ = api
    environment_id = create_environment(client)
    flag_id = create_flag(client, environment_id)
    create_rule(client, flag_id, "country", "India")
    assert client.put(f"/environments/{environment_id}", json={
        "name": "renamed", "description": "changed",
    }).status_code == 200
    assert client.delete(f"/environments/{environment_id}").status_code == 200

    logs = {log["action"]: log for log in client.get("/audit-logs").json()}
    assert logs["ENVIRONMENT_CREATE"]["new_state"]["name"] == "production"
    assert logs["ENVIRONMENT_UPDATE"]["previous_state"]["name"] == "production"
    assert logs["ENVIRONMENT_UPDATE"]["new_state"]["name"] == "renamed"
    assert logs["ENVIRONMENT_DELETE"]["previous_state"]["name"] == "renamed"
    assert logs["DELETE"]["environment_id"] == environment_id
    assert logs["DELETE"]["flag_id"] == flag_id
    assert logs["DELETE"]["previous_state"]["targeting_rules"][0]["value"] == "India"


def test_evaluation_analytics_are_scoped_to_environment(api):
    from datetime import datetime, timezone

    client, _, cache = api
    production_id = create_environment(client)
    staging_id = create_environment(client, "staging")
    production_flag = create_flag(client, production_id)
    staging_flag = create_flag(client, staging_id)
    assert evaluate(client)["success"] is True
    assert evaluate(client, environment="staging")["success"] is True
    assert evaluate(client, environment="staging")["success"] is True
    now = datetime.now(timezone.utc)
    cache.set(f"eval_analytics:dark_mode:{now.date()}:{now.hour}", "50")

    records = client.get("/evaluation-analytics").json()
    assert len(records) == 2
    assert {record["environment_name"]: (
        record["environment_id"], record["flag_id"], record["evaluation_count"],
    ) for record in records} == {
        "production": (production_id, production_flag, 1),
        "staging": (staging_id, staging_flag, 2),
    }


REGISTRATION_KEY = "test-registration-key"
EVALUATION_KEY = "test-evaluation-key"
JWT_SECRET = "test-secret-for-signing-tokens-only"


def configure_auth(monkeypatch):
    monkeypatch.setenv("REGISTRATION_KEY", REGISTRATION_KEY)
    monkeypatch.setenv("EVALUATION_API_KEY", EVALUATION_KEY)
    monkeypatch.setenv("JWT_SECRET", JWT_SECRET)


def register(client, email, password="correct horse battery staple"):
    return client.post(
        "/auth/register",
        headers={"X-Registration-Key": REGISTRATION_KEY},
        json={"name": "Test Operator", "email": email, "password": password},
    )


def login(client, email, password="correct horse battery staple"):
    return client.post("/auth/login", json={"email": email, "password": password})


def bearer(response):
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_empty_login_and_anonymous_admin_requests_are_rejected(api, monkeypatch):
    client, _, _ = api
    configure_auth(monkeypatch)
    environment_id = create_environment(client)
    with TestClient(app) as anonymous:
        assert anonymous.post("/auth/login", json={}).status_code == 422
        assert anonymous.post("/auth/register", json={
            "name": "Operator", "email": "uninvited@example.com", "password": "some passphrase",
        }).status_code == 401
        for path in (
            "/flags", "/targeting-rules", "/environments", "/audit-logs",
            "/evaluation-analytics", "/notifications/preferences", "/auth/me",
        ):
            assert anonymous.get(path).status_code == 401
        assert anonymous.delete(f"/environments/{environment_id}").status_code == 401
        assert anonymous.post("/flags/1/rollback/1").status_code == 401
        assert anonymous.put("/auth/change-password", json={}).status_code == 401
    assert client.get(f"/environments/{environment_id}").status_code == 200


def test_account_persists_and_password_change_rotates_access(api, monkeypatch):
    _, sessions, _ = api
    configure_auth(monkeypatch)
    with TestClient(app) as client:
        email = "operator@example.com"
        original = "original strong password"
        replacement = "replacement strong password"
        assert register(client, email, original).status_code == 201
        assert register(client, "Operator@EXAMPLE.COM", original).status_code == 409
        assert login(client, email, "wrong").status_code == 401
        original_headers = bearer(login(client, "Operator@EXAMPLE.COM", original))
        assert client.get("/auth/me", headers=original_headers).json()["email"] == email

        from sqlalchemy import text
        with sessions() as db:
            stored = db.execute(text("SELECT password_hash FROM users WHERE email = :email"), {"email": email}).scalar_one()
        assert stored.startswith("$argon2id$")
        assert original not in stored

        assert client.put("/auth/change-password", headers=original_headers, json={
            "current_password": "wrong", "new_password": replacement,
        }).status_code == 400
        changed = client.put("/auth/change-password", headers=original_headers, json={
            "current_password": original, "new_password": replacement,
        })
        replacement_headers = bearer(changed)
        assert client.get("/flags", headers=original_headers).status_code == 401
        assert client.get("/flags", headers=replacement_headers).status_code == 200
        assert login(client, email, original).status_code == 401
        assert login(client, email, replacement).status_code == 200


def test_logout_revokes_only_the_current_session(api):
    client, _, _ = api
    email = "phase-tests@example.com"
    current = bearer(login(client, email))
    other = bearer(login(client, email))
    assert current != other
    assert client.get("/flags", headers=current).headers["Cache-Control"] == "no-store"

    response = client.post("/auth/logout", headers=current)
    assert response.status_code == 204
    assert client.get("/auth/me", headers=current).status_code == 401
    assert client.get("/flags", headers=current).status_code == 401
    assert client.get("/flags", headers=other).status_code == 200


def test_admin_operations_require_bearer_and_api_keys_have_distinct_schemes(api):
    import re

    client, _, _ = api
    spec = client.get("/openapi.json").json()
    prefixes = ("/flags", "/targeting-rules", "/environments", "/audit-logs",
                "/evaluation-analytics", "/notifications", "/evaluate/test")
    admin_auth = {"/auth/me", "/auth/change-password", "/auth/logout"}
    with TestClient(app) as anonymous:
        for path, operations in spec["paths"].items():
            if not path.startswith(prefixes) and path not in admin_auth:
                continue
            for method, operation in operations.items():
                assert operation["security"] == [{"HTTPBearer": []}], (method, path)
                endpoint = re.sub(r"\{[^}]+\}", "1", path)
                response = anonymous.request(
                    method.upper(), endpoint,
                    json={} if method in {"post", "put"} else None,
                    headers={"X-API-Key": EVALUATION_KEY, "X-Registration-Key": REGISTRATION_KEY},
                )
                assert response.status_code == 401, (method, path)
    assert spec["paths"]["/evaluate"]["post"]["security"] == [{"EvaluationKey": []}]
    assert spec["paths"]["/auth/register"]["post"]["security"] == [{"RegistrationKey": []}]
    assert spec["components"]["securitySchemes"]["EvaluationKey"]["name"] == "X-API-Key"
    assert spec["components"]["securitySchemes"]["RegistrationKey"]["name"] == "X-Registration-Key"


def test_browser_cors_preflight_allows_configured_origins(api):
    from app.main import cors_origins

    client, _, _ = api
    assert cors_origins
    headers = {
        "Origin": cors_origins[0],
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type,x-registration-key",
    }
    approved = client.options("/auth/register", headers=headers)
    assert approved.status_code == 200
    assert approved.headers["Access-Control-Allow-Origin"] == headers["Origin"]
    outside = client.options("/auth/register", headers={**headers, "Origin": "https://unlisted.example.invalid"})
    assert outside.status_code == 400
    assert "Access-Control-Allow-Origin" not in outside.headers


def test_evaluation_requires_its_own_api_key(api):
    client, _, _ = api
    create_flag(client, create_environment(client))
    payload = {"environment_name": "production", "flag_key": "dark_mode"}
    assert client.post("/evaluate", json=payload).status_code == 401
    with TestClient(app) as anonymous:
        assert anonymous.post("/evaluate", json=payload).status_code == 401
        assert anonymous.post("/evaluate", json=payload, headers={"X-API-Key": "wrong"}).status_code == 401
        result = anonymous.post("/evaluate", json=payload, headers={"X-API-Key": EVALUATION_KEY})
        assert result.status_code == 200
        assert result.json()["enabled"] is True


def test_expired_access_tokens_are_rejected(api, monkeypatch):
    from datetime import timedelta

    from app.services import auth

    client, _, _ = api
    monkeypatch.setattr(auth, "_TOKEN_LIFETIME", timedelta(seconds=-1))
    expired = bearer(login(client, "phase-tests@example.com"))
    assert client.get("/flags", headers=expired).status_code == 401


def test_account_preferences_and_mutation_actors_are_per_user(api):
    client, _, _ = api
    first_actor = "phase-tests@example.com"
    second_actor = "second@example.com"
    with TestClient(app) as second:
        assert register(second, second_actor).status_code == 201
        second.headers.update(bearer(login(second, second_actor)))
        assert client.put("/notifications/preferences", json={"flag_changes": False}).json() == {"flag_changes": False}
        assert second.get("/notifications/preferences").json() == {"flag_changes": True}
        assert second.put("/notifications/preferences", json={"flag_changes": True}).status_code == 200
        assert client.get("/notifications/preferences").json() == {"flag_changes": False}

        env_id = create_environment(client)
        flag_id = create_flag(client, env_id)
        create_rule(second, flag_id, "country", "India")
        assert second.post(f"/flags/{flag_id}/rollback/1").status_code == 200

        versions = client.get(f"/flags/{flag_id}/versions").json()
        assert [version["changed_by"] for version in versions] == [second_actor, second_actor, first_actor]
        assert second.delete(f"/environments/{env_id}").status_code == 200
        logs = {log["action"]: log["actor"] for log in client.get("/audit-logs").json()}
        assert logs == {
            "ENVIRONMENT_CREATE": first_actor,
            "CREATE": first_actor,
            "TARGETING_RULE_CREATE": second_actor,
            "ROLLBACK": second_actor,
            "DELETE": second_actor,
            "ENVIRONMENT_DELETE": second_actor,
        }


@pytest.mark.parametrize("path", ["/auth/login", "/auth/register"])
def test_auth_failure_limit_returns_429_and_resets(api, monkeypatch, path):
    client, _, _ = api
    monkeypatch.setattr(auth_rate_limit, "time", lambda: 1200)
    credentials = {"email": "phase-tests@example.com", "password": "wrong password"}
    if path == "/auth/register":
        credentials["name"] = "Operator"
    for _ in range(auth_rate_limit.ATTEMPT_LIMIT):
        assert client.post(path, json=credentials).status_code == 401

    response = client.post(path, json=credentials)
    assert response.status_code == 429
    assert int(response.headers["Retry-After"]) > 0

    monkeypatch.setattr(auth_rate_limit, "time", lambda: 1260)
    assert client.post(path, json=credentials).status_code == 401


def test_sample_evaluation_requires_jwt_and_skips_analytics(api):
    client, _, _ = api
    flag_id = create_flag(client, create_environment(client))
    create_rule(client, flag_id, "country", "India")
    payload = {"environment_name": "production", "flag_key": "dark_mode",
               "user_context": {"country": "India"}}
    with TestClient(app) as anonymous:
        assert anonymous.post("/evaluate/test", json=payload,
                              headers={"X-API-Key": EVALUATION_KEY}).status_code == 401
    result = client.post("/evaluate/test", json=payload)
    assert result.status_code == 200
    assert result.json()["enabled"] is True
    assert client.get("/evaluation-analytics").json() == []
    assert result.json() == evaluate(client, {"country": "India"})
    assert client.get("/evaluation-analytics").json()[0]["evaluation_count"] == 1


@pytest.mark.parametrize("flag_type", ["percentage", "string", "Boolean"])
def test_flags_reject_non_boolean_types(api, flag_type):
    client, _, _ = api
    environment_id = create_environment(client)
    assert client.post("/flags", json={
        "environment_id": environment_id, "key": "other", "type": flag_type,
    }).status_code == 422
    flag_id = create_flag(client, environment_id)
    assert client.put(f"/flags/{flag_id}", json={"type": flag_type}).status_code == 422
    assert client.get(f"/flags/{flag_id}").json()["type"] == "boolean"
