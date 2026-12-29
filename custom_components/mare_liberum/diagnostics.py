"""What may be attached to a report. No question and no answer is in it."""

from typing import TYPE_CHECKING, Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration

from .const import CONF_PLACE, DOMAIN

if TYPE_CHECKING:
    from . import WebAnswersConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: WebAnswersConfigEntry
) -> dict[str, Any]:
    """Return the choices of the owner, without the place."""
    integration = await async_get_integration(hass, DOMAIN)
    return {
        "version": str(integration.version),
        "options": async_redact_data(dict(entry.options), {CONF_PLACE}),
        "language": hass.config.language,
        "country": hass.config.country,
    }
