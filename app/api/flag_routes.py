import json
import logging
from datetime import datetime, timezone
from sqlite3 import SQLITE_CONSTRAINT_UNIQUE
from urllib.parse import quote, unquote

from fastapi import APIRouter, Depends, HTTPException
from fastapi.encoders import jsonable_encoder
from redis.exceptions import RedisError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.cache.redis_client import redis_client
from app.database.session import get_db
from app.models.audit_log import AuditLog
from app.models.environment import Environment
from app.models.flag import Flag
from app.models.flag_version import FlagVersion
from app.models.targeting_rule import TargetingRule
from app.schemas.environments import EnvironmentCreate, EnvironmentUpdate
from app.schemas.feat_flag import FlagCreate, FlagUpdate
from app.schemas.evaluation import EvaluationRequest
from app.schemas.target import TargetingRuleCreate, TargetingRuleUpdate
from app.services.evaluation_engine import evaluate_flag, invalidate_flag_cache

router = APIRouter(tags=["Feature Flags"])
logger = logging.getLogger(__name__)

notification_preferences = {
    "flag_changes": True
}


# ---------------------------------------------------------------------------
# SERIALIZERS
# ---------------------------------------------------------------------------

def serialize_environment(environment: Environment):
    return {
        "environment_id": environment.id,
        "id": environment.id,
        "name": environment.name,
        "description": environment.description
    }


def serialize_flag(flag: Flag):
    return {
        "flag_id": flag.id,
        "id": flag.id,
        "environment_id": flag.environment_id,
        "key": flag.key,
        "type": flag.type,
        "default_value": flag.default_value,
        "enabled": flag.enabled,
        "description": flag.description,
        "owner_team": flag.owner_team,
        "created_at": flag.created_at,
        "updated_at": flag.updated_at
    }


def serialize_targeting_rule(rule: TargetingRule):
    return {
        "rule_id": rule.id,
        "id": rule.id,
        "flag_id": rule.flag_id,
        "attribute": rule.attribute,
        "operator": rule.operator,
        "value": rule.value
    }


def serialize_audit_log(log: AuditLog):
    details = {}

    if log.details:
        try:
            details = json.loads(log.details)
        except json.JSONDecodeError:
            details = {"message": log.details}

    return {
        "audit_id": log.id,
        "id": log.id,
        "action": log.action,
        "actor": log.performed_by or "system",
        "flag_id": details.get("flag_id"),
        "environment_id": details.get("environment_id"),
        "previous_state": details.get("previous_state"),
        "new_state": details.get("new_state"),
        "timestamp": log.created_at
    }


def serialize_flag_version(v: FlagVersion):
    old_value, new_value = v.old_value, v.new_value
    if v.previous_snapshot is not None:
        previous, current = v.previous_snapshot, v.snapshot
        if previous["default_value"] != current["default_value"]:
            old_value, new_value = previous["default_value"], current["default_value"]
        elif previous["enabled"] != current["enabled"]:
            old_value = str(previous["enabled"]).lower()
            new_value = str(current["enabled"]).lower()

    return {
        "version_id": v.id,
        "flag_id": v.flag_id,
        "version": v.version,
        "old_value": old_value,
        "new_value": new_value,
        "previous_snapshot": v.previous_snapshot,
        "snapshot": v.snapshot,
        "changed_by": v.changed_by,
        "changed_at": v.changed_at
    }


# ---------------------------------------------------------------------------
# HELPERS
# ---------------------------------------------------------------------------

def create_audit_log(
    db: Session,
    action: str,
    details: dict,
    performed_by: str = "system"
):
    audit_log = AuditLog(
        action=action,
        performed_by=performed_by,
        details=json.dumps(details, default=str)
    )
    db.add(audit_log)


def _flush_or_conflict(db: Session, detail: str):
    try:
        db.flush()
    except IntegrityError as error:
        db.rollback()
        if (
            getattr(error.orig, "pgcode", None) == "23505"
            or getattr(error.orig, "sqlite_errorcode", None) == SQLITE_CONSTRAINT_UNIQUE
        ):
            raise HTTPException(status_code=409, detail=detail) from error
        raise


