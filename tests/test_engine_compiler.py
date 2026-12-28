from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from compiler import CompilerError, _RivalPayload, compile_rival_unit, compile_unit, generate_portrait
from engine import BattleEventType, _is_connected, generate_terrain, simulate_battle
from models import EffectType, PortraitRequest, Position, TerrainTile, TileType, Unit, UnitVisuals
from validator import MAX_BUDGET


def _make_unit(
    name: str = "Test Fighter",
    hp: int = 60,
    atk: int = 12,
    spd: int = 5,
    rng: int = 1,
    effect: EffectType = EffectType.NONE,
    archetype: str = "warrior",
    color: str = "#D4AF37",
) -> Unit:
    return Unit(
        name=name,
        hp=hp,
        atk=atk,
        spd=spd,
        rng=rng,
        effect=effect,
        archetype=archetype,
        primary_color=color,
    )


def test_simulation_determinism():
    u1 = _make_unit("Obsidian Ram", hp=70, atk=14, spd=6, rng=1, effect=EffectType.KNOCKBACK)
    u2 = _make_unit("Frost Heron", hp=55, atk=11, spd=8, rng=2, effect=EffectType.SLOW)
    p1 = Position(x=0, y=2)
    p2 = Position(x=4, y=2)
    terrain = generate_terrain(101, p1, p2)

    r1 = simulate_battle(u1, u2, p1, p2, terrain, seed=777)
    r2 = simulate_battle(u1, u2, p1, p2, terrain, seed=777)

    assert r1.model_dump() == r2.model_dump()
    assert len(r1.frames) >= 2


def test_knockback_wall_and_pillar_slam():
    ram = _make_unit("Ram", hp=80, atk=10, spd=10, rng=1, effect=EffectType.KNOCKBACK)
    target = _make_unit("Dummy", hp=80, atk=5, spd=1, rng=1, effect=EffectType.NONE)

    # Target at x=4, y=2 -> pushed right into wall (x=5 out of bounds) -> 6 dmg
    res_wall = simulate_battle(ram, target, Position(x=3, y=2), Position(x=4, y=2), [], seed=1)
    wall_events = [e for f in res_wall.frames for e in f.events if e.type == BattleEventType.KNOCKBACK]
    assert wall_events
    assert wall_events[0].blocked is True
    assert wall_events[0].blocked_by == "wall"
    assert wall_events[0].amount == 6
    assert wall_events[0].is_heavy is True

    # Target at x=2, y=2 with pillar at x=3, y=2 -> 8 dmg
    pillar = [TerrainTile(x=3, y=2, type=TileType.PILLAR)]
    res_pillar = simulate_battle(ram, target, Position(x=1, y=2), Position(x=2, y=2), pillar, seed=1)
    pillar_events = [e for f in res_pillar.frames for e in f.events if e.type == BattleEventType.KNOCKBACK]
    assert pillar_events
    assert pillar_events[0].blocked is True
    assert pillar_events[0].blocked_by == "pillar"
    assert pillar_events[0].amount == 8


def test_knockback_into_lava_triggers_immediately():
    ram = _make_unit("Ram", hp=80, atk=10, spd=10, rng=1, effect=EffectType.KNOCKBACK)
    target = _make_unit("Dummy", hp=80, atk=5, spd=1, rng=1, effect=EffectType.NONE)
    lava = [TerrainTile(x=3, y=2, type=TileType.LAVA)]

    res = simulate_battle(ram, target, Position(x=1, y=2), Position(x=2, y=2), lava, seed=1)
    first_action_frame = res.frames[1]
    types_in_frame = [e.type for e in first_action_frame.events]
    assert BattleEventType.KNOCKBACK in types_in_frame
    assert BattleEventType.TILE_TRIGGER in types_in_frame
    lava_ev = next(e for e in first_action_frame.events if e.type == BattleEventType.TILE_TRIGGER)
    assert lava_ev.tile == "lava"
    assert lava_ev.amount == 7
    assert first_action_frame.hp_state["p2"].hp == 80 - 10 - 7


def test_generate_terrain_connectivity_50_seeds():
    p1 = Position(x=0, y=2)
    p2 = Position(x=4, y=2)
    for seed in range(50):
        terrain = generate_terrain(seed, p1, p2)
        assert 2 <= len(terrain) <= 3
        coords = {(t.x, t.y) for t in terrain}
        assert (p1.x, p1.y) not in coords
        assert (p2.x, p2.y) not in coords
        pillars = {(t.x, t.y) for t in terrain if t.type == TileType.PILLAR}
        assert _is_connected(pillars, (p1.x, p1.y), (p2.x, p2.y))


