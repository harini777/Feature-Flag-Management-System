import json
import logging

from redis.exceptions import RedisError, WatchError
from sqlalchemy.orm import Session

from app.cache.redis_client import redis_client
from app.models.environment import Environment
from app.models.flag import Flag
from app.models.targeting_rule import TargetingRule
from app.models.user_group_membership import UserGroupMembership
from app.services.rollout_service import is_user_in_rollout, parse_rollout_percentage


logger = logging.getLogger(__name__)
CACHE_TTL = 60


def _cache_key(environment_name: str, flag_key: str) -> str:
    # Escape the delimiter in names and keys already stored in the database.
    return ":".join(
        part.replace("%", "%25").replace(":", "%3A")
        for part in (environment_name, flag_key)
    )


def invalidate_flag_cache(environment_name: str | None, *flag_keys: str):
    if environment_name is None or not flag_keys:
        return

    keys = [_cache_key(environment_name, key) for key in flag_keys]
    try:
        with redis_client.pipeline() as transaction:
            # Mark keys as modified even when absent, so in-flight fills abort.
            transaction.mset(dict.fromkeys(keys, ""))
            transaction.delete(*keys)
            transaction.execute()
    except RedisError:
        logger.warning("Could not invalidate flag evaluation cache", exc_info=True)


def _match_operator(
    attribute_value: str,
    operator: str,
    rule_value: str
) -> bool:
    """
    Evaluate a single targeting-rule condition.

    Supported operators (stored in DB by the backend):
        =  / equals          – exact match
        != / not_equals      – not equal
        contains             – substring
        starts_with          – prefix
        ends_with            – suffix
        in                   – comma-separated whitelist
        not_in               – comma-separated blacklist
    """
    op = operator.strip().lower()

    # Normalise aliases produced by the frontend
    if op == "equals":
        op = "="
    elif op == "not_equals":
        op = "!="

    if op in ("=", "=="):
        return attribute_value == rule_value
    elif op == "!=":
        return attribute_value != rule_value
    elif op == "contains":
        return rule_value in attribute_value
    elif op == "starts_with":
        return attribute_value.startswith(rule_value)
    elif op == "ends_with":
        return attribute_value.endswith(rule_value)
    elif op == "in":
        return attribute_value in [v.strip() for v in rule_value.split(",")]
    elif op == "not_in":
        return attribute_value not in [v.strip() for v in rule_value.split(",")]
    return False


def _get_group_memberships(rules: list[TargetingRule], db: Session) -> dict[str, list[str]]:
    group_rules = [rule for rule in rules if rule.attribute == "group_name"]
    if not group_rules:
        return {}

    # Include matching database memberships so cache hits need no SQL queries.
    groups_by_user = {}
    memberships = db.query(UserGroupMembership).yield_per(1000)
    for membership in memberships:
        if any(
            _match_operator(membership.group_name, rule.operator, rule.value)
            for rule in group_rules
        ):
            groups_by_user.setdefault(membership.user_id, []).append(membership.group_name)
    return groups_by_user


def _load_flag_snapshot(db: Session, flag_key: str, environment_name: str) -> dict:
    environment = db.query(Environment).filter(Environment.name == environment_name).first()
    if environment is None:
        return {"success": False, "message": "Environment not found"}

    flag = (
        db.query(Flag)
        .filter(Flag.key == flag_key, Flag.environment_id == environment.id)
        .first()
    )
    if flag is None:
        return {"success": False, "message": "Feature flag not found"}

    rules = []
    if flag.enabled:
        rules = (
            db.query(TargetingRule)
            .filter(TargetingRule.flag_id == flag.id)
            .order_by(TargetingRule.id)
            .all()
        )

    return {
        "success": True,
        "environment": environment.name,
        "flag": flag.key,
        "type": flag.type,
        "enabled": bool(flag.enabled),
        "value": flag.default_value,
        "rules": [
            {"attribute": rule.attribute, "operator": rule.operator, "value": rule.value}
            for rule in rules
        ],
        "groups_by_user": _get_group_memberships(rules, db),
    }


def _read_cached_snapshot(cache, key: str) -> dict | None:
    raw = cache.get(key)
    if raw is None:
        return None

    try:
        return json.loads(raw)
    except (ValueError, TypeError):
        logger.warning("Could not decode flag evaluation cache", exc_info=True)
        return None


def _get_flag_snapshot(db: Session, flag_key: str, environment_name: str) -> dict:
    key = _cache_key(environment_name, flag_key)
    snapshot = None
    try:
        cached = _read_cached_snapshot(redis_client, key)
        if cached is not None:
            return cached

        with redis_client.pipeline() as transaction:
            transaction.watch(key)
            cached = _read_cached_snapshot(transaction, key)
            if cached is not None:
                return cached

            snapshot = _load_flag_snapshot(db, flag_key, environment_name)
            if snapshot["success"]:
                transaction.multi()
                transaction.set(key, json.dumps(snapshot), ex=CACHE_TTL)
                transaction.execute()
    except WatchError as error:
        if error.__context__ is not None:
            logger.warning("Lost Redis connection during flag evaluation", exc_info=True)
    except RedisError:
        logger.warning("Could not access flag evaluation cache", exc_info=True)

    if snapshot is None:
        return _load_flag_snapshot(db, flag_key, environment_name)
    return snapshot


def _decide(snapshot: dict, user_context: dict) -> tuple[bool, str]:
    if not snapshot["enabled"]:
        return False, "Flag is disabled"

    rules = snapshot["rules"]
    user_id = user_context.get("user_id")
    if user_id is not None:
        user_id = str(user_id)

    groups = set(snapshot["groups_by_user"].get(user_id, ()))
    context_groups = user_context.get("groups")
    if isinstance(context_groups, list):
        groups.update(str(group) for group in context_groups)

    rollout = None
    for rule in rules:
        attribute, operator, value = rule["attribute"], rule["operator"], rule["value"]
        if attribute == "rollout_percentage":
            if rollout is None:
                rollout = value
        elif attribute == "user_id":
            if user_id is not None and _match_operator(user_id, operator, value):
                return True, "Flag is enabled for this user (user_id rule)"
        elif attribute == "group_name":
            for group in groups:
                if _match_operator(group, operator, value):
                    return True, f"Matched group targeting rule (group: {group})"
        elif attribute != "groups":
            context_value = user_context.get(attribute)
            if context_value is not None and _match_operator(str(context_value), operator, value):
                return True, f"Matched attribute rule ({attribute} {operator} {value})"

    if rollout is not None:
        try:
            percentage = parse_rollout_percentage(rollout)
        except ValueError:
            return False, "Invalid rollout percentage"
        if user_id is not None and is_user_in_rollout(user_id, snapshot["flag"], percentage):
            return True, "Matched percentage rollout"
        return False, "User not in rollout percentage"

    if rules:
        return False, "No targeting rule matched"
    return True, "Flag enabled (default state)"


def evaluate_flag(
    db: Session,
    flag_key: str,
    environment_name: str,
    user_context: dict | None = None,
) -> dict:
    snapshot = _get_flag_snapshot(db, flag_key, environment_name)
    if not snapshot["success"]:
        return snapshot

    enabled, message = _decide(snapshot, user_context or {})
    return {
        "success": True,
        "message": message,
        "environment": snapshot["environment"],
        "flag": snapshot["flag"],
        "type": snapshot["type"],
        "enabled": enabled,
        "value": snapshot["value"],
        "user_context": user_context,
    }