def _lock_flag(db: Session, flag_id: int) -> Flag:
    # Coordinate with environment renames and acquire locks in the same order as deletion.
    environment_id = db.query(Environment.id).join(Flag).filter(Flag.id == flag_id).with_for_update(
        read=True, key_share=True, of=Environment,
    ).scalar()
    # Serialize flag and rule edits so each version captures one complete state.
    flag = (
        db.query(Flag).filter(Flag.id == flag_id, Flag.environment_id == environment_id)
        .with_for_update().first()
    )
    if flag is None:
        raise HTTPException(status_code=404, detail="Feature flag not found")
    return flag


def _lock_rule_and_flag(db: Session, rule_id: int) -> tuple[TargetingRule, Flag]:
    flag_id = db.query(TargetingRule.flag_id).filter(TargetingRule.id == rule_id).scalar()
    if flag_id is None:
        raise HTTPException(status_code=404, detail="Targeting rule not found")

    flag = _lock_flag(db, flag_id)
    rule = db.query(TargetingRule).filter(TargetingRule.id == rule_id).first()
    if rule is None:
        raise HTTPException(status_code=404, detail="Targeting rule not found")
    return rule, flag


def _flag_snapshot(db: Session, flag: Flag) -> dict:
    rules = (
        db.query(TargetingRule)
        .filter(TargetingRule.flag_id == flag.id)
        .order_by(TargetingRule.id)
        .all()
    )
    return jsonable_encoder({
        **serialize_flag(flag),
        "targeting_rules": [serialize_targeting_rule(rule) for rule in rules],
    })


def _record_flag_version(
    db: Session,
    flag: Flag,
    previous_snapshot: dict | None = None,
    changed_by: str = "system",
) -> dict:
    latest = (
        db.query(FlagVersion)
        .filter(FlagVersion.flag_id == flag.id)
        .order_by(FlagVersion.version.desc(), FlagVersion.id.desc())
        .first()
    )
    version = latest.version + 1 if latest else 1
    # Capture the live state before the first edit to a flag from before snapshot history.
    if previous_snapshot is not None and (latest is None or latest.snapshot is None):
        db.add(FlagVersion(
            flag_id=flag.id, version=version, snapshot=previous_snapshot, changed_by=changed_by,
        ))
        version += 1

    snapshot = _flag_snapshot(db, flag)
    db.add(FlagVersion(
        flag_id=flag.id,
        version=version,
        previous_snapshot=previous_snapshot,
        snapshot=snapshot,
        changed_by=changed_by,
    ))
    return snapshot


def _delete_flag(db: Session, flag: Flag):
    create_audit_log(db, "DELETE", {
        "flag_id": flag.id,
        "environment_id": flag.environment_id,
        "previous_state": _flag_snapshot(db, flag),
    })
    db.query(TargetingRule).filter(TargetingRule.flag_id == flag.id).delete()
    db.query(FlagVersion).filter(FlagVersion.flag_id == flag.id).delete()
    db.delete(flag)


# ---------------------------------------------------------------------------
# ANALYTICS HELPERS
# ---------------------------------------------------------------------------

def _analytics_key(environment_name: str, flag_key: str) -> str:
    """Redis key for hourly evaluation analytics."""
    now = datetime.now(tz=timezone.utc)
    environment_part = quote(environment_name, safe="")
    flag_part = quote(flag_key, safe="")
    return f"eval_analytics_by_environment:{environment_part}:{flag_part}:{now.date()}:{now.hour}"


def _increment_evaluation_count(environment_name: str, flag_key: str):
    """Increment the Redis counter for this flag/hour."""
    try:
        key = _analytics_key(environment_name, flag_key)
        with redis_client.pipeline() as transaction:
            transaction.incr(key)
            transaction.expire(key, 7 * 24 * 3600)
            transaction.execute()
    except RedisError:
        logger.warning("Could not record evaluation analytics in Redis", exc_info=True)


