import hashlib
import re


def parse_rollout_percentage(value: object) -> int:
    if isinstance(value, str) and re.fullmatch(r"[+-]?[0-9]+", value.strip()):
        value = int(value.strip())
    if type(value) is not int or not 0 <= value <= 100:
        raise ValueError("Rollout percentage must be an integer from 0 to 100")
    return value


def is_user_in_rollout(
    user_id: str,
    flag_key: str,
    rollout_percentage: int
):
    value = f"{user_id}:{flag_key}"

    hash_value = hashlib.md5(value.encode()).hexdigest()

    bucket = int(hash_value, 16) % 100

    return bucket < rollout_percentage
