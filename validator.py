from __future__ import annotations

import math
import re
from dataclasses import dataclass

from models import EffectType, Unit

MAX_BUDGET = 100
DEFAULT_COLOR = "#D4AF37"
HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")

MIN_HP, MAX_HP = 20, 120
MIN_ATK, MAX_ATK = 5, 35
MIN_SPD, MAX_SPD = 1, 10
MIN_RNG, MAX_RNG = 1, 4

EFFECT_COSTS: dict[EffectType, int] = {
    EffectType.NONE: 0,
    EffectType.SLOW: 6,
    EffectType.KNOCKBACK: 7,
    EffectType.BURN: 8,
    EffectType.HEAL: 8,
    EffectType.SHIELD: 8,
}


@dataclass(frozen=True)
class ValidationResult:
    unit: Unit
    points_used: int
    was_clamped: bool
    warnings: list[str]


def calculate_unit_cost(unit: Unit) -> int:
    """Calculate deterministic point cost for a unit."""
    hp_cost = math.ceil(unit.hp / 2)
    atk_cost = unit.atk * 2
    spd_cost = unit.spd * 3
    rng_cost = (unit.rng - 1) * 5
    effect_cost = EFFECT_COSTS.get(unit.effect, 0)
    return hp_cost + atk_cost + spd_cost + rng_cost + effect_cost


def _normalize_color(color: str) -> tuple[str, bool]:
    cleaned = color.strip()
    if not cleaned.startswith("#"):
        cleaned = f"#{cleaned}"
    if HEX_COLOR_RE.match(cleaned):
        return cleaned.upper(), False
    return DEFAULT_COLOR, True


def _clamp_int(value: int, low: int, high: int) -> tuple[int, bool]:
    if value < low:
        return low, True
    if value > high:
        return high, True
    return value, False


def validate_and_clamp_unit(unit: Unit) -> ValidationResult:
    """Enforce stat bounds, valid hex color, and the 100-point budget cap."""
    warnings: list[str] = []
    was_clamped = False

    name = unit.name.strip()[:40] or "Unnamed Champion"
    archetype = unit.archetype.strip()[:30] or "fighter"

    color, color_fixed = _normalize_color(unit.primary_color)
    if color_fixed:
        was_clamped = True
        warnings.append(f"Invalid primary_color '{unit.primary_color}', defaulted to {DEFAULT_COLOR}.")

    hp, hp_clamped = _clamp_int(unit.hp, MIN_HP, MAX_HP)
    atk, atk_clamped = _clamp_int(unit.atk, MIN_ATK, MAX_ATK)
    spd, spd_clamped = _clamp_int(unit.spd, MIN_SPD, MAX_SPD)
    rng, rng_clamped = _clamp_int(unit.rng, MIN_RNG, MAX_RNG)
    effect = unit.effect

    if any((hp_clamped, atk_clamped, spd_clamped, rng_clamped)):
        was_clamped = True
        warnings.append("One or more stats were clamped to allowed min/max bounds.")

    candidate = Unit(
        name=name,
        hp=hp,
        atk=atk,
        spd=spd,
        rng=rng,
        effect=effect,
        archetype=archetype,
        primary_color=color,
    )

    cost = calculate_unit_cost(candidate)
    if cost > MAX_BUDGET:
        was_clamped = True
        warnings.append(f"Unit exceeded {MAX_BUDGET}-point budget ({cost} pts); scaled down.")

        # Proportionally scale down reducible points above minimum stat floors.
        reducible_hp = hp - MIN_HP
        reducible_atk = atk - MIN_ATK
        reducible_spd = spd - MIN_SPD
        reducible_rng = rng - MIN_RNG

        floor_cost = calculate_unit_cost(
            Unit(
                name=name,
                hp=MIN_HP,
                atk=MIN_ATK,
                spd=MIN_SPD,
                rng=MIN_RNG,
                effect=effect,
                archetype=archetype,
                primary_color=color,
            )
        )
        available_extra = max(0, MAX_BUDGET - floor_cost)
        current_extra = max(1, cost - floor_cost)
        scale = min(1.0, available_extra / current_extra)

        hp = MIN_HP + int(reducible_hp * scale)
        atk = MIN_ATK + int(reducible_atk * scale)
        spd = MIN_SPD + int(reducible_spd * scale)
        rng = MIN_RNG + int(reducible_rng * scale)

        candidate = candidate.model_copy(update={"hp": hp, "atk": atk, "spd": spd, "rng": rng})
        cost = calculate_unit_cost(candidate)

        # Deterministic trim if rounding still leaves cost > MAX_BUDGET.
        while cost > MAX_BUDGET:
            if candidate.hp > MIN_HP:
                candidate = candidate.model_copy(update={"hp": candidate.hp - 1})
            elif candidate.atk > MIN_ATK:
                candidate = candidate.model_copy(update={"atk": candidate.atk - 1})
            elif candidate.spd > MIN_SPD:
                candidate = candidate.model_copy(update={"spd": candidate.spd - 1})
            elif candidate.rng > MIN_RNG:
                candidate = candidate.model_copy(update={"rng": candidate.rng - 1})
            elif candidate.effect != EffectType.NONE:
                candidate = candidate.model_copy(update={"effect": EffectType.NONE})
            else:
                break
            cost = calculate_unit_cost(candidate)

    return ValidationResult(
        unit=candidate,
        points_used=cost,
        was_clamped=was_clamped,
        warnings=warnings,
    )