# ---------------------------------------------------------------------------
# FLAG ROUTES
# ---------------------------------------------------------------------------

@router.get("/flags")
def get_all_flags(db: Session = Depends(get_db)):
    return [serialize_flag(flag) for flag in db.query(Flag).all()]


@router.get("/flags/{flag_id}")
def get_flag(flag_id: int, db: Session = Depends(get_db)):
    flag = db.query(Flag).filter(Flag.id == flag_id).first()

    if flag is None:
        raise HTTPException(status_code=404, detail="Feature flag not found")

    return serialize_flag(flag)


@router.post("/flags", status_code=201)
def create_flag(
    request: FlagCreate,
    db: Session = Depends(get_db)
):
    # Validate environment exists
    environment = (
        db.query(Environment)
        .filter(Environment.id == request.environment_id)
        .with_for_update(read=True, key_share=True)
        .first()
    )
    if environment is None:
        raise HTTPException(status_code=404, detail="Environment not found")

    flag = Flag(
        environment_id=request.environment_id,
        key=request.key,
        type=request.type,
        default_value=request.default_value,
        enabled=request.enabled,
        description=request.description,
        owner_team=request.owner_team
    )

    db.add(flag)
    _flush_or_conflict(db, "Flag key already exists in this environment")
    _record_flag_version(db, flag)

    create_audit_log(
        db=db,
        action="CREATE",
        details={
            "flag_id": flag.id,
            "environment_id": flag.environment_id,
            "new_state": serialize_flag(flag)
        }
    )

    environment_name = environment.name
    db.commit()
    invalidate_flag_cache(environment_name, request.key)
    db.refresh(flag)

    return serialize_flag(flag)


@router.put("/flags/{flag_id}")
def update_flag(
    flag_id: int,
    request: FlagUpdate,
    db: Session = Depends(get_db)
):
    flag = _lock_flag(db, flag_id)
    previous_state = _flag_snapshot(db, flag)
    previous_flag_key = flag.key

    environment = (
        db.query(Environment)
        .filter(Environment.id == flag.environment_id)
        .first()
    )

    update_data = request.model_dump(exclude_unset=True)

    for field, value in update_data.items():
        setattr(flag, field, value)

    _flush_or_conflict(db, "Flag key already exists in this environment")

    new_state = _record_flag_version(db, flag, previous_state)

    create_audit_log(
        db=db,
        action="UPDATE",
        details={
            "flag_id": flag.id,
            "environment_id": flag.environment_id,
            "previous_state": previous_state,
            "new_state": new_state,
        }
    )

    environment_name = environment.name if environment else None
    flag_key = flag.key
    db.commit()
    invalidate_flag_cache(environment_name, previous_flag_key, flag_key)

    db.refresh(flag)

    return serialize_flag(flag)


@router.delete("/flags/{flag_id}")
def delete_flag(
    flag_id: int,
    db: Session = Depends(get_db)
):
    flag = _lock_flag(db, flag_id)
    flag_key = flag.key
    environment_name = db.get(Environment, flag.environment_id).name
    _delete_flag(db, flag)
    db.commit()

    invalidate_flag_cache(environment_name, flag_key)

    return {"message": "Feature flag deleted successfully"}


@router.get("/flags/{flag_id}/versions")
def get_flag_versions(flag_id: int, db: Session = Depends(get_db)):
    flag = db.query(Flag).filter(Flag.id == flag_id).first()

    if flag is None:
        raise HTTPException(status_code=404, detail="Feature flag not found")

    versions = (
        db.query(FlagVersion)
        .filter(FlagVersion.flag_id == flag_id)
        .order_by(FlagVersion.version.desc(), FlagVersion.id.desc())
        .all()
    )

    return [serialize_flag_version(v) for v in versions]


