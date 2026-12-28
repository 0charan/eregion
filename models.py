from __future__ import annotations

from enum import Enum
from typing import Literal, Optional
from pydantic import BaseModel, Field


class EffectType(str, Enum):
    NONE = "none"
    SLOW = "slow"
    BURN = "burn"
    HEAL = "heal"
    KNOCKBACK = "knockback"
    SHIELD = "shield"


class TileType(str, Enum):
    EMPTY = "empty"
    LAVA = "lava"
    HEAL_SHRINE = "heal_shrine"
    PILLAR = "pillar"


class Position(BaseModel):
    x: int = Field(ge=0, le=4, description="Column index on 5x5 grid (0-4)")
    y: int = Field(ge=0, le=4, description="Row index on 5x5 grid (0-4)")


class TerrainTile(BaseModel):
    x: int = Field(ge=0, le=4)
    y: int = Field(ge=0, le=4)
    type: TileType


class UnitVisuals(BaseModel):
    silhouette: Literal["humanoid", "beast", "avian", "golem", "spectral", "serpentine", "construct"] = "humanoid"
    head_feature: Literal["beak", "horns", "crown", "hood", "visor", "halo", "tusks", "flame"] = "visor"
    weapon: Literal["blade", "staff", "bow", "hammer", "claws", "orbs", "shield", "spear"] = "blade"
    back_feature: Literal["none", "wings", "cape", "spikes", "runes", "banner", "tail"] = "none"
    secondary_color: str = Field(default="#C9A449", description="6-digit hex #RRGGBB")
    aura_style: Literal["ember", "frost", "void", "gold", "storm", "verdancy"] = "gold"
    animation_style: Literal["float", "stomp", "dash", "prowl"] = "stomp"


class VisualDNA(BaseModel):
    body_plan: Literal[
        "avian", "golem", "quadruped", "serpent", "wraith",
        "construct", "mage", "knight", "assassin"
    ] = "knight"
    scale: float = Field(default=1.0, ge=0.8, le=1.65)
    head_type: Literal[
        "beak", "horned_helm", "crown", "hood", "skull",
        "crest", "visor", "halo", "jaws"
    ] = "visor"
    weapon_type: Literal[
        "staff", "greatsword", "daggers", "hammer", "bow",
        "claws", "orb_ring", "shield_spear", "none"
    ] = "greatsword"
    back_type: Literal[
        "wings", "cape", "floating_runes", "spikes", "tail",
        "thrusters", "none"
    ] = "none"
    locomotion: Literal[
        "flap", "stomp", "hover", "prowl", "slither", "stride"
    ] = "stride"
    primary_color: str = "#D4AF37"
    secondary_color: str = "#94A3B8"
    emissive_color: str = "#F5DC8E"
    material_style: Literal[
        "stone", "metallic", "obsidian", "ethereal", "organic", "ember"
    ] = "metallic"
    feature_note: str = Field(default="armored arena duelist", max_length=60)


class Unit(BaseModel):
    name: str = Field(..., min_length=1, max_length=40, description="Unit title")
    hp: int = Field(..., ge=20, le=120, description="Hit points (20-120)")
    atk: int = Field(..., ge=5, le=35, description="Attack damage per hit (5-35)")
    spd: int = Field(..., ge=1, le=10, description="Action speed (1-10)")
    rng: int = Field(..., ge=1, le=4, description="Attack range in tiles (1-4)")
    effect: EffectType = Field(default=EffectType.NONE, description="Special combat effect")
    archetype: str = Field(..., min_length=1, max_length=30, description="Combat role, e.g. vanguard, pyromancer")
    primary_color: str = Field(..., description="6-digit hex color, e.g. #D4AF37")
    visuals: Optional[UnitVisuals] = None
    visual_dna: Optional[VisualDNA] = None


class PortraitRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=60)
    prompt: str = Field(default="", max_length=300)
    primary_color: str = "#C9A449"
    secondary_color: str = "#181D2B"
    silhouette: str = "humanoid"
    head_feature: str = "visor"
    weapon: str = "blade"


class PortraitResponse(BaseModel):
    portrait_url: Optional[str] = None
    cached: bool = False
    fallback: bool = False


class ForgeRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=300, description="Player unit concept")


class ForgeResponse(BaseModel):
    unit: Unit
    points_used: int = Field(ge=0, le=100)
    was_clamped: bool = False
    warnings: list[str] = Field(default_factory=list)


class BattleRequest(BaseModel):
    unit1: Unit
    unit2: Unit
    p1_start: Position | None = None
    p2_start: Position | None = None
    seed: int | None = None
    best_of: int = Field(default=3, ge=1, le=5)
