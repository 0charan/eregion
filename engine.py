from __future__ import annotations

import heapq
import math
import random
from collections import deque
from enum import Enum
from typing import Literal, Optional

from pydantic import BaseModel, Field

from models import EffectType, Position, TerrainTile, TileType, Unit

Side = Literal["p1", "p2"]
MAX_TICKS = 40
GRID_SIZE = 5


class BattleEventType(str, Enum):
    MATCH_START = "match_start"
    MOVE = "move"
    ATTACK = "attack"
    KNOCKBACK = "knockback"
    TILE_TRIGGER = "tile_trigger"
    EFFECT_APPLY = "effect_apply"
    EFFECT_TICK = "effect_tick"
    SHIELD_GAIN = "shield_gain"
    HEAL = "heal"
    DEATH = "death"
    SUDDEN_DEATH = "sudden_death"


class UnitSnapshot(BaseModel):
    side: Side
    name: str
    x: int = Field(ge=0, le=4)
    y: int = Field(ge=0, le=4)
    hp: int = Field(ge=0)
    max_hp: int = Field(ge=1)
    shield: int = Field(ge=0, default=0)
    ap: int = Field(ge=0, default=0)
    effective_spd: int = Field(ge=1)
    slow_ticks: int = Field(ge=0, default=0)
    burn_ticks: int = Field(ge=0, default=0)
    alive: bool = True


class BattleEvent(BaseModel):
    type: BattleEventType
    actor: Optional[Side] = None
    target: Optional[Side] = None
    from_pos: Optional[dict[str, int]] = None
    to_pos: Optional[dict[str, int]] = None
    amount: Optional[int] = None
    shield_absorbed: int = 0
    is_heavy: bool = False
    effect: Optional[str] = None
    tile: Optional[str] = None
    blocked: bool = False
    blocked_by: Optional[Literal["wall", "pillar"]] = None
    badge: Optional[str] = None
    detail: str = ""


class Frame(BaseModel):
    frame_index: int = Field(ge=0)
    tick: int = Field(ge=0, le=MAX_TICKS)
    events: list[BattleEvent]
    hp_state: dict[Side, UnitSnapshot]


class BattleStats(BaseModel):
    damage_dealt: dict[Side, int]
    actions_taken: dict[Side, int]
    healed_total: dict[Side, int]
    shield_absorbed_total: dict[Side, int]
    ticks_elapsed: int


class BattleResponse(BaseModel):
    seed: int
    terrain: list[TerrainTile]
    p1_unit: Unit
    p2_unit: Unit
    frames: list[Frame]
    winner: Literal["p1", "p2", "draw"]
    win_method: Literal["ko", "mutual_ko_tiebreak", "tick_cap_tiebreak", "draw"]
    reason_hint: str
    stats: BattleStats


class _FighterState:
    def __init__(self, side: Side, unit: Unit, pos: Position) -> None:
        self.side: Side = side
        self.unit: Unit = unit
        self.x: int = pos.x
        self.y: int = pos.y
        self.hp: int = unit.hp
        self.max_hp: int = unit.hp
        self.shield: int = 12 if unit.effect == EffectType.SHIELD else 0
        self.ap: int = 0
        self.attack_count: int = 0
        self.slow_ticks: int = 0
        self.burn_ticks: int = 0
        self.alive: bool = True

    @property
    def effective_spd(self) -> int:
        if self.slow_ticks > 0:
            return max(1, math.floor(self.unit.spd * 0.6))
        return self.unit.spd

    def snapshot(self) -> UnitSnapshot:
        return UnitSnapshot(
            side=self.side,
            name=self.unit.name,
            x=self.x,
            y=self.y,
            hp=max(0, self.hp),
            max_hp=self.max_hp,
            shield=max(0, self.shield),
            ap=self.ap,
            effective_spd=self.effective_spd,
            slow_ticks=self.slow_ticks,
            burn_ticks=self.burn_ticks,
            alive=self.alive,
        )


def _is_connected(
    pillars: set[tuple[int, int]],
    start: tuple[int, int],
    goal: tuple[int, int],
) -> bool:
    if start in pillars or goal in pillars:
        return False
    visited = {start}
    queue = deque([start])
    while queue:
        cx, cy = queue.popleft()
        if (cx, cy) == goal:
            return True
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = cx + dx, cy + dy
            if 0 <= nx < GRID_SIZE and 0 <= ny < GRID_SIZE and (nx, ny) not in pillars and (nx, ny) not in visited:
                visited.add((nx, ny))
                queue.append((nx, ny))
    return False


