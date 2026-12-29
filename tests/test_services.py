"""The action for automations, the report and the texts."""

import json
from pathlib import Path
import re
from typing import Any

import pytest

from custom_components.mare_liberum.client import State
from custom_components.mare_liberum.const import DOMAIN
from custom_components.mare_liberum.diagnostics import (
    async_get_config_entry_diagnostics,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.setup import async_setup_component

from .common import MockConfigEntry
from .conftest import Door

HERE = Path(__file__).parent.parent / "custom_components" / DOMAIN


async def _ask(hass: HomeAssistant, **data: Any) -> dict[str, Any]:
    result = await hass.services.async_call(
        DOMAIN, "ask", data, blocking=True, return_response=True
    )
    assert isinstance(result, dict)
    return result


@pytest.mark.parametrize("options", [{"place": "Köln"}])
async def test_ask(hass: HomeAssistant, entry: MockConfigEntry, door: Door) -> None:
    """An automation gets the answer as data and as a sentence to speak."""
    assert await _ask(hass, question="Wann ist das nächste Rennen?", language="de") == {
        "state": "answered",
        "answer": "The Bahrain Grand Prix is on 14 March 2027.",
        "source": "Formula 1 (formula1.com)",
        "url": "https://formula1.com/x",
        "certain": True,
        "speech": (
            "The Bahrain Grand Prix is on 14 March 2027. "
            "Quelle: Formula 1 (formula1.com)."
        ),
    }
    assert door.asked[0]["place"] == "Köln"
    await _ask(hass, question="What is the weather like?", place="Bonn")
    assert door.asked[1]["place"] == "Bonn"
    assert door.asked[1]["language"] == "en"


async def test_nothing_found(
    hass: HomeAssistant, entry: MockConfigEntry, door: Door
) -> None:
    """An automation goes on and can say it."""
    door.says = [{"state": "not_found", "answer": None}]
    result = await _ask(hass, question="Who is it?")
    assert result["state"] == "not_found"
    assert result["answer"] is None
    assert result["speech"] == "I did not find an answer to that."


async def test_trouble(hass: HomeAssistant, entry: MockConfigEntry, door: Door) -> None:
    """A server that is away and an extension that is not set up are errors."""
    door.says = [500]
    with pytest.raises(HomeAssistantError) as err:
        await _ask(hass, question="Who is it?")
    assert err.value.translation_key == "unreachable"
    assert await hass.config_entries.async_unload(entry.entry_id)
    with pytest.raises(ServiceValidationError) as err:
        await _ask(hass, question="Who is it?")
    assert err.value.translation_key == "not_set_up"


@pytest.mark.parametrize("options", [{"place": "Köln", "assist_tool": True}])
async def test_report(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """A report says nothing of the place and holds no question."""
    assert await async_setup_component(hass, "diagnostics", {})
    report = await async_get_config_entry_diagnostics(hass, entry)
    assert "Köln" not in json.dumps(report, ensure_ascii=False)
    assert report["options"]["assist_tool"] is True


def _flat(data: dict[str, Any], prefix: str = "") -> dict[str, str]:
    out: dict[str, str] = {}
    for key, value in data.items():
        if isinstance(value, dict):
            out |= _flat(value, f"{prefix}{key}.")
        else:
            out[f"{prefix}{key}"] = value
    return out


def test_every_language_says_the_same() -> None:
    """No text is missing in a language, and each fills in the same."""
    english = _flat(json.loads((HERE / "translations/en.json").read_text("utf-8")))
    for state in State:
        assert state is State.ANSWERED or f"common.{state.value}" in english
    for path in (HERE / "translations").glob("*.json"):
        other = _flat(json.loads(path.read_text("utf-8")))
        assert other.keys() == english.keys(), path.name
        for key, text in english.items():
            assert set(re.findall(r"{\w+}", text)) == set(
                re.findall(r"{\w+}", other[key])
            ), f"{path.name} {key}"
