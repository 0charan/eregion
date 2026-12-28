from __future__ import annotations

import mimetypes
import random
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from compiler import MODEL_NAME, CompilerError, compile_rival_unit, compile_unit, generate_portrait
from engine import BattleResponse, generate_terrain, simulate_battle
from models import (
    BattleRequest,
    ForgeRequest,
    ForgeResponse,
    PortraitRequest,
    PortraitResponse,
    Position,
    TerrainTile,
    TileType,
    Unit,
)

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
INDEX_HTML = STATIC_DIR / "index.html"

mimetypes.add_type("model/gltf-binary", ".glb")
mimetypes.add_type("model/gltf+json", ".gltf")


class CachedStaticFiles(StaticFiles):
    async def get_response(self, path: str, scope):
        response = await super().get_response(path, scope)
        if response.status_code == 200 and "assets/kaykit/" in path.replace("\\", "/"):
            response.headers["Cache-Control"] = "public, max-age=86400, immutable"
        return response


app = FastAPI(title="Eregion", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

if STATIC_DIR.exists():
    app.mount("/static", CachedStaticFiles(directory=str(STATIC_DIR)), name="static")


class RivalRequest(BaseModel):
    player_unit: Optional[Unit] = None
    round_num: int = Field(default=1, ge=1, le=3)
    last_hint: Optional[str] = None


class RivalResponse(BaseModel):
    unit: Unit
    points_used: int = Field(ge=0, le=100)
    was_clamped: bool = False
    warnings: list[str] = Field(default_factory=list)
    tagline: str


class BattleRoundRequest(BattleRequest):
    terrain: Optional[list[TerrainTile]] = None


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "model": MODEL_NAME}


@app.get("/")
def serve_index() -> FileResponse:
    if not INDEX_HTML.exists():
        raise HTTPException(status_code=404, detail="Frontend not built yet.")
    return FileResponse(INDEX_HTML)


@app.get("/terrain")
def get_terrain(seed: Optional[int] = Query(default=None)) -> dict:
    resolved_seed = seed if seed is not None else random.randint(1, 999_999)
    terrain = generate_terrain(resolved_seed)
    return {
        "seed": resolved_seed,
        "terrain": [t.model_dump() for t in terrain],
    }


@app.post("/forge", response_model=ForgeResponse)
def forge_unit(req: ForgeRequest) -> ForgeResponse:
    try:
        res = compile_unit(req.prompt)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except CompilerError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    return ForgeResponse(
        unit=res.unit,
        points_used=res.points_used,
        was_clamped=res.was_clamped,
        warnings=res.warnings,
    )


@app.post("/random-rival", response_model=RivalResponse)
def random_rival(req: RivalRequest) -> RivalResponse:
    try:
        res, tagline = compile_rival_unit(
            player_unit=req.player_unit,
            round_num=req.round_num,
            last_hint=req.last_hint,
        )
    except CompilerError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    return RivalResponse(
        unit=res.unit,
        points_used=res.points_used,
        was_clamped=res.was_clamped,
        warnings=res.warnings,
        tagline=tagline,
    )


@app.post("/portrait", response_model=PortraitResponse)
def forge_portrait(req: PortraitRequest) -> PortraitResponse:
    return generate_portrait(req)


@app.post("/battle", response_model=BattleResponse)
def run_battle(req: BattleRoundRequest) -> BattleResponse:
    p1_pos = req.p1_start or Position(x=0, y=2)
    p2_pos = req.p2_start or Position(x=4, y=2)

    if p1_pos.x not in (0, 1):
        raise HTTPException(status_code=400, detail="p1_start must be in deployment columns 0 or 1.")
    if p2_pos.x not in (3, 4):
        raise HTTPException(status_code=400, detail="p2_start must be in deployment columns 3 or 4.")
    if p1_pos.x == p2_pos.x and p1_pos.y == p2_pos.y:
        raise HTTPException(status_code=400, detail="p1_start and p2_start cannot overlap.")

    seed = req.seed if req.seed is not None else random.randint(1, 999_999)
    terrain = req.terrain if req.terrain is not None else generate_terrain(seed, p1_pos, p2_pos)

    pillars = {(t.x, t.y) for t in terrain if t.type == TileType.PILLAR}
    if (p1_pos.x, p1_pos.y) in pillars:
        raise HTTPException(status_code=400, detail="p1_start cannot be placed on a pillar.")
    if (p2_pos.x, p2_pos.y) in pillars:
        raise HTTPException(status_code=400, detail="p2_start cannot be placed on a pillar.")

    return simulate_battle(
        p1_unit=req.unit1,
        p2_unit=req.unit2,
        p1_pos=p1_pos,
        p2_pos=p2_pos,
        terrain=terrain,
        seed=seed,
    )