def generate_terrain(
    seed: int,
    p1_pos: Optional[Position] = None,
    p2_pos: Optional[Position] = None,
) -> list[TerrainTile]:
    """Generate 2-3 tactical terrain tiles while guaranteeing path connectivity."""
    rng = random.Random(seed)
    forbidden: set[tuple[int, int]] = set()
    if p1_pos is not None:
        forbidden.add((p1_pos.x, p1_pos.y))
    if p2_pos is not None:
        forbidden.add((p2_pos.x, p2_pos.y))

    start = (p1_pos.x, p1_pos.y) if p1_pos is not None else (0, 2)
    goal = (p2_pos.x, p2_pos.y) if p2_pos is not None else (4, 2)

    # Prefer center-ish tactical lanes (cols 1..3) first, fallback to all valid cells
    candidates = [
        (x, y)
        for x in range(1, 4)
        for y in range(GRID_SIZE)
        if (x, y) not in forbidden
    ]
    if len(candidates) < 3:
        candidates = [
            (x, y)
            for x in range(GRID_SIZE)
            for y in range(GRID_SIZE)
            if (x, y) not in forbidden
        ]

    rng.shuffle(candidates)
    count = rng.choice([2, 3])
    desired_types = [TileType.PILLAR, TileType.LAVA, TileType.HEAL_SHRINE][:count]

    chosen: list[TerrainTile] = []
    pillars: set[tuple[int, int]] = set()

    for idx, ttype in enumerate(desired_types):
        if idx >= len(candidates):
            break
        cx, cy = candidates[idx]
        if ttype == TileType.PILLAR:
            test_pillars = pillars | {(cx, cy)}
            if _is_connected(test_pillars, start, goal):
                pillars.add((cx, cy))
                chosen.append(TerrainTile(x=cx, y=cy, type=TileType.PILLAR))
            else:
                fallback = rng.choice([TileType.LAVA, TileType.HEAL_SHRINE])
                chosen.append(TerrainTile(x=cx, y=cy, type=fallback))
        else:
            chosen.append(TerrainTile(x=cx, y=cy, type=ttype))

    return chosen


def _chebyshev(ax: int, ay: int, bx: int, by: int) -> int:
    return max(abs(ax - bx), abs(ay - by))


def _dijkstra_next_step(
    start: tuple[int, int],
    goal: tuple[int, int],
    tile_map: dict[tuple[int, int], TileType],
    blocked_unit_pos: tuple[int, int],
    rng: random.Random,
) -> Optional[tuple[int, int]]:
    """Find next 4-dir step toward goal, avoiding pillars and penalizing lava."""
    dist: dict[tuple[int, int], int] = {start: 0}
    parent: dict[tuple[int, int], Optional[tuple[int, int]]] = {start: None}
    pq: list[tuple[int, float, tuple[int, int]]] = [(0, 0.0, start)]

    while pq:
        cost, _, curr = heapq.heappop(pq)
        if curr == goal:
            break
        if cost > dist.get(curr, 10**9):
            continue
        cx, cy = curr
        dirs = [(1, 0), (-1, 0), (0, 1), (0, -1)]
        rng.shuffle(dirs)
        for dx, dy in dirs:
            nx, ny = cx + dx, cy + dy
            if not (0 <= nx < GRID_SIZE and 0 <= ny < GRID_SIZE):
                continue
            nxt = (nx, ny)
            ttype = tile_map.get(nxt, TileType.EMPTY)
            if ttype == TileType.PILLAR:
                continue
            if nxt == blocked_unit_pos and nxt != goal:
                continue
            step_cost = 5 if ttype == TileType.LAVA else 1
            new_cost = cost + step_cost
            if new_cost < dist.get(nxt, 10**9):
                dist[nxt] = new_cost
                parent[nxt] = curr
                heapq.heappush(pq, (new_cost, rng.random(), nxt))

    if goal not in parent:
        return None

    step = goal
    while parent.get(step) is not None and parent[step] != start:
        step = parent[step]  # type: ignore[assignment]
    if step == start or step == blocked_unit_pos:
        return None
    return step


