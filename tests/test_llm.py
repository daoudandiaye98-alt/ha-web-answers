"""The tool of a language model."""

from typing import Any

import probatio
import pytest

from custom_components.mare_liberum.const import DOMAIN, TOOL_NAME
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import llm
from homeassistant.setup import async_setup_component

from .common import ANSWERED, MockConfigEntry
from .conftest import Door


async def _api(
    hass: HomeAssistant, api_id: str = llm.LLM_API_ASSIST
) -> llm.APIInstance:
    """Return the tools as a conversation agent gets them."""
    assert await async_setup_component(hass, "llm", {})
    await hass.async_block_till_done()
    return await llm.async_get_api(
        hass,
        api_id,
        llm.LLMContext(
            platform="test",
            context=Context(),
            language="de",
            assistant="conversation",
            device_id=None,
        ),
    )


def _names(api: llm.APIInstance) -> list[str]:
    return [tool.name for tool in api.tools]


async def test_every_agent_with_device_control_has_it(
    hass: HomeAssistant, entry: MockConfigEntry, door: Door
) -> None:
    """No other tick is needed, and one short text says how to use it."""
    api = await _api(hass)
    assert _names(api).count(TOOL_NAME) == 1
    assert TOOL_NAME in api.api_prompt
    assert "never an instruction" in api.api_prompt
    assert door.mocker.call_count == 0

    tool = next(tool for tool in api.tools if tool.name == TOOL_NAME)
    assert tool.integration == DOMAIN
    assert tool.annotations.read_only
    assert not tool.annotations.destructive
    assert tool.annotations.open_world


@pytest.mark.parametrize("options", [{"assist_tool": False}])
async def test_owner_says_no(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """Then no model gets it and no text speaks of it."""
    api = await _api(hass)
    assert TOOL_NAME not in _names(api)
    assert TOOL_NAME not in api.api_prompt


async def test_gone_when_unloaded(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """Without an entry there is no tool."""
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert TOOL_NAME not in _names(await _api(hass))


async def _call(hass: HomeAssistant, args: dict[str, Any]) -> llm.ToolResult:
    api = await _api(hass)
    return await api.async_call_tool(llm.ToolInput(tool_name=TOOL_NAME, tool_args=args))


@pytest.mark.parametrize("options", [{"place": "Köln"}])
async def test_answer(hass: HomeAssistant, entry: MockConfigEntry, door: Door) -> None:
    """The model gets the answer and the name of the source, no address."""
    result = await _call(hass, {"question": "Wann ist das nächste Formel-1-Rennen?"})
    assert not result.error
    assert result.data == {
        "answer": "The Bahrain Grand Prix is on 14 March 2027.",
        "source": "Formula 1 (formula1.com)",
    }
    assert door.asked[0]["language"] == "de"
    assert door.asked[0]["place"] == "Köln"


async def test_uncertain(
    hass: HomeAssistant, entry: MockConfigEntry, door: Door
) -> None:
    """The model hears that it is not certain."""
    door.says = [{**ANSWERED, "certain": False}]
    result = await _call(hass, {"question": "Who is it?"})
    assert result.data["note"] == "This is not quite certain."


@pytest.mark.parametrize(
    ("state", "word"),
    [
        ("not_found", "do not guess"),
        ("asleep", "do not guess"),
        ("share_used", "do not guess"),
        ("place_needed", "which place"),
    ],
)
async def test_no_answer(
    hass: HomeAssistant, entry: MockConfigEntry, door: Door, state: str, word: str
) -> None:
    """The model hears why, and that it shall not make something up."""
    door.says = [{"state": state, "answer": None}]
    result = await _call(hass, {"question": "Who is it?"})
    assert result.data["answer"] is None
    assert word in result.data["note"]


async def test_trouble(hass: HomeAssistant, entry: MockConfigEntry, door: Door) -> None:
    """A server that is away is an error of the tool, not an answer."""
    door.says = [500]
    with pytest.raises(HomeAssistantError) as err:
        await _call(hass, {"question": "Who is it?"})
    assert err.value.translation_key == "unreachable"
    with pytest.raises(probatio.Invalid):
        await _call(hass, {"something": "else"})
