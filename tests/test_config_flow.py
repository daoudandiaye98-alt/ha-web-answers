"""The setup and the choices of the owner."""

from custom_components.mare_liberum.client import URL_ASK
from custom_components.mare_liberum.const import DOMAIN
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from .common import MockConfigEntry
from .conftest import Door


async def test_setup(hass: HomeAssistant, door: Door) -> None:
    """One form, no key, no account, and no question on the way."""
    form = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert form["type"] is FlowResultType.FORM
    assert form["errors"] == {}
    assert door.mocker.call_count == 0

    done = await hass.config_entries.flow.async_configure(
        form["flow_id"], {"place": "  Bergisch   Gladbach "}
    )
    await hass.async_block_till_done()
    assert done["type"] is FlowResultType.CREATE_ENTRY
    assert done["title"] == "Web Answers"
    assert done["data"] == {}
    assert done["options"] == {
        "place": "Bergisch Gladbach",
        "assist_tool": True,
        "say_source": True,
    }
    assert done["result"].state is ConfigEntryState.LOADED
    assert door.asked == []


async def test_place_is_optional(hass: HomeAssistant, door: Door) -> None:
    """Whoever types no place sends none."""
    form = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    done = await hass.config_entries.flow.async_configure(
        form["flow_id"], {"place": " ", "assist_tool": False, "say_source": False}
    )
    assert done["options"] == {"assist_tool": False, "say_source": False}


async def test_server_is_away(hass: HomeAssistant, door: Door) -> None:
    """The form stays open with what was typed, and works once the server is back."""
    door.mocker.clear_requests()
    door.mocker.get(URL_ASK, status=503)
    form = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    again = await hass.config_entries.flow.async_configure(
        form["flow_id"], {"place": "Köln"}
    )
    assert again["type"] is FlowResultType.FORM
    assert again["errors"] == {"base": "cannot_connect"}

    door.mocker.clear_requests()
    door.mocker.get(URL_ASK, json={"format": "mare.house/1"})
    done = await hass.config_entries.flow.async_configure(
        form["flow_id"], {"place": "Köln"}
    )
    assert done["type"] is FlowResultType.CREATE_ENTRY


async def test_only_once(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """A second one would do nothing more."""
    flow = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert flow["type"] is FlowResultType.ABORT
    assert flow["reason"] == "single_instance_allowed"


async def test_choices_change_later(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """A place can be typed later and taken away again."""
    for typed, kept in (({"place": "Köln"}, "Köln"), ({}, None)):
        form = await hass.config_entries.options.async_init(entry.entry_id)
        assert form["type"] is FlowResultType.FORM
        done = await hass.config_entries.options.async_configure(form["flow_id"], typed)
        assert done["type"] is FlowResultType.CREATE_ENTRY
        assert entry.options.get("place") == kept


async def test_unload(hass: HomeAssistant, entry: MockConfigEntry, door: Door) -> None:
    """It goes as quietly as it came."""
    assert hass.states.get("conversation.web_answers") is not None
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED
    assert door.mocker.call_count == 0
