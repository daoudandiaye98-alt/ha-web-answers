"""The sentences around an answer, in every language."""

import json
from pathlib import Path
import re

import pytest

from custom_components.mare_liberum.client import Answer, State
from custom_components.mare_liberum.words import async_get_words, say
from homeassistant.core import HomeAssistant

from .common import MockConfigEntry

TRANSLATIONS = Path(__file__).parent.parent / (
    "custom_components/mare_liberum/translations"
)
LANGUAGES = sorted(path.stem for path in TRANSLATIONS.glob("*.json"))


def _shape(value: object) -> object:
    """Return the keys of a translation, and the names it leaves open."""
    if isinstance(value, dict):
        return {key: _shape(text) for key, text in value.items()}
    return sorted(re.findall(r"\{(\w+)\}", str(value)))


def _read(language: str) -> dict[str, object]:
    return json.loads((TRANSLATIONS / f"{language}.json").read_text("utf-8"))


@pytest.mark.parametrize("language", LANGUAGES)
def test_no_language_misses_a_sentence(language: str) -> None:
    """Every language says all that English says."""
    assert _shape(_read(language)) == _shape(_read("en"))


@pytest.mark.parametrize("language", LANGUAGES)
async def test_every_end_has_words(
    hass: HomeAssistant, entry: MockConfigEntry, language: str
) -> None:
    """However a question ends, there is a sentence for it in that language."""
    words = await async_get_words(hass, f"{language}-XX")
    own = _read(language)["common"]
    for state in State:
        if state is not State.ANSWERED:
            assert say(words, Answer(state=state), {}) == own[state.value]
    unsure = Answer(state=State.ANSWERED, text="42", source="Wikidata", certain=False)
    assert "42" in say(words, unsure, {})
    assert "Wikidata" in say(words, unsure, {})
    assert "Wikidata" not in say(words, unsure, {"say_source": False})


async def test_unknown_language_speaks_english(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """A language without sentences of its own gets the English ones."""
    words = await async_get_words(hass, "eo")
    assert words["moment"] == "Let me look that up."