def _choose_kite_step(
    actor: _FighterState,
    enemy: _FighterState,
    tile_map: dict[tuple[int, int], TileType],
    rng: random.Random,
) -> Optional[tuple[int, int]]:
    """For ranged units at distance 1, find a safe 1-tile step away from enemy."""
    best_score: Optional[tuple[int, int, float]] = None
    best_pos: Optional[tuple[int, int]] = None
    dirs = [(1, 0), (-1, 0), (0, 1), (0, -1)]
    rng.shuffle(dirs)
    for dx, dy in dirs:
        nx, ny = actor.x + dx, actor.y + dy
        if not (0 <= nx < GRID_SIZE and 0 <= ny < GRID_SIZE):
            continue
        if (nx, ny) == (enemy.x, enemy.y):
            continue
        ttype = tile_map.get((nx, ny), TileType.EMPTY)
        if ttype == TileType.PILLAR:
            continue
        new_dist = _chebyshev(nx, ny, enemy.x, enemy.y)
        if new_dist <= 1 or new_dist > actor.unit.rng:
            continue
        lava_penalty = -10 if ttype == TileType.LAVA else 0
        shrine_bonus = 2 if ttype == TileType.HEAL_SHRINE and actor.hp < actor.max_hp else 0
        score = (lava_penalty + shrine_bonus + new_dist, new_dist, rng.random())
        if best_score is None or score > best_score:
            best_score = score
            best_pos = (nx, ny)
    return best_pos


def _apply_damage(
    target: _FighterState,
    amount: int,
    use_shield: bool = True,
) -> tuple[int, int]:
    """Apply damage to target; return (hp_damage, shield_absorbed)."""
    absorbed = 0
    remaining = amount
    if use_shield and target.shield > 0:
        absorbed = min(target.shield, remaining)
        target.shield -= absorbed
        remaining -= absorbed
    hp_dmg = min(target.hp, remaining)
    target.hp = max(0, target.hp - remaining)
    return hp_dmg, absorbed


def _trigger_tile(
    fighter: _FighterState,
    tile_map: dict[tuple[int, int], TileType],
    shrine_charges: dict[tuple[int, int], int],
    events: list[BattleEvent],
    stats_healed: dict[Side, int],
    stats_shield: dict[Side, int],
) -> None:
    if fighter.hp <= 0:
        return
    pos = (fighter.x, fighter.y)
    ttype = tile_map.get(pos, TileType.EMPTY)
    if ttype == TileType.LAVA:
        _, absorbed = _apply_damage(fighter, 7, use_shield=True)
        stats_shield[fighter.side] += absorbed
        events.append(
            BattleEvent(
                type=BattleEventType.TILE_TRIGGER,
                actor=None,
                target=fighter.side,
                from_pos={"x": fighter.x, "y": fighter.y},
                to_pos={"x": fighter.x, "y": fighter.y},
                amount=7,
                shield_absorbed=absorbed,
                is_heavy=fighter.hp == 0,
                effect="burn",
                tile="lava",
                badge="LAVA -7",
                detail=f"{fighter.unit.name} took 7 lava damage.",
            )
        )
    elif ttype == TileType.HEAL_SHRINE and shrine_charges.get(pos, 0) > 0:
        shrine_charges[pos] -= 1
        healed = min(fighter.max_hp - fighter.hp, 8)
        fighter.hp += healed
        stats_healed[fighter.side] += healed
        events.append(
            BattleEvent(
                type=BattleEventType.TILE_TRIGGER,
                actor=None,
                target=fighter.side,
                from_pos={"x": fighter.x, "y": fighter.y},
                to_pos={"x": fighter.x, "y": fighter.y},
                amount=healed,
                tile="heal_shrine",
                effect="heal",
                badge=f"+{healed} HP" if healed > 0 else "FULL HP",
                detail=f"{fighter.unit.name} restored {healed} HP at a heal shrine.",
            )
        )


