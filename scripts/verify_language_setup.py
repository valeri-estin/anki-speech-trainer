#!/usr/bin/env python3
"""Verify the explicit language setup flow with a temporary real Anki collection."""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from anki_speech_trainer.language_practice import FIELD_NAMES  # noqa: E402
from anki_speech_trainer.language_setup import (  # noqa: E402
    apply_language_setup,
    plan_language_setup,
)


class TemporaryAddonManager:
    """Keep the test configuration in memory instead of an Anki user profile."""

    def __init__(self) -> None:
        self.config = {
            "enabled": True,
            "notetype_mappings": [
                {
                    "notetype_name": "Basic",
                    "answer_field": "Back",
                    "alternatives_field": "",
                }
            ],
        }

    def getConfig(self, _addon_package: str) -> dict:
        return self.config

    def writeConfig(self, _addon_package: str, config: dict) -> None:
        self.config = config


def main() -> int:
    from anki.collection import Collection

    with tempfile.TemporaryDirectory(prefix="anki-speech-trainer-language-setup-") as directory:
        collection = Collection(str(Path(directory) / "verification.anki2"))
        try:
            manager = TemporaryAddonManager()
            plan = plan_language_setup(collection, manager.config, "Russisch", "ru")
            result = apply_language_setup(collection, manager, "anki_speech_trainer", plan)
            if result.note_type_name != "Russisch Practice":
                raise ValueError("unexpected_result")
            cloned = collection.models.by_name(result.note_type_name)
            if cloned is None:
                raise ValueError("missing_notetype")
            if [field["name"] for field in cloned["flds"]] != list(FIELD_NAMES):
                raise ValueError("unexpected_cloned_fields")
            for template in cloned["tmpls"]:
                expected_deck = f"Russisch::{template['name']}"
                if template["did"] != collection.decks.id(expected_deck, create=False):
                    raise ValueError("unexpected_deck_override")
                if "italien" in template["qfmt"].casefold():
                    raise ValueError("language_specific_copy")
            if manager.config["notetype_mappings"][-1] != plan.mapping:
                raise ValueError("unexpected_mapping")
            if collection.note_count() != 0:
                raise ValueError("unexpected_notes_created")
            repeated = plan_language_setup(collection, manager.config, "Russisch", "ru")
            if not repeated.already_created:
                raise ValueError("repeat_setup_not_recognized")
        except (OSError, ValueError) as exc:
            print(str(exc), file=sys.stderr)
            return 1
        finally:
            collection.close()
    print("Language setup is valid.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