def test_slow_reduces_spd_and_refreshes_without_stacking():
    slower = _make_unit("Goose", hp=60, atk=8, spd=10, rng=2, effect=EffectType.SLOW)
    tank = _make_unit("Golem", hp=100, atk=10, spd=5, rng=1, effect=EffectType.NONE)

    res = simulate_battle(slower, tank, Position(x=1, y=2), Position(x=3, y=2), [], seed=2)
    slow_snaps = [f.hp_state["p2"] for f in res.frames if f.hp_state["p2"].slow_ticks > 0]
    assert slow_snaps
    # floor(5 * 0.6) = 3, never stacked lower and slow_ticks capped at 2
    assert all(s.effective_spd == 3 for s in slow_snaps)
    assert all(s.slow_ticks <= 2 for s in slow_snaps)


def test_sudden_death_mutual_ko_tiebreaker():
    # Two low-atk units that reach sudden death; both fall to Obsidian Fever by tick 39
    u1 = _make_unit("TankA", hp=120, atk=5, spd=1, rng=1, effect=EffectType.SHIELD)
    u2 = _make_unit("TankB", hp=120, atk=5, spd=1, rng=1, effect=EffectType.NONE)
    res = simulate_battle(u1, u2, Position(x=0, y=0), Position(x=4, y=4), [], seed=5)
    assert res.stats.ticks_elapsed == 39
    assert res.win_method in ("mutual_ko_tiebreak", "draw")
    sd_events = [e for f in res.frames for e in f.events if e.type == BattleEventType.SUDDEN_DEATH]
    assert sd_events


def test_compiler_prompt_validation_and_clamping():
    with pytest.raises(ValueError):
        compile_unit("hi")

    over_budget_unit = Unit(
        name="Overpowered",
        hp=120,
        atk=35,
        spd=10,
        rng=4,
        effect=EffectType.BURN,
        archetype="god",
        primary_color="#ff00aa",
    )
    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = SimpleNamespace(parsed=over_budget_unit, text=None)

    result = compile_unit("angry goose that steals speed", client=mock_client)
    assert result.was_clamped is True
    assert result.points_used <= MAX_BUDGET
    assert result.unit.primary_color == "#FF00AA"


def test_compiler_retry_and_auth_error():
    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = Exception("403 PERMISSION_DENIED")

    with pytest.raises(CompilerError) as exc_info:
        compile_unit("stone golem", client=mock_client)
    assert exc_info.value.status_code == 502
    assert mock_client.models.generate_content.call_count == 1

    # Rival compilation with mocked response
    rival_unit = _make_unit("Counter Heron", hp=60, atk=12, spd=7, rng=2, effect=EffectType.SLOW)
    mock_client.models.generate_content.side_effect = None
    mock_client.models.generate_content.return_value = SimpleNamespace(
        parsed=_RivalPayload(unit=rival_unit, tagline="Swift wings clip your stride."),
        text=None,
    )
    res, tagline = compile_rival_unit(player_unit=_make_unit(), round_num=2, last_hint="Speed won.", client=mock_client)
    assert res.points_used <= MAX_BUDGET
    assert "wings" in tagline


def test_visuals_preserved_and_portrait_cache_fallback():
    vis = UnitVisuals(
        silhouette="avian",
        head_feature="beak",
        weapon="claws",
        back_feature="wings",
        secondary_color="#aabbcc",
        aura_style="storm",
        animation_style="dash",
    )
    raw = Unit(
        name="Storm Goose",
        hp=120,
        atk=35,
        spd=10,
        rng=4,
        effect=EffectType.SLOW,
        archetype="skirmisher",
        primary_color="#56B4E9",
        visuals=vis,
    )
    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = SimpleNamespace(parsed=raw, text=None)
    res = compile_unit("angry goose", client=mock_client)
    assert res.was_clamped is True
    assert res.unit.visuals is not None
    assert res.unit.visuals.silhouette == "avian"
    assert res.unit.visuals.secondary_color == "#AABBCC"

    # Portrait generation cache hit & graceful fallback
    img_client = MagicMock()
    img_client.models.generate_content.return_value = SimpleNamespace(
        candidates=[
            SimpleNamespace(
                content=SimpleNamespace(
                    parts=[SimpleNamespace(inline_data=SimpleNamespace(data=b"PNGDATA", mime_type="image/png"))]
                )
            )
        ]
    )
    req = PortraitRequest(name="Storm Goose", prompt="angry goose", silhouette="avian", head_feature="beak", weapon="claws")
    p1 = generate_portrait(req, client=img_client)
    assert p1.fallback is False and p1.cached is False and p1.portrait_url.startswith("data:image/png;base64,")
    p2 = generate_portrait(req, client=img_client)
    assert p2.cached is True
    assert img_client.models.generate_content.call_count == 1

    fail_client = MagicMock()
    fail_client.models.generate_content.side_effect = RuntimeError("quota")
    p_fail = generate_portrait(PortraitRequest(name="Broken", prompt="broken_unique_test"), client=fail_client)
    assert p_fail.fallback is True and p_fail.portrait_url is None