def _build_reason_hint(
    winner: Literal["p1", "p2", "draw"],
    win_method: str,
    p1: _FighterState,
    p2: _FighterState,
    damage_dealt: dict[Side, int],
    actions_taken: dict[Side, int],
    healed_total: dict[Side, int],
    shield_absorbed: dict[Side, int],
    lava_burn_kills: set[Side],
    slam_kills: set[Side],
) -> str:
    if winner == "draw":
        return "Deadlock! Neither champion blinked — tweak speed or range to break the tie."
    loser_side: Side = "p2" if winner == "p1" else "p1"
    w_state = p1 if winner == "p1" else p2
    l_state = p2 if winner == "p1" else p1

    if loser_side in lava_burn_kills:
        return "Arena lava and burn wore them down — try heal, shield, or knockback."
    if loser_side in slam_kills:
        return "Knockback slams crushed them — avoid pillars or forge higher HP."
    if win_method == "tick_cap_tiebreak":
        return "Stalemate hit sudden death — boost attack or knockback to break tanks."
    w_taken = max(1, damage_dealt[loser_side])
    l_taken = max(1, damage_dealt[winner])
    if w_state.unit.rng > l_state.unit.rng and l_taken > 0 and w_taken / l_taken < 0.55:
        return "Enemy range kited you — try higher speed, range, or slow."
    if actions_taken[winner] >= max(2, int(actions_taken[loser_side] * 1.5)):
        return "Enemy speed overwhelmed you — try slow or a bulky shield tank."
    if healed_total[winner] + shield_absorbed[winner] >= 15:
        return "Sustain outlasted your burst — forge higher attack or burn."
    return "Close duel! Adjust range, speed, or counter-effect for the next round."