@router.post("/flags/{flag_id}/rollback/{version}")
def rollback_flag(flag_id: int, version: int, db: Session = Depends(get_db)):
    flag = _lock_flag(db, flag_id)
    target = (
        db.query(FlagVersion)
        .filter(FlagVersion.flag_id == flag_id, FlagVersion.version == version)
        .order_by(FlagVersion.id.desc())
        .first()
    )
    if target is None:
        raise HTTPException(status_code=404, detail="Flag version not found")
    if target.snapshot is None:
        raise HTTPException(status_code=409, detail="This flag version has no snapshot")

    previous_state = _flag_snapshot(db, flag)
    snapshot = target.snapshot
    environment_name = db.get(Environment, flag.environment_id).name

    for field in FlagUpdate.model_fields:
        setattr(flag, field, snapshot[field])
    _flush_or_conflict(db, "Flag key already exists in this environment")

    # Delete before inserting so two percentage rules never coexist during rollback.
    db.query(TargetingRule).filter(TargetingRule.flag_id == flag_id).delete()
    db.add_all([
        TargetingRule(
            id=rule["id"], flag_id=flag_id, attribute=rule["attribute"],
            operator=rule["operator"], value=rule["value"],
        )
        for rule in snapshot["targeting_rules"]
    ])
    db.flush()
    restored_state = _record_flag_version(db, flag, previous_state)
    create_audit_log(db, "ROLLBACK", {
        "flag_id": flag_id,
        "environment_id": flag.environment_id,
        "previous_state": previous_state,
        "new_state": restored_state,
    })

    result = serialize_flag(flag)
    db.commit()
    invalidate_flag_cache(environment_name, previous_state["key"], restored_state["key"])
    return result


# ---------------------------------------------------------------------------
# TARGETING RULE ROUTES
# ---------------------------------------------------------------------------

@router.get("/targeting-rules")
def get_all_targeting_rules(db: Session = Depends(get_db)):
    return [
        serialize_targeting_rule(rule)
        for rule in db.query(TargetingRule).all()
    ]


@router.get("/targeting-rules/{rule_id}")
def get_targeting_rule(
    rule_id: int,
    db: Session = Depends(get_db)
):
    rule = (
        db.query(TargetingRule)
        .filter(TargetingRule.id == rule_id)
        .first()
    )

    if rule is None:
        raise HTTPException(status_code=404, detail="Targeting rule not found")

    return serialize_targeting_rule(rule)


@router.post("/targeting-rules", status_code=201)
def create_targeting_rule(
    request: TargetingRuleCreate,
    db: Session = Depends(get_db)
):
    flag = _lock_flag(db, request.flag_id)
    previous_snapshot = _flag_snapshot(db, flag)

    rule = TargetingRule(
        flag_id=request.flag_id,
        attribute=request.attribute,
        operator=request.operator,
        value=request.value
    )

    db.add(rule)
    _flush_or_conflict(db, "This flag already has a percentage rollout rule")

    _record_flag_version(db, flag, previous_snapshot)

    environment = (
        db.query(Environment)
        .filter(Environment.id == flag.environment_id)
        .first()
    )

    create_audit_log(
        db=db,
        action="TARGETING_RULE_CREATE",
        details={
            "flag_id": rule.flag_id,
            "environment_id": flag.environment_id,
            "new_state": serialize_targeting_rule(rule)
        }
    )

    db.commit()
    invalidate_flag_cache(
        environment.name if environment else None,
        flag.key
    )
    db.refresh(rule)

    return serialize_targeting_rule(rule)


@router.put("/targeting-rules/{rule_id}")
def update_targeting_rule(
    rule_id: int,
    request: TargetingRuleUpdate,
    db: Session = Depends(get_db)
):
    rule, flag = _lock_rule_and_flag(db, rule_id)
    previous_state = serialize_targeting_rule(rule)
    previous_snapshot = _flag_snapshot(db, flag)

    rule.attribute = request.attribute
    rule.operator = request.operator
    rule.value = request.value
    _flush_or_conflict(db, "This flag already has a percentage rollout rule")

    _record_flag_version(db, flag, previous_snapshot)
    environment = db.get(Environment, flag.environment_id)

    create_audit_log(
        db=db,
        action="TARGETING_RULE_UPDATE",
        details={
            "flag_id": rule.flag_id,
            "environment_id": flag.environment_id,
            "previous_state": previous_state,
            "new_state": serialize_targeting_rule(rule)
        }
    )

    db.commit()
    invalidate_flag_cache(
        environment.name if environment else None,
        flag.key
    )
    db.refresh(rule)

    return serialize_targeting_rule(rule)


