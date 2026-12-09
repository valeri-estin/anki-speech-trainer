"""Safe, explicit creation of one language-specific practice setup.

The review path remains read-only. This module is called only from a user-initiated
Tools-menu dialog after a preview and confirmation. It performs small, local Anki
collection changes without touching existing cards, notes, deck options, or scheduling.
"""

from __future__ import annotations

import re
from copy import deepcopy
from dataclasses import dataclass
from typing import Any

from .language_practice import FIELD_NAMES, build_notetype
from .localization import language_from_config, text

_LANGUAGE_CODES = frozenset("""
    en zh de es ru ko fr ja pt tr pl ca nl ar sv it id hi fi vi he uk el ms cs ro da hu ta
    no th ur hr bg lt la mi ml cy sk te fa lv bn sr az sl kn et mk br eu is hy ne mn bs kk
    sq sw gl mr pa si km sn yo so af oc ka be tg sd gu am yi lo uz fo ht ps tk nn mt sa lb
    my bo tl mg as tt haw ln ha ba jw su yue
""".split())
_CONTROL_CHARACTERS = re.compile(r"[\x00-\x1f\x7f]")
_SKILL_NAMES = ("Recognition", "Speaking", "Writing", "Listening")


class LanguageSetupError(ValueError):
    """A safe, user-facing validation or setup failure."""


@dataclass(frozen=True)
class LanguageSetupPlan:
    """Validated, non-mutating description shown before collection changes."""

    display_name: str
    language_code: str
    note_type_name: str
    deck_names: tuple[str, ...]
    configuration: dict[str, Any]
    already_created: bool = False

    @property
    def mapping(self) -> dict[str, str]:
        return {
            "notetype_name": self.note_type_name,
            "card_template_name": "Speaking",
            "language": self.language_code,
            "answer_field": "Target",
            "alternatives_field": "SpokenAlternatives",
        }


@dataclass(frozen=True)
class LanguageSetupResult:
    """The exact objects created by a successful setup."""

    note_type_name: str
    deck_names: tuple[str, ...]
    language_code: str


def plan_language_setup(
    collection: Any,
    config: object,
    display_name: object,
    language_code: object,
) -> LanguageSetupPlan:
    """Validate a setup request without changing the collection or configuration."""
    name = _validated_display_name(display_name)
    code = _validated_language_code(language_code)
    if not isinstance(config, dict):
        raise LanguageSetupError(text("error.invalid_config"))
    ui_language = language_from_config(config)

    note_type_name = f"{name} Practice"
    deck_names = tuple(f"{name}::{skill}" for skill in _SKILL_NAMES)
    model = collection.models.by_name(note_type_name)
    decks = [collection.decks.by_name(name) for name in deck_names]
    mappings = config.get("notetype_mappings", [])
    if not isinstance(mappings, list):
        raise LanguageSetupError(text("error.invalid_mappings", ui_language))
    plan = LanguageSetupPlan(name, code, note_type_name, deck_names, config)
    if model is not None:
        templates = model["tmpls"]
        if (
            all(decks)
            and tuple(field["name"] for field in model["flds"]) == FIELD_NAMES
            and tuple(template["name"] for template in templates) == _SKILL_NAMES
            and all(template["did"] == deck["id"] for template, deck in zip(templates, decks))
            and plan.mapping in mappings
        ):
            return LanguageSetupPlan(name, code, note_type_name, deck_names, config, True)
        raise LanguageSetupError(text("error.note_type_exists", ui_language, name=note_type_name))
    for deck_name, deck in zip(deck_names, decks, strict=True):
        if deck is not None:
            raise LanguageSetupError(text("error.deck_exists", ui_language, name=deck_name))

    if any(
        isinstance(mapping, dict) and mapping.get("notetype_name") == note_type_name
        for mapping in mappings
    ):
        raise LanguageSetupError(text("error.mapping_exists", ui_language, name=note_type_name))

    updated_config = deepcopy(config)
    updated_config["notetype_mappings"] = [*mappings, plan.mapping]
    return LanguageSetupPlan(name, code, note_type_name, deck_names, updated_config)


def apply_language_setup(
    collection: Any,
    addon_manager: Any,
    addon_package: str,
    plan: LanguageSetupPlan,
) -> LanguageSetupResult:
    """Apply a previously reviewed plan and roll back only newly created objects on failure."""
    original = addon_manager.getConfig(addon_package) or {}
    plan = plan_language_setup(collection, original, plan.display_name, plan.language_code)
    if plan.already_created:
        return LanguageSetupResult(plan.note_type_name, plan.deck_names, plan.language_code)
    locale = language_from_config(original)
    created_deck_ids: list[int] = []
    created_model_id = None
    saving = False
    try:
        if collection.decks.by_name(plan.display_name) is None:
            created_deck_ids.append(collection.decks.id(plan.display_name))
        deck_ids = {}
        for skill, name in zip(_SKILL_NAMES, plan.deck_names, strict=True):
            identifier = collection.decks.id(name)
            created_deck_ids.append(identifier)
            deck_ids[skill] = identifier
        model = build_notetype(collection.models, plan.note_type_name, deck_ids)
        collection.models.add_dict(model)
        stored = collection.models.by_name(plan.note_type_name)
        if stored is None:
            raise LanguageSetupError(text("error.new_type_missing", locale))
        created_model_id = int(stored["id"])
        saving = True
        addon_manager.writeConfig(addon_package, plan.configuration)
    except Exception as exc:
        rollback_failed = False
        if saving:
            try:
                if addon_manager.getConfig(addon_package) != original:
                    addon_manager.writeConfig(addon_package, original)
            except Exception:
                rollback_failed = True
        if created_model_id is not None:
            try:
                collection.models.remove(created_model_id)
            except Exception:
                rollback_failed = True
        for identifier in reversed(created_deck_ids):
            try:
                collection.decks.remove([identifier])
            except Exception:
                rollback_failed = True
        key = "error.rollback_failed" if rollback_failed else "error.setup_failed"
        raise LanguageSetupError(text(key, locale)) from exc
    return LanguageSetupResult(plan.note_type_name, plan.deck_names, plan.language_code)


def _validated_display_name(value: object) -> str:
    if not isinstance(value, str):
        raise LanguageSetupError(text("error.invalid_language_name"))
    name = " ".join(value.split())
    if not name or len(name) > 80 or "::" in name or _CONTROL_CHARACTERS.search(value) is not None:
        raise LanguageSetupError(text("error.invalid_language_name"))
    return name


def _validated_language_code(value: object) -> str:
    code = value.strip().lower() if isinstance(value, str) else ""
    if code not in _LANGUAGE_CODES:
        raise LanguageSetupError(text("error.invalid_language_code"))
    return code
