# ⚔️ Eregion — Grand Obsidian Colosseum

> **AI-Forged 3D League Arena & Deterministic Auto-Battler** built for **Gemini 4 Sprints — Hyderabad Edition** *(Gaming Track)*.
>
> 🌐 **Live Demo (Cloud Run):** https://eregion-541514298905.asia-south1.run.app  
> 🎬 **Demo Video (YouTube):** https://youtu.be/20P2LSwUkHc

[![Watch Eregion Demo on YouTube](docs/eregion-demo-thumb.jpg)](https://youtu.be/20P2LSwUkHc)
*Click the banner above to watch the gameplay demo on YouTube.*

Describe **any** fighter in plain English — *"an angry goose that steals speed"*, *"a colossal mossy stone golem"*, or *"an obsidian shadow wyrm"* — and **`gemini-3.5-flash-lite`** compiles your prompt into a balanced 100-point champion with custom **`VisualDNA`**, distinct 3D animations, signature skills, and a custom **Ultimate `[R]`**, then drops you straight into a multi-tiered 3D WebGL Colosseum.

---

## ✨ Key Highlights

- **🧠 Gemini Structured Unit Forge & Counter-AI (`gemini-3.5-flash-lite`):**
  - Translates natural-language concepts into strict Pydantic v2 stats (`hp`, `atk`, `spd`, `rng`, `effect`, `primary_color`, `archetype`) validated and clamped to a **100-point competitive budget** (`validator.py`).
  - **Round 2–3 Counter-Forger:** Gemini analyzes your Round 1 unit & telemetry to forge thematic counter-rivals with custom battle taglines (`POST /random-rival`).
  - **Optional AI Portrait Endpoint (`POST /portrait`):** Non-blocking `gemini-3.1-flash-lite-image` portrait bust generator with bounded LRU caching and instant 3/4 3D rig snapshot fallback.
- **🎭 `VisualDNA` Hybrid 3D Character Pipeline (KayKit CC0 + Procedural Creatures):**
  - Humanoid classes (`knight`, `mage`, `assassin`, `golem`, `wraith`, `construct`) bind **KayKit CC0 rigged `.glb` characters** via `SkeletonUtils.clone()` + `THREE.AnimationMixer` (`Idle`, `Running`, `Attack`, `Spellcast`, `Hit`, `Death`), color-tinted with `visual_dna` accessories (wings, halo, crown, horns, floating runes, cape).
  - Non-humanoid prompts (`avian`, `serpent`, `quadruped`) spawn **bespoke procedural 3D creature rigs** with locomotion-specific animations (`flap` wing beats, 5-segment `slither`, 4-leg `prowl`).
- **🏛️ Grand 3-Layer Obsidian Colosseum & 5 Rotating Biomes:**
  - **No Two Rounds Repeat:** *Obsidian Caldera*, *Verdigris Ruins*, *Glacial Spire*, *Gilded Foundry*, and *Ashen Eclipse* — each with BFS-verified obstacle connectivity, procedural `CanvasTexture` floors, KayKit carved pillars/arches/banners/torches, volumetric light shafts, giant Eclipse Ring sky shader, and 18 `InstancedMesh` floating outer islands.
- **⚡ Tactical Combat, Random Zones & Moving Storm Ring:**
  - **Pre-Fight `VS` Splash Card:** Fighting-game split card with 3/4 portraits, score pips, horn sting, and `Space`/`Enter`/Click skip.
  - **Signature Ultimates `[R]`:** *Solar Cataclysm* (falling 3D meteors + 4s burn zone), *Aegis Judgment* (parabolic leap slam + `0.55s` stun + wall-slam knockback + `+90` shield), and *Shadow Execution* (3-clone blink + 3-hit crit execute).
  - **Dynamic Objectives:** Randomized **Hazard Craters** (`lava`/`frost`), **Wind/Haste Pads**, **Arcane Mana Wells**, **Power Flowers**, **Dragon Soul Orb**, and a **Moving Storm Ring** that drifts off-center across the arena.
  - **Hades/TFT-Style Tarot Augment Draft:** Pick **Silver / Gold / Prismatic** ability augments between rounds in Best-of-3 duels.
- **🔊 Pure Web Audio Engine (Zero External Audio Files):**
  - Master bus (`DynamicsCompressorNode`), ambient wind/ember bed, anvil forge clangs, brassy horns, wall-slam crunches, and `Sound: On/Off` chime confirmation.

---

## 🎮 Game Modes & Controls

| Mode | Description | Controls |
| :--- | :--- | :--- |
| **⚔️ vs AI (Default)** | Best-of-3 real-time 3D duel against a 5-state telegraphed AI FSM + between-round Augment Draft | `WASD` / `RMB` Move · `LMB`/`Q` Strike · `E` Skill · `Space` Dash · `R` Ult · `C` Camera (`Iso` / `Action`) |
| **👥 2P Hotseat (PvP)** | Same-keyboard local 3D duel with custom P1 & P2 Gemini champions | **P1:** `WASD` + `F/E/G/R` · **P2:** `Arrows` + `J/U/K/L` |
| **♟️ Auto-Battler (TFT)** | Deterministic 5×5 CTB combat simulation (`POST /battle`) replayed in 3D | Play / Pause / Step / `1×–2×` Speed |

---

## 🏗️ Architecture

```text
eregion-test/
├── main.py               # FastAPI server + CachedStaticFiles (.glb/.gltf MIME & caching)
├── models.py             # Pydantic v2 schemas (Unit, VisualDNA, BattleRequest, PortraitRequest)
├── validator.py          # Strict 100-point budget clamp & #RRGGBB sanitization
├── compiler.py           # gemini-3.5-flash-lite structured forge, keyword DNA guard, retry & LRU portrait cache
├── engine.py             # Deterministic 5x5 CTB auto-battler (Dijkstra pathing, wall slams, Obsidian Fever)
├── static/
│   ├── index.html        # Single-file Three.js 0.170.0 3D Colosseum, AssetManager, VFXSystem & Web Audio
│   └── assets/kaykit/    # Lightweight CC0 1.0 KayKit .glb rigs, dungeon props & texture atlases
├── scripts/
│   └── fetch_kaykit.py   # One-time sparse asset fetcher + manifest generator
├── tests/
│   ├── test_api.py
│   └── test_engine_compiler.py
├── Dockerfile
└── requirements.txt
```

---

## 🚀 Local Setup & Tests

```powershell
# 1. Create virtual environment & install dependencies
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 2. Configure Gemini API key
"GEMINI_API_KEY=your_api_key_here" | Out-File -Encoding utf8 .env

# 3. Run unit & API tests (12/12 passing)
pytest -v

# 4. Launch server
uvicorn main:app --reload --port 8080
```

Open **`http://localhost:8080`** to play.

---

## ☁️ Cloud Run Deployment

```powershell
gcloud run deploy eregion `
  --source . `
  --project YOUR_GCP_PROJECT_ID `
  --region asia-south1 `
  --allow-unauthenticated `
  --memory 1Gi `
  --cpu 1 `
  --quiet
```

---

## 📜 Credits & License

- **3D Models & Dungeon Props:** [KayKit CC0 1.0 Universal Packs](https://github.com/KayKit-Game-Assets) (*Character Pack Adventures 1.0*, *Skeletons 1.0*, *Dungeon Remastered 1.0*).
- Built with **FastAPI**, **Google GenAI SDK (`google-genai`)**, **Three.js (`0.170.0`)**, and **Web Audio API**.
