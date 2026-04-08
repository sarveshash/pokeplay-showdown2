from __future__ import annotations
import asyncio
import json
from typing import Any

from telethon import Button
from telethon.events import CallbackQuery, NewMessage
from telethon.tl.types import User
from telethon.utils import get_display_name

from bot.bridge.showdown_bridge import ShowdownBridgeError
from bot.db.models import OwnedPokemon
from bot.db.repositories import InventoryRepository, PokemonRepository, TrainerRepository, pokemon_display_label
from bot.db.session import db_session
from bot.game.fusion import effective_species, has_form_state, lookup_species_name
from bot.game.services.generator import PokemonGeneratorService
from bot.game.services.pokemon_data import PokemonDataService
from bot.telegram_helpers import safe_event_edit


def display_name(user: User | None, fallback: str = "Trainer") -> str:
    if not user:
        return fallback
    value = get_display_name(user).strip()
    return value or fallback


class PokemonStatsService:
    def __init__(
        self,
        data_service: PokemonDataService,
        generator: PokemonGeneratorService | None = None,
        battle_service: Any | None = None,
    ) -> None:
        self.data = data_service
        self.generator = generator
        self.battle_service = battle_service
        self.encounter_service = None

    def attach_encounter_service(self, encounter_service: Any) -> None:
        self.encounter_service = encounter_service

    async def on_stats(self, event: NewMessage.Event) -> None:
        query = event.raw_text.split(maxsplit=1)[1].strip() if len(event.raw_text.split(maxsplit=1)) > 1 else ""
        if not query:
            await event.respond("Use /stats pokemonname.")
            return

        sender = await event.get_sender()
        selected: OwnedPokemon | None = None
        response_text: str | None = None
        response_buttons = None
        with db_session() as session:
            trainers = TrainerRepository(session)
            pokemons = PokemonRepository(session)
            trainer = trainers.ensure_trainer(
                telegram_user_id=event.sender_id,
                username=getattr(sender, "username", None),
                display_name=display_name(sender),
            )
            matches = pokemons.find_by_query(trainer, query)
            if not matches:
                response_text = f"No owned Pokemon matched '{query}'."
            elif len(matches) == 1:
                selected = matches[0]
                session.expunge(selected)
            else:
                response_text = self.selection_text(query, trainer.display_mode, matches)
                response_buttons = self.selection_buttons(matches)
        if response_text is not None:
            await self._respond_with_reply(event, response_text, buttons=response_buttons)
            return
        if selected is not None:
            await self.send_stats_card(event, selected, page="summary")
            return

    async def handle_callback(self, event: CallbackQuery.Event) -> bool:
        data = event.data.decode("utf-8")
        if not data.startswith("pstats:"):
            return False

        parts = data.split(":")
        action = parts[1]

        if action == "pick" and len(parts) == 3:
            pokemon_id = int(parts[2])
            pokemon = await self.fetch_owned(event, pokemon_id)
            if pokemon is None:
                await event.answer("That Pokemon is no longer available.", alert=True)
                return True
            if not await safe_event_edit(event, f"Showing stats for {pokemon.species}.", buttons=None):
                await event.answer("That stats card was already opened.")
                return True
            await self.send_stats_card(event, pokemon, page="summary")
            await event.answer()
            return True

        if action == "page" and len(parts) == 4:
            pokemon = await self.fetch_owned(event, int(parts[2]))
            if pokemon is None:
                await event.answer("That Pokemon is no longer available.", alert=True)
                return True
            await self.edit_stats_card(event, pokemon, page=parts[3])
            await event.answer()
            return True

        if action == "evolve" and len(parts) == 4:
            await self.evolve_pokemon(event, int(parts[2]), parts[3])
            return True

        if action == "removeitem" and len(parts) == 3:
            await self.remove_held_item(event, int(parts[2]))
            return True

        if action == "release" and len(parts) == 3:
            pokemon = await self.fetch_owned(event, int(parts[2]))
            if pokemon is None:
                await event.answer("That Pokemon is no longer available.", alert=True)
                return True
            if has_form_state(pokemon):
                await event.answer("Unfuse or reset this Pokemon's form before releasing it.", alert=True)
                return True
            await safe_event_edit(
                event,
                f"Release {effective_species(pokemon)}?\nThis cannot be undone.",
                buttons=[
                    [
                        Button.inline("Confirm Release", data=f"pstats:releaseconfirm:{pokemon.id}".encode("utf-8")),
                        Button.inline("Back", data=f"pstats:page:{pokemon.id}:summary".encode("utf-8")),
                    ]
                ],
            )
            await event.answer()
            return True

        if action == "releaseconfirm" and len(parts) == 3:
            sender = await event.get_sender()
            result_text: str | None = None
            with db_session() as session:
                trainers = TrainerRepository(session)
                pokemons = PokemonRepository(session)
                trainer = trainers.ensure_trainer(
                    telegram_user_id=event.sender_id,
                    username=getattr(sender, "username", None),
                    display_name=display_name(sender),
                )
                pokemon = pokemons.get_owned_pokemon(trainer, int(parts[2]))
                if pokemon is None:
                    await event.answer("That Pokemon is no longer available.", alert=True)
                    return True
                if has_form_state(pokemon):
                    await event.answer("Unfuse or reset this Pokemon's form before releasing it.", alert=True)
                    return True
                if pokemon.unreleasable:
                    await event.answer("This Pokemon cannot be released.", alert=True)
                    return True
                species = pokemon.species
                pokemons.delete_owned_pokemon(pokemon)
                result_text = f"{species} was released."
            if result_text is not None:
                await safe_event_edit(event, result_text, buttons=None)
                await event.answer("Pokemon released.")
                return True

        await event.answer("Unknown stats action.", alert=True)
        return True

    async def fetch_owned(self, event: CallbackQuery.Event, pokemon_id: int) -> OwnedPokemon | None:
        sender = await event.get_sender()
        with db_session() as session:
            trainers = TrainerRepository(session)
            pokemons = PokemonRepository(session)
            trainer = trainers.ensure_trainer(
                telegram_user_id=event.sender_id,
                username=getattr(sender, "username", None),
                display_name=display_name(sender),
            )
            pokemon = pokemons.get_owned_pokemon(trainer, pokemon_id)
            if pokemon is None:
                return None
            session.expunge(pokemon)
            return pokemon

    def selection_text(self, query: str, display_mode: str, matches: list[OwnedPokemon]) -> str:
        lines = [f"Check stats of '{query}'", ""]
        for index, pokemon in enumerate(matches[:12], start=1):
            lines.append(f"{index}. {pokemon_display_label(pokemon, display_mode)}")
        return "\n".join(lines)

    def selection_buttons(self, matches: list[OwnedPokemon]) -> list[list[Button]]:
        buttons = [
            Button.inline(str(index), data=f"pstats:pick:{pokemon.id}".encode("utf-8"))
            for index, pokemon in enumerate(matches[:12], start=1)
        ]
        return [buttons[index:index + 4] for index in range(0, len(buttons), 4)]

    def evolution_buttons(self, pokemon: OwnedPokemon, *, region_id: str | None = None) -> list[list[Button]]:
        choices = self.data.eligible_evolution_choices(pokemon, region_id=region_id)
        if not choices:
            return []
        buttons = [
            Button.inline(
                str(choice["species"]),
                data=f"pstats:evolve:{pokemon.id}:{choice['target_key']}".encode("utf-8"),
            )
            for choice in choices
        ]
        return [buttons[index:index + 4] for index in range(0, len(buttons), 4)]

    def stats_buttons(
        self,
        pokemon: OwnedPokemon,
        current_page: str = "summary",
        *,
        region_id: str | None = None,
    ) -> list[list[Button]]:
        tabs = [
            ("ivevs", "IV/EVs"),
            ("moves", "Moves"),
            ("item", "Item"),
            ("evolve", "Evolve"),
            ("stats", "Stats"),
        ]

        nav_buttons: list[Button] = []
        for page_id, label in tabs:
            if page_id == current_page:
                nav_buttons.append(Button.inline("Main", data=f"pstats:page:{pokemon.id}:summary".encode("utf-8")))
            else:
                nav_buttons.append(Button.inline(label, data=f"pstats:page:{pokemon.id}:{page_id}".encode("utf-8")))

        release_btn = Button.inline("Release", data=f"pstats:release:{pokemon.id}".encode("utf-8"))
        rows = [
            nav_buttons[0:3],
            nav_buttons[3:5] + [release_btn],
        ]
        if current_page == "item" and pokemon.item:
            rows.append([Button.inline("Remove Held Item", data=f"pstats:removeitem:{pokemon.id}".encode("utf-8"))])
        if current_page == "evolve":
            rows.extend(self.evolution_buttons(pokemon, region_id=region_id))
        return rows

    def page_text(self, pokemon: OwnedPokemon, page: str, *, region_id: str | None = None) -> str:
        if page == "ivevs":
            return self.data.iv_evs_text(pokemon)
        if page == "moves":
            return self.data.moves_page_text(pokemon)
        if page == "item":
            return self.data.item_page_text(pokemon)
        if page == "evolve":
            return self.data.evolution_page_text(pokemon, region_id=region_id)
        if page == "stats":
            return self.data.stats_page_text(pokemon)
        return self.data.summary_text(pokemon)

    async def _current_region(self, event: NewMessage.Event | CallbackQuery.Event) -> str | None:
        sender = await event.get_sender()
        with db_session() as session:
            trainers = TrainerRepository(session)
            trainer = trainers.ensure_trainer(
                telegram_user_id=event.sender_id,
                username=getattr(sender, "username", None),
                display_name=display_name(sender),
            )
            return str(trainer.current_region or "").strip() or None

    def _busy_reason(self, user_id: int) -> str | None:
        if self.battle_service is not None:
            reason = self.battle_service.pvp_lock_reason(user_id)
            if reason:
                return reason
            reason = self.battle_service.encounter_lock_reason(user_id)
            if reason:
                return reason
        if self.encounter_service is not None and self.encounter_service.active_by_user.get(user_id) is not None:
            return "Finish your current encounter before evolving a Pokemon."
        return None

    def _group_reply_target(self, event: NewMessage.Event | CallbackQuery.Event) -> int | None:
        if not isinstance(event, NewMessage.Event):
            return None
        if event.is_private:
            return None
        message = getattr(event, "message", None)
        return getattr(message, "id", None) or getattr(event, "id", None)

    async def _respond_with_reply(
        self,
        event: NewMessage.Event | CallbackQuery.Event,
        text: str,
        *,
        buttons=None,
        parse_mode: str | None = None,
        file=None,
    ) -> None:
        kwargs: dict[str, Any] = {"buttons": buttons}
        if parse_mode is not None:
            kwargs["parse_mode"] = parse_mode
        if file is not None:
            kwargs["file"] = file

        reply_to = self._group_reply_target(event)
        if reply_to is not None:
            try:
                await event.respond(text, reply_to=reply_to, **kwargs)
                return
            except Exception:
                pass
        await event.respond(text, **kwargs)

    async def send_stats_card(self, event: NewMessage.Event | CallbackQuery.Event, pokemon: OwnedPokemon, *, page: str) -> None:
        region_id = await self._current_region(event)
        text = self.page_text(pokemon, page, region_id=region_id)
        buttons = self.stats_buttons(pokemon, page, region_id=region_id)
        for candidate in self.data.artwork_candidates(lookup_species_name(effective_species(pokemon)), shiny=pokemon.shiny):
            try:
                await self._respond_with_reply(event, text, file=candidate, buttons=buttons, parse_mode="md")
                return
            except Exception:
                continue
        await self._respond_with_reply(event, text, buttons=buttons, parse_mode="md")

    async def edit_stats_card(self, event: CallbackQuery.Event, pokemon: OwnedPokemon, *, page: str) -> None:
        region_id = await self._current_region(event)
        await safe_event_edit(
            event,
            self.page_text(pokemon, page, region_id=region_id),
            buttons=self.stats_buttons(pokemon, page, region_id=region_id),
            parse_mode="md",
        )

    async def send_evolution_result(
        self,
        event: CallbackQuery.Event,
        pokemon: OwnedPokemon,
        *,
        previous_species: str,
    ) -> None:
        text = f"{previous_species} evolved into {effective_species(pokemon)}!"
        buttons = self.stats_buttons(pokemon, "summary")
        for candidate in self.data.artwork_candidates(lookup_species_name(effective_species(pokemon)), shiny=pokemon.shiny):
            try:
                await event.respond(text, file=candidate, buttons=buttons)
                return
            except Exception:
                continue
        await event.respond(text, buttons=buttons)

    async def evolve_pokemon(self, event: CallbackQuery.Event, pokemon_id: int, target_key: str) -> None:
        if self.generator is None:
            await event.answer("Evolution is not configured right now.", alert=True)
            return

        busy_reason = self._busy_reason(event.sender_id)
        if busy_reason:
            await event.answer(busy_reason, alert=True)
            return

        sender = await event.get_sender()
        evolved_pokemon: OwnedPokemon | None = None
        previous_species = ""

        try:
            with db_session() as session:
                trainers = TrainerRepository(session)
                pokemons = PokemonRepository(session)
                trainer = trainers.ensure_trainer(
                    telegram_user_id=event.sender_id,
                    username=getattr(sender, "username", None),
                    display_name=display_name(sender),
                )
                pokemon = pokemons.get_owned_pokemon(trainer, pokemon_id)
                if pokemon is None:
                    await event.answer("That Pokemon is no longer available.", alert=True)
                    return
                if has_form_state(pokemon):
                    await event.answer("Unfuse or reset this Pokemon's form before evolving it.", alert=True)
                    return

                choice = self.data.evolution_choice(pokemon, target_key, region_id=trainer.current_region)
                if choice is None:
                    await event.answer("That evolution path is no longer available.", alert=True)
                    return
                if not bool(choice.get("ready")):
                    await event.answer(str(choice.get("status_text") or "That Pokemon is not ready to evolve."), alert=True)
                    return

                previous_species = pokemon.species
                generated = await self.generator.generate_pokemon(
                    species=str(choice["species"]),
                    level=int(pokemon.level),
                    region=str(pokemon.origin_region),
                    source_kind=str(pokemon.source_kind),
                    friendship=int(pokemon.friendship),
                    shiny=bool(pokemon.shiny),
                    item=str(pokemon.item or ""),
                    untradeable=bool(pokemon.untradeable),
                    unreleasable=bool(pokemon.unreleasable),
                    ivs={
                        "hp": int(pokemon.iv_hp),
                        "atk": int(pokemon.iv_atk),
                        "def": int(pokemon.iv_def),
                        "spa": int(pokemon.iv_spa),
                        "spd": int(pokemon.iv_spd),
                        "spe": int(pokemon.iv_spe),
                    },
                    evs={
                        "hp": int(pokemon.ev_hp),
                        "atk": int(pokemon.ev_atk),
                        "def": int(pokemon.ev_def),
                        "spa": int(pokemon.ev_spa),
                        "spd": int(pokemon.ev_spd),
                        "spe": int(pokemon.ev_spe),
                    },
                    moves=list(json.loads(pokemon.moves_json)),
                    nature=str(pokemon.nature),
                    ability=str(pokemon.ability),
                    gender=str(pokemon.gender or ""),
                    tera_type=str(pokemon.tera_type or ""),
                )
                pokemons.evolve_owned_pokemon(pokemon, generated)
                session.expunge(pokemon)
                evolved_pokemon = pokemon
        except ShowdownBridgeError as exc:
            await event.answer(str(exc), alert=True)
            return

        if evolved_pokemon is None:
            await event.answer("Evolution failed.", alert=True)
            return

        await safe_event_edit(event, f"{previous_species} is evolving...", buttons=None)
        await asyncio.sleep(1)
        try:
            await event.delete()
        except Exception:
            pass
        await self.send_evolution_result(event, evolved_pokemon, previous_species=previous_species)
        await event.answer(f"{evolved_pokemon.species} joined the team.")

    async def remove_held_item(self, event: CallbackQuery.Event, pokemon_id: int) -> None:
        busy_reason = self._busy_reason(event.sender_id)
        if busy_reason:
            await event.answer(busy_reason, alert=True)
            return

        sender = await event.get_sender()
        updated_pokemon: OwnedPokemon | None = None
        removed_item = ""

        with db_session() as session:
            trainers = TrainerRepository(session)
            inventories = InventoryRepository(session)
            pokemons = PokemonRepository(session)
            trainer = trainers.ensure_trainer(
                telegram_user_id=event.sender_id,
                username=getattr(sender, "username", None),
                display_name=display_name(sender),
            )
            pokemon = pokemons.get_owned_pokemon(trainer, pokemon_id)
            if pokemon is None:
                await event.answer("That Pokemon is no longer available.", alert=True)
                return
            removed_item = str(pokemon.item or "").strip()
            if not removed_item:
                await event.answer("That Pokemon is not holding an item.", alert=True)
                return

            inventories.add_item(trainer, removed_item)
            pokemon.item = ""
            pokemons.sync_packed_set(pokemon, self.data)
            session.expunge(pokemon)
            updated_pokemon = pokemon

        if updated_pokemon is None:
            await event.answer("Could not remove the held item.", alert=True)
            return

        await self.edit_stats_card(event, updated_pokemon, page="item")
        await event.answer(f"Removed {removed_item}.")
