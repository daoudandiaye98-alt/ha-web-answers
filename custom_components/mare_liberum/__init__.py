"""Web answers for Home Assistant, read by Mare Liberum."""

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration

from .client import WebAnswersClient
from .const import DOMAIN
from .services import async_setup_services

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = [Platform.CONVERSATION]

type WebAnswersConfigEntry = ConfigEntry[WebAnswersClient]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the action, which is there whether or not an entry is loaded."""
    async_setup_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: WebAnswersConfigEntry) -> bool:
    """Set up Web Answers. The server hears nothing of it."""
    integration = await async_get_integration(hass, DOMAIN)
    entry.runtime_data = WebAnswersClient(hass, str(integration.version))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: WebAnswersConfigEntry) -> bool:
    """Unload Web Answers."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
