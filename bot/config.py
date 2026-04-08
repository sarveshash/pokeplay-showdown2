from __future__ import annotations

import os
from pathlib import Path


def _load_simple_env_file(path: Path) -> None:
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


BOT_DIR = Path(__file__).resolve().parent
PROJECT_DIR = BOT_DIR.parent
_load_simple_env_file(PROJECT_DIR / ".env")

RUNTIME_DIR = BOT_DIR / "runtime"
SHOWDOWN_DIR = PROJECT_DIR / "server" / "pokemon-showdown"
SESSION_PATH = RUNTIME_DIR / "showdown_telegram_bot"
LEGACY_SQLITE_PATH = RUNTIME_DIR / "showdown_bot.sqlite3"

DATA_DIR = BOT_DIR / "game" / "data"
IMPORTED_DATA_DIR = DATA_DIR / "imported"
STARTERS_PATH = DATA_DIR / "starters.json"
REGIONS_PATH = DATA_DIR / "regions.json"
GENERATOR_DEFAULTS_PATH = DATA_DIR / "generator_defaults.json"
CATCH_SETTINGS_PATH = DATA_DIR / "catch_settings.json"
ENCOUNTER_POOLS_PATH = DATA_DIR / "encounter_pools.json"
SAFARI_POOLS_PATH = DATA_DIR / "safari_pools.json"
SPECIES_CATCH_RATES_PATH = DATA_DIR / "species_catch_rates.json"
RARITY_WEIGHTS_PATH = DATA_DIR / "rarity_weights.json"
SPECIES_REFERENCE_PATH = IMPORTED_DATA_DIR / "species_reference.json"
GROWTH_DATA_PATH = IMPORTED_DATA_DIR / "growth_data.json"
BASE_STATS_PATH = IMPORTED_DATA_DIR / "base_stats.json"
MOVE_INFO_PATH = IMPORTED_DATA_DIR / "move_info.json"
EXP_CHART_PATH = IMPORTED_DATA_DIR / "exp_chart.json"
EVOLUTION_CHAINS_PATH = IMPORTED_DATA_DIR / "evolution_chains.json"
SHINY_ART_PATH = IMPORTED_DATA_DIR / "shiny_art.json"
POKEDEX_REGIONS_PATH = IMPORTED_DATA_DIR / "pokedex_regions.json"
TM_DATA_PATH = IMPORTED_DATA_DIR / "tms.json"
TM_PRICES_PATH = IMPORTED_DATA_DIR / "tm_prices.json"
STONES_PATH = IMPORTED_DATA_DIR / "stones.json"
REGION_LOCATIONS_PATH = IMPORTED_DATA_DIR / "region_locations.json"
LOCATION_ENCOUNTERS_PATH = IMPORTED_DATA_DIR / "location_encounters.json"
POKECHAIN_PATH = DATA_DIR / "pokechain.json"

DEFAULT_RANDOM_BATTLE_FORMAT = os.getenv("SHOWDOWN_PVP_RANDOM_FORMAT", "gen9randombattle")
DEFAULT_RPG_BATTLE_FORMAT = os.getenv("SHOWDOWN_RPG_FORMAT", "gen9fullgimmicknationaldex")


def _first_env(*keys: str, default: str = "") -> str:
    for key in keys:
        value = os.getenv(key)
        if value is not None and value.strip():
            return value.strip()
    return default


def _normalize_database_url(url: str) -> str:
    normalized = url.strip()
    if normalized.startswith("postgres://"):
        return "postgresql+psycopg://" + normalized[len("postgres://") :]
    if normalized.startswith("postgresql://") and not normalized.startswith("postgresql+"):
        return "postgresql+psycopg://" + normalized[len("postgresql://") :]
    return normalized


DATABASE_URL = _normalize_database_url(
    _first_env("DATABASE_URL", "PG_URI", default="postgresql+psycopg://postgres:postgres@localhost:5432/pokeplay_showdown")
)

TELEGRAM_API_ID = _first_env("TELEGRAM_API_ID")
TELEGRAM_API_HASH = _first_env("TELEGRAM_API_HASH")
TELEGRAM_BOT_TOKEN = _first_env("TELEGRAM_BOT_TOKEN", "BOT_TOKEN")


def ensure_runtime_dirs() -> None:
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    IMPORTED_DATA_DIR.mkdir(parents=True, exist_ok=True)


def load_api_id() -> int:
    if not TELEGRAM_API_ID:
        raise RuntimeError("Missing TELEGRAM_API_ID in environment or .env.")
    return int(TELEGRAM_API_ID)


def load_api_hash() -> str:
    if not TELEGRAM_API_HASH:
        raise RuntimeError("Missing TELEGRAM_API_HASH in environment or .env.")
    return TELEGRAM_API_HASH


def load_bot_token() -> str:
    if not TELEGRAM_BOT_TOKEN:
        raise RuntimeError("Missing TELEGRAM_BOT_TOKEN in environment or .env.")
    return TELEGRAM_BOT_TOKEN