@router.delete("/targeting-rules/{rule_id}")
def delete_targeting_rule(
    rule_id: int,
    db: Session = Depends(get_db)
):
    rule, flag = _lock_rule_and_flag(db, rule_id)
    previous_state = serialize_targeting_rule(rule)
    previous_snapshot = _flag_snapshot(db, flag)
    environment = db.get(Environment, flag.environment_id)

    create_audit_log(
        db=db,
        action="TARGETING_RULE_DELETE",
        details={
            "flag_id": rule.flag_id,
            "environment_id": flag.environment_id,
            "previous_state": previous_state
        }
    )

    db.delete(rule)
    db.flush()
    _record_flag_version(db, flag, previous_snapshot)
    db.commit()
    invalidate_flag_cache(
        environment.name if environment else None,
        flag.key
    )

    return {"message": "Targeting rule deleted successfully"}


# ---------------------------------------------------------------------------
# ENVIRONMENT ROUTES
# ---------------------------------------------------------------------------

@router.get("/environments")
def get_all_environments(db: Session = Depends(get_db)):
    return [
        serialize_environment(e)
        for e in db.query(Environment).all()
    ]


@router.get("/environments/{environment_id}")
def get_environment(
    environment_id: int,
    db: Session = Depends(get_db)
):
    environment = (
        db.query(Environment)
        .filter(Environment.id == environment_id)
        .first()
    )

    if environment is None:
        raise HTTPException(status_code=404, detail="Environment not found")

    return serialize_environment(environment)


@router.post("/environments", status_code=201)
def create_environment(
    request: EnvironmentCreate,
    db: Session = Depends(get_db)
):
    environment = Environment(
        name=request.name,
        description=request.description
    )

    db.add(environment)
    _flush_or_conflict(db, "Environment name already exists")
    create_audit_log(db, "ENVIRONMENT_CREATE", {
        "environment_id": environment.id,
        "new_state": serialize_environment(environment),
    })
    db.commit()
    db.refresh(environment)

    return serialize_environment(environment)


@router.put("/environments/{environment_id}")
def update_environment(
    environment_id: int,
    request: EnvironmentUpdate,
    db: Session = Depends(get_db)
):
    environment = (
        db.query(Environment)
        .filter(Environment.id == environment_id)
        .with_for_update()
        .first()
    )

    if environment is None:
        raise HTTPException(status_code=404, detail="Environment not found")

    previous_state = serialize_environment(environment)
    old_name = environment.name
    flag_keys = []
    if old_name != request.name:
        flag_keys = [
            key for (key,) in db.query(Flag.key).filter(Flag.environment_id == environment_id)
        ]

    environment.name = request.name
    environment.description = request.description

    _flush_or_conflict(db, "Environment name already exists")
    create_audit_log(db, "ENVIRONMENT_UPDATE", {
        "environment_id": environment_id,
        "previous_state": previous_state,
        "new_state": serialize_environment(environment),
    })
    db.commit()
    invalidate_flag_cache(old_name, *flag_keys)
    invalidate_flag_cache(request.name, *flag_keys)
    db.refresh(environment)

    return serialize_environment(environment)


@router.delete("/environments/{environment_id}")
def delete_environment(
    environment_id: int,
    db: Session = Depends(get_db)
):
    environment = (
        db.query(Environment)
        .filter(Environment.id == environment_id)
        .with_for_update()
        .first()
    )

    if environment is None:
        raise HTTPException(status_code=404, detail="Environment not found")

    environment_name = environment.name
    flags = (
        db.query(Flag).filter(Flag.environment_id == environment_id)
        .order_by(Flag.id).with_for_update().all()
    )
    flag_keys = [flag.key for flag in flags]
    for flag in flags:
        _delete_flag(db, flag)

    # Send flag deletes before deleting their parent environment.
    db.flush()
    create_audit_log(db, "ENVIRONMENT_DELETE", {
        "environment_id": environment_id,
        "previous_state": serialize_environment(environment),
    })
    db.delete(environment)
    db.commit()
    invalidate_flag_cache(environment_name, *flag_keys)

    return {"message": "Environment deleted successfully"}


