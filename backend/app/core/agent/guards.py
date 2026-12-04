"""Session readiness, schema-canonical draft hashes and trace argument redaction."""

import hashlib
import json
from dataclasses import dataclass
from typing import Any

from app.core.agent.plan_output import _normalize_day_totals
from app.core.agent.schemas import DayPlan

_PROFILE_FIELDS = {
    "target_calories",
    "meal_schedule",
    "allergies",
    "disliked_ingredients",
    "diseases",
    "preferences",
    "goal",
    "user_id",
    "id",
    "gender",
    "age",
    "weight_kg",
    "height_cm",
    "email",
}


@dataclass
class AgentSessionState:
    """Tracks mandatory steps completed during one Agentic Loop session."""

    profile_fetched: bool = False
    recipes_fetched: bool = False
    last_validated_hash: str | None = None  # sha256 of the validated DayPlan representation

    def ready_for_final(self) -> bool:
        return (
            self.profile_fetched and self.recipes_fetched and self.last_validated_hash is not None
        )

    def missing_steps(self) -> list[str]:
        missing = []
        if not self.profile_fetched:
            missing.append("get_user_profile")
        if not self.recipes_fetched:
            missing.append("search_recipes")
        if self.last_validated_hash is None:
            missing.append("validate_day_plan")
        return missing


def _compute_plan_hash(plan_data: Any) -> str:
    """Hash the validated day, not raw JSON numeric spelling (e.g. 2000 vs 2000.0).

    Day totals are derived from meals on the server, so the hash ignores totals the
    model wrote. Actual changes to meals must still change the hash.
    """
    plan = _normalize_day_totals(DayPlan.model_validate(plan_data))
    normalized = plan.model_dump(mode="json")
    canonical = json.dumps(normalized, sort_keys=True, ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(canonical.encode()).hexdigest()


def _build_args_summary(args: dict) -> str:
    def redact(value: Any) -> Any:
        if isinstance(value, dict):
            return {k: redact(v) for k, v in value.items() if k not in _PROFILE_FIELDS}
        if isinstance(value, list):
            return [redact(item) for item in value]
        return value

    return str(redact(args))[:200]
