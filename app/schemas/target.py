from pydantic import BaseModel, ValidationInfo, field_validator

from app.services.rollout_service import parse_rollout_percentage


OPERATOR_ALIASES = {"equals": "=", "not_equals": "!="}
OPERATORS = {"=", "==", "!=", "contains", "starts_with", "ends_with", "in", "not_in"}


class TargetingRuleUpdate(BaseModel):
    attribute: str
    operator: str
    value: str

    @field_validator("operator")
    @classmethod
    def validate_operator(cls, value: str) -> str:
        operator = value.strip().lower()
        operator = OPERATOR_ALIASES.get(operator, operator)
        if operator not in OPERATORS:
            raise ValueError("Unknown targeting operator")
        return operator

    @field_validator("value", mode="before")
    @classmethod
    def validate_value(cls, value: object, info: ValidationInfo) -> object:
        if info.data.get("attribute") == "rollout_percentage":
            # Existing clients send digit strings and stored rule values are text.
            return str(parse_rollout_percentage(value))
        return value


class TargetingRuleCreate(TargetingRuleUpdate):
    flag_id: int