# ---------------------------------------------------------------------------
# AUDIT LOG ROUTES
# ---------------------------------------------------------------------------

@router.get("/audit-logs")
def get_audit_logs(db: Session = Depends(get_db)):
    return [
        serialize_audit_log(log)
        for log in (
            db.query(AuditLog)
            .order_by(AuditLog.created_at.desc())
            .all()
        )
    ]


# ---------------------------------------------------------------------------
# EVALUATION ANALYTICS
# ---------------------------------------------------------------------------

@router.get("/evaluation-analytics")
def get_evaluation_analytics(db: Session = Depends(get_db)):
    """Read today's hourly flag evaluation counts for each environment."""
    today = datetime.now(tz=timezone.utc).strftime("%Y-%m-%d")
    records = []

    try:
        pattern = f"eval_analytics_by_environment:*:*:{today}:*"
        for key in redis_client.scan_iter(pattern):
            parts = key.split(":")
            if len(parts) != 5:
                continue

            environment_name = unquote(parts[1])
            flag_key = unquote(parts[2])
            eval_date = parts[3]
            eval_hour = int(parts[4])
            count = int(redis_client.get(key) or 0)

            ids = (
                db.query(Environment.id, Flag.id)
                .outerjoin(Flag, (Flag.environment_id == Environment.id) & (Flag.key == flag_key))
                .filter(Environment.name == environment_name)
                .first()
            )
            environment_id, flag_id = ids if ids else (None, None)

            records.append({
                "environment_name": environment_name,
                "environment_id": environment_id,
                "flag_key": flag_key,
                "flag_id": flag_id,
                "evaluation_hour": eval_hour,
                "evaluation_count": count,
                "evaluation_date": eval_date
            })
    except (RedisError, ValueError):
        logger.warning("Could not read evaluation analytics from Redis", exc_info=True)

    return records


# ---------------------------------------------------------------------------
# AUTH ROUTES (demo / stub)
# ---------------------------------------------------------------------------

@router.post("/auth/register")
def register_user(request: dict):
    return {
        "message": "User registered successfully",
        "user": {
            "user_id": 1,
            "name": request.get("name", "User"),
            "email": request.get("email", "")
        }
    }


@router.post("/auth/login")
def login_user(request: dict):
    return {
        "access_token": "demo-token",
        "token_type": "bearer",
        "user": {
            "user_id": 1,
            "name": request.get("email", "User").split("@")[0] or "User",
            "email": request.get("email", "")
        }
    }


@router.put("/auth/change-password")
def change_password():
    return {"message": "Password changed successfully"}


# ---------------------------------------------------------------------------
# NOTIFICATION PREFERENCE ROUTES
# ---------------------------------------------------------------------------

@router.get("/notifications/preferences")
def get_notification_preferences():
    return notification_preferences


@router.put("/notifications/preferences")
def update_notification_preferences(request: dict):
    if "flag_changes" in request:
        notification_preferences["flag_changes"] = bool(
            request["flag_changes"]
        )

    return notification_preferences


# ---------------------------------------------------------------------------
# EVALUATION ENDPOINT
# ---------------------------------------------------------------------------

@router.post("/evaluate")
def evaluate(
    request: EvaluationRequest,
    db: Session = Depends(get_db)
):
    result = evaluate_flag(
        db=db,
        flag_key=request.flag_key,
        environment_name=request.environment_name,
        user_context=request.user_context
    )

    # Track evaluation count in Redis when a real flag was evaluated
    if result.get("success"):
        _increment_evaluation_count(result["environment"], result["flag"])

    return result