def simulate_battle(
    p1_unit: Unit,
    p2_unit: Unit,
    p1_pos: Position,
    p2_pos: Position,
    terrain: list[TerrainTile],
    seed: int = 42,
) -> BattleResponse:
    """Run a deterministic 5x5 tick-by-tick combat simulation."""
    rng = random.Random(seed)
    p1 = _FighterState("p1", p1_unit, p1_pos)
    p2 = _FighterState("p2", p2_unit, p2_pos)
    fighters: dict[Side, _FighterState] = {"p1": p1, "p2": p2}

    tile_map: dict[tuple[int, int], TileType] = {
        (t.x, t.y): t.type for t in terrain if t.type != TileType.EMPTY
    }
    shrine_charges: dict[tuple[int, int], int] = {
        pos: 3 for pos, ttype in tile_map.items() if ttype == TileType.HEAL_SHRINE
    }

    damage_dealt: dict[Side, int] = {"p1": 0, "p2": 0}
    actions_taken: dict[Side, int] = {"p1": 0, "p2": 0}
    healed_total: dict[Side, int] = {"p1": 0, "p2": 0}
    shield_absorbed_total: dict[Side, int] = {"p1": 0, "p2": 0}
    lava_burn_kills: set[Side] = set()
    slam_kills: set[Side] = set()

    frames: list[Frame] = []

    start_events = [
        BattleEvent(
            type=BattleEventType.MATCH_START,
            badge="FIGHT!",
            detail=f"{p1.unit.name} vs {p2.unit.name} begins.",
        )
    ]
    for side in ("p1", "p2"):
        f = fighters[side]  # type: ignore[index]
        if f.shield > 0:
            start_events.append(
                BattleEvent(
                    type=BattleEventType.SHIELD_GAIN,
                    actor=f.side,
                    target=f.side,
                    amount=f.shield,
                    effect="shield",
                    badge=f"+{f.shield} SHIELD",
                    detail=f"{f.unit.name} starts with {f.shield} shield.",
                )
            )
    frames.append(
        Frame(
            frame_index=0,
            tick=0,
            events=start_events,
            hp_state={"p1": p1.snapshot(), "p2": p2.snapshot()},
        )
    )

    ticks_elapsed = 0
    for tick in range(1, MAX_TICKS + 1):
        ticks_elapsed = tick
        tick_events: list[BattleEvent] = []

        for f in (p1, p2):
            if f.alive:
                f.ap += f.effective_spd

        ready = [f for f in (p1, p2) if f.alive and f.ap >= 10]
        if len(ready) == 2:
            # Higher ap, then higher effective_spd, then seeded coin flip
            if p1.ap != p2.ap:
                ready.sort(key=lambda f: f.ap, reverse=True)
            elif p1.effective_spd != p2.effective_spd:
                ready.sort(key=lambda f: f.effective_spd, reverse=True)
            else:
                first_side = rng.choice(["p1", "p2"])
                ready = [fighters[first_side], fighters["p2" if first_side == "p1" else "p1"]]  # type: ignore[index]

        for actor in ready:
            enemy = p2 if actor.side == "p1" else p1
            if not actor.alive or not enemy.alive:
                continue

            actor.ap -= 10
            actions_taken[actor.side] += 1

            # Shield every 3rd own action
            if actor.unit.effect == EffectType.SHIELD and actions_taken[actor.side] % 3 == 0:
                gain = min(20 - actor.shield, 12)
                actor.shield += gain
                if gain > 0:
                    tick_events.append(
                        BattleEvent(
                            type=BattleEventType.SHIELD_GAIN,
                            actor=actor.side,
                            target=actor.side,
                            amount=gain,
                            effect="shield",
                            badge=f"+{gain} SHIELD",
                            detail=f"{actor.unit.name} gained {gain} shield.",
                        )
                    )

            dist = _chebyshev(actor.x, actor.y, enemy.x, enemy.y)
            moved = False

            if actor.unit.rng >= 2 and dist == 1:
                kite_pos = _choose_kite_step(actor, enemy, tile_map, rng)
                if kite_pos is not None:
                    old_pos = {"x": actor.x, "y": actor.y}
                    actor.x, actor.y = kite_pos
                    moved = True
                    tick_events.append(
                        BattleEvent(
                            type=BattleEventType.MOVE,
                            actor=actor.side,
                            from_pos=old_pos,
                            to_pos={"x": actor.x, "y": actor.y},
                            detail=f"{actor.unit.name} kites to ({actor.x}, {actor.y}).",
                        )
                    )
            elif dist > actor.unit.rng:
                nxt = _dijkstra_next_step(
                    (actor.x, actor.y),
                    (enemy.x, enemy.y),
                    tile_map,
                    (enemy.x, enemy.y),
                    rng,
                )
                if nxt is not None:
                    old_pos = {"x": actor.x, "y": actor.y}
                    actor.x, actor.y = nxt
                    moved = True
                    tick_events.append(
                        BattleEvent(
                            type=BattleEventType.MOVE,
                            actor=actor.side,
                            from_pos=old_pos,
                            to_pos={"x": actor.x, "y": actor.y},
                            detail=f"{actor.unit.name} advances to ({actor.x}, {actor.y}).",
                        )
                    )

            # Attack if in range
            dist = _chebyshev(actor.x, actor.y, enemy.x, enemy.y)
            if dist <= actor.unit.rng and enemy.hp > 0:
                actor.attack_count += 1
                is_empowered = actor.attack_count % 3 == 0
                dmg = math.ceil(actor.unit.atk * 1.35) if is_empowered else actor.unit.atk
                hp_dmg, absorbed = _apply_damage(enemy, dmg, use_shield=True)
                damage_dealt[actor.side] += hp_dmg + absorbed
                shield_absorbed_total[enemy.side] += absorbed
                is_heavy = is_empowered or dmg >= 14 or enemy.hp == 0

                tick_events.append(
                    BattleEvent(
                        type=BattleEventType.ATTACK,
                        actor=actor.side,
                        target=enemy.side,
                        from_pos={"x": actor.x, "y": actor.y},
                        to_pos={"x": enemy.x, "y": enemy.y},
                        amount=dmg,
                        shield_absorbed=absorbed,
                        is_heavy=is_heavy,
                        effect=actor.unit.effect.value if actor.unit.effect != EffectType.NONE else None,
                        badge=f"⚡ -{dmg}" if is_empowered else f"-{dmg}",
                        detail=(
                            f"{actor.unit.name} unleashed an Empowered Strike on {enemy.unit.name} for {dmg} ({absorbed} shielded)!"
                            if is_empowered
                            else f"{actor.unit.name} struck {enemy.unit.name} for {dmg} ({absorbed} shielded)."
                        ),
                    )
                )

                if actor.unit.effect == EffectType.HEAL and actor.hp > 0:
                    heal_amt = max(3, math.ceil(actor.unit.atk * 0.35))
                    actual_heal = min(actor.max_hp - actor.hp, heal_amt)
                    actor.hp += actual_heal
                    healed_total[actor.side] += actual_heal
                    if actual_heal > 0:
                        tick_events.append(
                            BattleEvent(
                                type=BattleEventType.HEAL,
                                actor=actor.side,
                                target=actor.side,
                                amount=actual_heal,
                                effect="heal",
                                badge=f"+{actual_heal} HP",
                                detail=f"{actor.unit.name} healed {actual_heal} HP.",
                            )
                        )

                if enemy.hp > 0:
                    if actor.unit.effect == EffectType.SLOW:
                        enemy.slow_ticks = 2
                        tick_events.append(
                            BattleEvent(
                                type=BattleEventType.EFFECT_APPLY,
                                actor=actor.side,
                                target=enemy.side,
                                effect="slow",
                                badge="SLOWED!",
                                detail=f"{enemy.unit.name} was slowed for 2 ticks.",
                            )
                        )
                    elif actor.unit.effect == EffectType.BURN:
                        enemy.burn_ticks = 3
                        tick_events.append(
                            BattleEvent(
                                type=BattleEventType.EFFECT_APPLY,
                                actor=actor.side,
                                target=enemy.side,
                                effect="burn",
                                badge="BURN!",
                                detail=f"{enemy.unit.name} was ignited for 3 ticks.",
                            )
                        )
                    elif actor.unit.effect == EffectType.KNOCKBACK:
                        dx = 0 if enemy.x == actor.x else (1 if enemy.x > actor.x else -1)
                        dy = 0 if enemy.y == actor.y else (1 if enemy.y > actor.y else -1)
                        nx, ny = enemy.x + dx, enemy.y + dy
                        if not (0 <= nx < GRID_SIZE and 0 <= ny < GRID_SIZE):
                            hp_slam, abs_slam = _apply_damage(enemy, 6, use_shield=True)
                            damage_dealt[actor.side] += hp_slam + abs_slam
                            shield_absorbed_total[enemy.side] += abs_slam
                            if enemy.hp == 0:
                                slam_kills.add(enemy.side)
                            tick_events.append(
                                BattleEvent(
                                    type=BattleEventType.KNOCKBACK,
                                    actor=actor.side,
                                    target=enemy.side,
                                    from_pos={"x": enemy.x, "y": enemy.y},
                                    to_pos={"x": enemy.x, "y": enemy.y},
                                    amount=6,
                                    shield_absorbed=abs_slam,
                                    is_heavy=True,
                                    effect="knockback",
                                    blocked=True,
                                    blocked_by="wall",
                                    badge="WALL -6",
                                    detail=f"{enemy.unit.name} slammed into the arena wall for 6 damage.",
                                )
                            )
                        elif tile_map.get((nx, ny)) == TileType.PILLAR:
                            hp_slam, abs_slam = _apply_damage(enemy, 8, use_shield=True)
                            damage_dealt[actor.side] += hp_slam + abs_slam
                            shield_absorbed_total[enemy.side] += abs_slam
                            if enemy.hp == 0:
                                slam_kills.add(enemy.side)
                            tick_events.append(
                                BattleEvent(
                                    type=BattleEventType.KNOCKBACK,
                                    actor=actor.side,
                                    target=enemy.side,
                                    from_pos={"x": enemy.x, "y": enemy.y},
                                    to_pos={"x": enemy.x, "y": enemy.y},
                                    amount=8,
                                    shield_absorbed=abs_slam,
                                    is_heavy=True,
                                    effect="knockback",
                                    blocked=True,
                                    blocked_by="pillar",
                                    badge="SLAM -8",
                                    detail=f"{enemy.unit.name} slammed into a pillar for 8 damage.",
                                )
                            )
                        else:
                            old_epos = {"x": enemy.x, "y": enemy.y}
                            enemy.x, enemy.y = nx, ny
                            tick_events.append(
                                BattleEvent(
                                    type=BattleEventType.KNOCKBACK,
                                    actor=actor.side,
                                    target=enemy.side,
                                    from_pos=old_epos,
                                    to_pos={"x": enemy.x, "y": enemy.y},
                                    amount=0,
                                    effect="knockback",
                                    blocked=False,
                                    badge="PUSH!",
                                    detail=f"{enemy.unit.name} was knocked back to ({enemy.x}, {enemy.y}).",
                                )
                            )
                            pre_hp = enemy.hp
                            _trigger_tile(enemy, tile_map, shrine_charges, tick_events, healed_total, shield_absorbed_total)
                            if pre_hp > 0 and enemy.hp == 0:
                                lava_burn_kills.add(enemy.side)

            # Actor ends action on terrain tile
            if moved or tile_map.get((actor.x, actor.y)) in (TileType.LAVA, TileType.HEAL_SHRINE):
                pre_hp = actor.hp
                _trigger_tile(actor, tile_map, shrine_charges, tick_events, healed_total, shield_absorbed_total)
                if pre_hp > 0 and actor.hp == 0:
                    lava_burn_kills.add(actor.side)

        # End-of-tick pipeline for all alive units
        for f in (p1, p2):
            if not f.alive:
                continue
            if f.burn_ticks > 0 and f.hp > 0:
                hp_burn, _ = _apply_damage(f, 5, use_shield=False)
                other_side: Side = "p2" if f.side == "p1" else "p1"
                damage_dealt[other_side] += hp_burn
                f.burn_ticks -= 1
                if f.hp == 0:
                    lava_burn_kills.add(f.side)
                tick_events.append(
                    BattleEvent(
                        type=BattleEventType.EFFECT_TICK,
                        target=f.side,
                        amount=5,
                        effect="burn",
                        badge="BURN -5",
                        detail=f"{f.unit.name} took 5 burn damage.",
                    )
                )
            if f.slow_ticks > 0:
                f.slow_ticks -= 1

        if tick >= 31:
            sd_dmg = 3 * (tick - 30)
            for f in (p1, p2):
                if f.alive and f.hp > 0:
                    _apply_damage(f, sd_dmg, use_shield=False)
                    tick_events.append(
                        BattleEvent(
                            type=BattleEventType.SUDDEN_DEATH,
                            target=f.side,
                            amount=sd_dmg,
                            tile="sudden_death",
                            badge=f"FEVER -{sd_dmg}",
                            detail=f"Obsidian Fever dealt {sd_dmg} sudden-death damage to {f.unit.name}.",
                        )
                    )

        for f in (p1, p2):
            if f.alive and f.hp <= 0:
                f.alive = False
                tick_events.append(
                    BattleEvent(
                        type=BattleEventType.DEATH,
                        target=f.side,
                        is_heavy=True,
                        badge="KO!",
                        detail=f"{f.unit.name} fell in battle.",
                    )
                )

        if tick_events:
            frames.append(
                Frame(
                    frame_index=len(frames),
                    tick=tick,
                    events=tick_events,
                    hp_state={"p1": p1.snapshot(), "p2": p2.snapshot()},
                )
            )

        if not p1.alive or not p2.alive:
            break

    # Determine winner & win_method
    winner: Literal["p1", "p2", "draw"]
    win_method: Literal["ko", "mutual_ko_tiebreak", "tick_cap_tiebreak", "draw"]

    if not p1.alive and not p2.alive:
        if damage_dealt["p1"] != damage_dealt["p2"]:
            winner = "p1" if damage_dealt["p1"] > damage_dealt["p2"] else "p2"
            win_method = "mutual_ko_tiebreak"
        else:
            s1 = healed_total["p1"] + shield_absorbed_total["p1"]
            s2 = healed_total["p2"] + shield_absorbed_total["p2"]
            if s1 != s2:
                winner = "p1" if s1 > s2 else "p2"
                win_method = "mutual_ko_tiebreak"
            else:
                winner = "draw"
                win_method = "draw"
    elif not p1.alive:
        winner = "p2"
        win_method = "ko"
    elif not p2.alive:
        winner = "p1"
        win_method = "ko"
    else:
        pct1 = p1.hp / p1.max_hp
        pct2 = p2.hp / p2.max_hp
        if not math.isclose(pct1, pct2, rel_tol=1e-9):
            winner = "p1" if pct1 > pct2 else "p2"
            win_method = "tick_cap_tiebreak"
        elif damage_dealt["p1"] != damage_dealt["p2"]:
            winner = "p1" if damage_dealt["p1"] > damage_dealt["p2"] else "p2"
            win_method = "tick_cap_tiebreak"
        elif p1.hp != p2.hp:
            winner = "p1" if p1.hp > p2.hp else "p2"
            win_method = "tick_cap_tiebreak"
        else:
            winner = "draw"
            win_method = "draw"

    reason_hint = _build_reason_hint(
        winner=winner,
        win_method=win_method,
        p1=p1,
        p2=p2,
        damage_dealt=damage_dealt,
        actions_taken=actions_taken,
        healed_total=healed_total,
        shield_absorbed=shield_absorbed_total,
        lava_burn_kills=lava_burn_kills,
        slam_kills=slam_kills,
    )

    return BattleResponse(
        seed=seed,
        terrain=terrain,
        p1_unit=p1_unit,
        p2_unit=p2_unit,
        frames=frames,
        winner=winner,
        win_method=win_method,
        reason_hint=reason_hint,
        stats=BattleStats(
            damage_dealt=damage_dealt,
            actions_taken=actions_taken,
            healed_total=healed_total,
            shield_absorbed_total=shield_absorbed_total,
            ticks_elapsed=ticks_elapsed,
        ),
    )
