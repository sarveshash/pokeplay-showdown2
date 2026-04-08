from __future__ import annotations

from contextlib import contextmanager

from sqlalchemy import Engine, create_engine, event, inspect, text
from sqlalchemy.orm import Session, sessionmaker

from bot.config import DATABASE_URL, ensure_runtime_dirs
from bot.db.models import Base


ensure_runtime_dirs()

engine_kwargs: dict[str, object] = {"future": True, "pool_pre_ping": True}
if DATABASE_URL.startswith("sqlite"):
    engine_kwargs["connect_args"] = {
        "timeout": 30,
        "check_same_thread": False,
    }

engine: Engine = create_engine(DATABASE_URL, **engine_kwargs)


@event.listens_for(engine, "connect")
def _sqlite_pragmas(dbapi_connection, _connection_record) -> None:
    if not DATABASE_URL.startswith("sqlite"):
        return
    try:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=30000")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.close()
    except Exception:
        return


SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False, class_=Session)


def init_database() -> None:
    Base.metadata.create_all(engine)
    if engine.dialect.name == "sqlite":
        with engine.begin() as connection:
            trainer_columns = {column["name"] for column in inspect(connection).get_columns("trainers")}
            if "current_location" not in trainer_columns:
                connection.execute(text("ALTER TABLE trainers ADD COLUMN current_location VARCHAR(96)"))
            if "last_safari_entered_at" not in trainer_columns:
                connection.execute(text("ALTER TABLE trainers ADD COLUMN last_safari_entered_at DATETIME"))
            if "gender" not in trainer_columns:
                connection.execute(text("ALTER TABLE trainers ADD COLUMN gender VARCHAR(16)"))
            if "sort_descending" not in trainer_columns:
                connection.execute(text("ALTER TABLE trainers ADD COLUMN sort_descending BOOLEAN DEFAULT 1 NOT NULL"))
            if "challenge_mode" not in trainer_columns:
                connection.execute(text("ALTER TABLE trainers ADD COLUMN challenge_mode VARCHAR(16) DEFAULT 'owned' NOT NULL"))
            if "challenge_generation" not in trainer_columns:
                connection.execute(text("ALTER TABLE trainers ADD COLUMN challenge_generation INTEGER DEFAULT 9 NOT NULL"))
            if "battle_visuals" not in trainer_columns:
                connection.execute(text("ALTER TABLE trainers ADD COLUMN battle_visuals BOOLEAN DEFAULT 0 NOT NULL"))
            if "trainer_level" not in trainer_columns:
                connection.execute(text("ALTER TABLE trainers ADD COLUMN trainer_level INTEGER DEFAULT 1 NOT NULL"))
            if "trainer_exp" not in trainer_columns:
                connection.execute(text("ALTER TABLE trainers ADD COLUMN trainer_exp INTEGER DEFAULT 0 NOT NULL"))
            if "total_wins" not in trainer_columns:
                connection.execute(text("ALTER TABLE trainers ADD COLUMN total_wins INTEGER DEFAULT 0 NOT NULL"))
            if "total_losses" not in trainer_columns:
                connection.execute(text("ALTER TABLE trainers ADD COLUMN total_losses INTEGER DEFAULT 0 NOT NULL"))
            if "total_caught" not in trainer_columns:
                connection.execute(text("ALTER TABLE trainers ADD COLUMN total_caught INTEGER DEFAULT 0 NOT NULL"))
            if "pending_move_learning" not in trainer_columns:
                connection.execute(text("ALTER TABLE trainers ADD COLUMN pending_move_learning TEXT"))
            if "daycare_state_json" not in trainer_columns:
                connection.execute(text("ALTER TABLE trainers ADD COLUMN daycare_state_json TEXT"))
            if "eggs_json" not in trainer_columns:
                connection.execute(text("ALTER TABLE trainers ADD COLUMN eggs_json TEXT"))
            if "shop_state_json" not in trainer_columns:
                connection.execute(text("ALTER TABLE trainers ADD COLUMN shop_state_json TEXT"))
            inventory_columns = {column["name"] for column in inspect(connection).get_columns("inventories")}
            if "pokecoins" in inventory_columns and "victory_points" not in inventory_columns:
                connection.execute(text("ALTER TABLE inventories RENAME COLUMN pokecoins TO victory_points"))
            elif "victory_points" not in inventory_columns:
                connection.execute(text("ALTER TABLE inventories ADD COLUMN victory_points INTEGER DEFAULT 0 NOT NULL"))
            if "league_points" not in inventory_columns:
                connection.execute(text("ALTER TABLE inventories ADD COLUMN league_points INTEGER DEFAULT 0 NOT NULL"))
            if "season_points" not in inventory_columns:
                connection.execute(text("ALTER TABLE inventories ADD COLUMN season_points INTEGER DEFAULT 0 NOT NULL"))
            if "special_balls_json" not in inventory_columns:
                connection.execute(text("ALTER TABLE inventories ADD COLUMN special_balls_json TEXT DEFAULT '{}' NOT NULL"))
            if "held_items_json" not in inventory_columns:
                connection.execute(text("ALTER TABLE inventories ADD COLUMN held_items_json TEXT DEFAULT '{}' NOT NULL"))
            if "tm_inventory_json" not in inventory_columns:
                connection.execute(text("ALTER TABLE inventories ADD COLUMN tm_inventory_json TEXT DEFAULT '{}' NOT NULL"))
            if "medicine_inventory_json" not in inventory_columns:
                connection.execute(text("ALTER TABLE inventories ADD COLUMN medicine_inventory_json TEXT DEFAULT '{}' NOT NULL"))
            if "key_items_json" not in inventory_columns:
                connection.execute(text("ALTER TABLE inventories ADD COLUMN key_items_json TEXT DEFAULT '{}' NOT NULL"))
            if "egg_energy" not in inventory_columns:
                connection.execute(text("ALTER TABLE inventories ADD COLUMN egg_energy INTEGER DEFAULT 100 NOT NULL"))
            owned_pokemon_columns = {column["name"] for column in inspect(connection).get_columns("owned_pokemon")}
            if "form_state_json" not in owned_pokemon_columns:
                connection.execute(text("ALTER TABLE owned_pokemon ADD COLUMN form_state_json TEXT"))


def clear_database() -> None:
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)


@contextmanager
def db_session() -> Session:
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
