from __future__ import annotations

import time
import asyncio
import sys
from pathlib import Path
import logging
from collections import defaultdict, deque

logging.basicConfig(
    format='[%(levelname) 5s/%(asctime)s] %(name)s: %(message)s',
    level=logging.INFO
)
logger = logging.getLogger("PokemonBot")

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from telethon import TelegramClient, events

from bot.battle.service import BattleService
from bot.config import (
    SESSION_PATH,
    ensure_runtime_dirs,
    load_api_hash,
    load_api_id,
    load_bot_token,
)
from bot.db.session import init_database ,db_session
from bot.game.services.generator import PokemonGeneratorService
from bot.game.services.trainer import TrainerGameService
from telethon import TelegramClient, events, Button
from telethon.events import StopPropagation

async def main() -> None:
    ensure_runtime_dirs()
    init_database()

    client = TelegramClient(str(SESSION_PATH), load_api_id(), load_api_hash())
    battle_service = BattleService(client)
    game_service = TrainerGameService(PokemonGeneratorService(), battle_service)
    battle_service.attach_encounter_service(game_service.encounters)

    # =================================================================
    # GLOBAL AUTH MIDDLEWARE (COMMAND INTERCEPTOR)
    # =================================================================
    @client.on(events.NewMessage(pattern=r"^/.*"))  # <-- FIXED REGEX HERE
    async def auth_interceptor(event):
        # Safety check to ignore messages without a sender
        if not event.sender_id:
            return

        with db_session() as session:
            from bot.db.repositories import TrainerRepository
            trainers = TrainerRepository(session)
            trainer = trainers.get_by_telegram_user_id(event.sender_id)
            
            is_start_command = event.raw_text.lower().startswith("/start")

            if not trainer:
                # If they have no profile, they MUST use /start AND it MUST be in a private DM.
                # If either of those is false, block them and send the DM link.
                if not (is_start_command and event.is_private):
                    me = await client.get_me()
                    url = f"https://t.me/{me.username}?start=start"
                    
                    await event.respond(
                        "⚠️ **Trainer Profile Not Found**\n\n"
                        "Your Pokémon journey hasn't started yet! Please start the bot in my DMs to pick your first partner.",
                        buttons=[[Button.url("🚀 Start Adventure", url)]],
                        parse_mode="md"
                    )
                    # This completely halts execution so the real command never runs
                    raise StopPropagation
    # =================================================================

    # --- ALL YOUR COMMAND HANDLERS ---
    client.add_event_handler(game_service.on_start, events.NewMessage(pattern=r"^/start(?:@\w+)?(?:\s+.+)?$"))
    client.add_event_handler(game_service.on_help, events.NewMessage(pattern=r"^/help(?:@\w+)?$"))
    client.add_event_handler(game_service.on_starter, events.NewMessage(pattern=r"^/starter(?:@\w+)?$"))
    client.add_event_handler(game_service.on_my_pokemons, events.NewMessage(pattern=r"^/mypokemons(?:@\w+)?$"))
    client.add_event_handler(game_service.on_myteam, events.NewMessage(pattern=r"^/myteam(?:@\w+)?$"))
    client.add_event_handler(game_service.on_display, events.NewMessage(pattern=r"^/display(?:@\w+)?(?:\s+\S+)?$"))
    client.add_event_handler(game_service.on_sort, events.NewMessage(pattern=r"^/sort(?:@\w+)?(?:\s+\S+)?$"))
    client.add_event_handler(game_service.on_mybag, events.NewMessage(pattern=r"^/mybag(?:@\w+)?$"))
    client.add_event_handler(game_service.on_box, events.NewMessage(pattern=r"^/box(?:@\w+)?(?:\s+\d+)?$"))
    client.add_event_handler(game_service.on_equip_items, events.NewMessage(pattern=r"^/equip_items(?:@\w+)?$"))
    client.add_event_handler(game_service.on_equip_items, events.NewMessage(pattern=r"^/equip_item(?:@\w+)?$"))
    client.add_event_handler(game_service.on_train, events.NewMessage(pattern=r"^/train(?:@\w+)?$"))
    client.add_event_handler(game_service.on_breed, events.NewMessage(pattern=r"^/breed(?:@\w+)?$"))
    client.add_event_handler(game_service.on_breeddata, events.NewMessage(pattern=r"^/breeddata(?:@\w+)?$"))
    client.add_event_handler(game_service.on_incubate, events.NewMessage(pattern=r"^/incubate(?:@\w+)?$"))
    client.add_event_handler(game_service.on_forcecomplete, events.NewMessage(pattern=r"^/forcecomplete(?:@\w+)?$"))
    client.add_event_handler(game_service.on_mycard, events.NewMessage(pattern=r"^/mycard(?:@\w+)?$"))
    client.add_event_handler(game_service.on_mochi, events.NewMessage(pattern=r"^/mochi(?:@\w+)?(?:\s+.+)?$"))
    client.add_event_handler(game_service.on_candy, events.NewMessage(pattern=r"^/candy(?:@\w+)?(?:\s+.+)?$"))
    client.add_event_handler(game_service.on_feather, events.NewMessage(pattern=r"^/feather(?:@\w+)?(?:\s+.+)?$"))
    client.add_event_handler(game_service.on_maxsoup, events.NewMessage(pattern=r"^/maxsoup(?:@\w+)?(?:\s+.+)?$"))
    client.add_event_handler(game_service.on_formchange, events.NewMessage(pattern=r"^/formchange(?:@\w+)?$"))
    client.add_event_handler(game_service.on_travel, events.NewMessage(pattern=r"^/travel(?:@\w+)?$"))
    client.add_event_handler(game_service.on_dexnav, events.NewMessage(pattern=r"^/dexnav(?:@\w+)?(?:\s+.+)?$"))
    client.add_event_handler(game_service.on_create, events.NewMessage(pattern=r"^/create(?:@\w+)?(?:\s+.+)?$"))
    client.add_event_handler(game_service.on_deletefac, events.NewMessage(pattern=r"^/deletefac(?:@\w+)?(?:\s+.+)?$"))
    client.add_event_handler(game_service.on_setgc, events.NewMessage(pattern=r"^/setgc(?:@\w+)?$"))
    client.add_event_handler(game_service.on_myfac, events.NewMessage(pattern=r"^/myfac(?:@\w+)?$"))
    client.add_event_handler(game_service.on_faclb, events.NewMessage(pattern=r"^/faclb(?:@\w+)?$"))
    client.add_event_handler(game_service.on_join, events.NewMessage(pattern=r"^/join(?:@\w+)?$"))
    client.add_event_handler(game_service.on_leave, events.NewMessage(pattern=r"^/leave(?:@\w+)?$"))
    client.add_event_handler(game_service.on_fac_link, events.NewMessage(pattern=r"^/fac_link(?:@\w+)?$"))
    client.add_event_handler(game_service.on_kick_member, events.NewMessage(pattern=r"^/kick_member(?:@\w+)?(?:\s+.+)?$"))
    client.add_event_handler(game_service.on_facpromote, events.NewMessage(pattern=r"^/facpromote(?:@\w+)?$"))
    client.add_event_handler(game_service.on_facdemote, events.NewMessage(pattern=r"^/facdemote(?:@\w+)?$"))
    client.add_event_handler(game_service.on_setpfp, events.NewMessage(pattern=r"^/setpfp(?:@\w+)?(?:\s+.+)?$"))
    client.add_event_handler(game_service.on_setname, events.NewMessage(pattern=r"^/setname(?:@\w+)?(?:\s+.+)?$"))
    client.add_event_handler(game_service.on_fac_deposit, events.NewMessage(pattern=r"^/fac_deposit(?:@\w+)?(?:\s+\d+)?$"))
    client.add_event_handler(game_service.on_fac_deposit, events.NewMessage(pattern=r"^/facdeposit(?:@\w+)?(?:\s+\d+)?$"))
    client.add_event_handler(game_service.on_pokechain, events.NewMessage(pattern=r"^/pokechain(?:@\w+)?(?:\s+.+)?$"))
    client.add_event_handler(game_service.on_joinpc, events.NewMessage(pattern=r"^/joinpc(?:@\w+)?$"))
    client.add_event_handler(game_service.on_open, events.NewMessage(pattern=r"^/open(?:@\w+)?$"))
    client.add_event_handler(game_service.on_close, events.NewMessage(pattern=r"^/close(?:@\w+)?$"))
    client.add_event_handler(game_service.on_hunt, events.NewMessage(pattern=r"^/hunt(?:@\w+)?$"))
    client.add_event_handler(game_service.on_autohunt, events.NewMessage(pattern=r"^/autohunt(?:@\w+)?(?:\s+\d+)?$"))
    client.add_event_handler(game_service.on_safari, events.NewMessage(pattern=r"^/safari(?:@\w+)?$"))
    client.add_event_handler(game_service.on_sreset, events.NewMessage(pattern=r"^/sreset(?:@\w+)?$"))
    client.add_event_handler(battle_service.on_gym_command, events.NewMessage(pattern=r"^/gym(?:@\w+)?$"))
    client.add_event_handler(game_service.on_stats, events.NewMessage(pattern=r"^/stats(?:@\w+)?(?:\s+.+)?$"))
    client.add_event_handler(game_service.on_add, events.NewMessage(pattern=r"^/add(?:@\w+)?(?:\s+.+)?$"))
    client.add_event_handler(game_service.on_listmoveid, events.NewMessage(pattern=r"^/listmoveid(?:@\w+)?(?:\s+.+)?$"))
    client.add_event_handler(game_service.on_addballs, events.NewMessage(pattern=r"^/addballs(?:@\w+)?(?:\s+.+)?$"))
    client.add_event_handler(game_service.on_addallitem, events.NewMessage(pattern=r"^/addallitem(?:@\w+)?(?:\s+\d+)?$"))
    client.add_event_handler(game_service.on_clear_db, events.NewMessage(pattern=r"^/cleardb(?:@\w+)?$"))
    client.add_event_handler(game_service.on_shop, events.NewMessage(pattern=r"^/shop(?:@\w+)?$"))
    client.add_event_handler(game_service.on_send, events.NewMessage(pattern=r"^/send(?:@\w+)?(?:\s+\d+)?$"))
    client.add_event_handler(game_service.on_trade, events.NewMessage(pattern=r"^/trade(?:@\w+)?$"))
    client.add_event_handler(game_service.on_buy, events.NewMessage(pattern=r"^/buy(?:@\w+)?(?:\s+.+)?$"))
    client.add_event_handler(game_service.on_sell, events.NewMessage(pattern=r"^/sell(?:@\w+)?(?:\s+.+)?$"))
    client.add_event_handler(game_service.on_addvp, events.NewMessage(pattern=r"^/addvp(?:@\w+)?$"))
    client.add_event_handler(game_service.on_addsp, events.NewMessage(pattern=r"^/sp(?:@\w+)?$"))
    client.add_event_handler(game_service.on_addlp, events.NewMessage(pattern=r"^/addlp(?:@\w+)?$"))
    client.add_event_handler(game_service.on_rankup, events.NewMessage(pattern=r"^/rankup(?:@\w+)?(?:\s+[+-]?\d+)?$"))
    client.add_event_handler(game_service.on_resetrank, events.NewMessage(pattern=r"^/resetrank(?:@\w+)?$"))
    client.add_event_handler(game_service.on_battlepass, events.NewMessage(pattern=r"^/battlepass(?:@\w+)?$"))
    client.add_event_handler(battle_service.on_exit_command, events.NewMessage(pattern=r"^/exit(?:@\w+)?$"))
    client.add_event_handler(
        game_service.on_private_text,
        events.NewMessage(func=lambda e: bool(e.is_private and e.raw_text and not e.raw_text.startswith("/"))),
    )
    client.add_event_handler(
        game_service.on_group_text,
        events.NewMessage(func=lambda e: bool((not e.is_private) and e.raw_text and not e.raw_text.startswith("/"))),
    )
    client.add_event_handler(battle_service.on_challenge_command, events.NewMessage(pattern=r"^/challenge(?:@\w+)?$"))
    client.add_event_handler(battle_service.on_battle_stats_command, events.NewMessage(pattern=r"^/battle_stats(?:@\w+)?$"))
    client.add_event_handler(battle_service.on_test_battle_image_command, events.NewMessage(pattern=r"^/trstbimage(?:@\w+)?(?:\s+.+)?$"))

    # =================================================================
    # MASTER INLINE BUTTON PROTECTOR AND DISPATCHER
    # =================================================================
    callback_click_history: dict[int, deque[float]] = defaultdict(deque)
    callback_block_until: dict[int, float] = {}
    FLOOD_WINDOW_SECONDS = 1.0
    FLOOD_BURST_LIMIT = 5
    FLOOD_BLOCK_SECONDS = 1.0

    async def on_callback(event: events.CallbackQuery.Event) -> None:
        if event.sender_id is not None:
            now = asyncio.get_running_loop().time()

            # 1. Apply temporary block only after real burst/flood activity.
            if now < callback_block_until.get(event.sender_id, 0.0):
                await event.answer("Loading... Please wait.", alert=False)
                return

            # 2. Track clicks in a short rolling window.
            history = callback_click_history[event.sender_id]
            while history and (now - history[0]) > FLOOD_WINDOW_SECONDS:
                history.popleft()
            history.append(now)

            # 3. Trigger flood protection only when rapid spam is detected.
            if len(history) >= FLOOD_BURST_LIMIT:
                callback_block_until[event.sender_id] = now + FLOOD_BLOCK_SECONDS
                history.clear()
                await event.answer("Loading... Please wait.", alert=False)
                return

            # 4. Global Auth Check for Buttons
            with db_session() as session:
                from bot.db.repositories import TrainerRepository
                trainers = TrainerRepository(session)
                if not trainers.get_by_telegram_user_id(event.sender_id):
                    me = await client.get_me()
                    url = f"https://t.me/{me.username}?start=start"
                    
                    # Send a toast alert telling them why it failed
                    await event.answer("Start the bot first!", alert=True)
                    
                    # Optionally, drop a new message in the chat with the start button
                    await client.send_message(
                        event.chat_id,
                        "You must create a Trainer Profile before interacting with this menu.",
                        buttons=[[Button.url("🚀 Start Bot", url)]]
                    )
                    return # Stop processing the button click

        # 5. Pass the event to your game services
        if await game_service.handle_callback(event):
            return
        if await battle_service.handle_callback(event):
            return
            
        await event.answer("Unknown button.", alert=True)

    # Register the master dispatcher
    client.add_event_handler(on_callback, events.CallbackQuery)
    # =================================================================

    await client.start(bot_token=load_bot_token())
    game_service.start_background_tasks()
    me = await client.get_me()
    print(f"Bot is running as @{me.username or 'unknown_bot'}")
    await client.run_until_disconnected()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n🛑 Bot stopped.")
