"""Set up Web Answers with one form."""

from typing import Any, override

import probatio

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    TextSelector,
    TextSelectorConfig,
)
from homeassistant.loader import async_get_integration

from .client import MAX_PLACE, WebAnswersClient, WebAnswersError
from .const import (
    CONF_ASSIST_TOOL,
    CONF_PLACE,
    CONF_SAY_SOURCE,
    DOMAIN,
    URL_PAGE,
    URL_PRIVACY,
)

TITLE = "Web Answers"

SCHEMA = probatio.Schema(
    {
        probatio.Optional(CONF_PLACE): TextSelector(
            TextSelectorConfig(autocomplete="address-level2")
        ),
        probatio.Required(CONF_ASSIST_TOOL, default=True): BooleanSelector(),
        probatio.Required(CONF_SAY_SOURCE, default=True): BooleanSelector(),
    }
)
PLACEHOLDERS = {"page": URL_PAGE, "privacy": URL_PRIVACY}


def _options(user_input: dict[str, Any]) -> dict[str, Any]:
    """Return what was typed, a place without the spaces around it."""
    place = " ".join(str(user_input.get(CONF_PLACE) or "").split())[:MAX_PLACE]
    options = {key: value for key, value in user_input.items() if key != CONF_PLACE}
    return {**options, CONF_PLACE: place} if place else options


class WebAnswersConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the setup."""

    VERSION = 1

    @override
    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Say what leaves the house, and ask for the little there is to choose."""
        errors: dict[str, str] = {}
        if user_input is not None:
            integration = await async_get_integration(self.hass, DOMAIN)
            client = WebAnswersClient(self.hass, str(integration.version))
            try:
                await client.async_check()
            except WebAnswersError:
                errors["base"] = "cannot_connect"
            else:
                return self.async_create_entry(
                    title=TITLE, data={}, options=_options(user_input)
                )

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(SCHEMA, user_input),
            errors=errors,
            description_placeholders=PLACEHOLDERS,
        )

    @staticmethod
    @callback
    @override
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the form that changes these choices later."""
        return WebAnswersOptionsFlow()


class WebAnswersOptionsFlow(OptionsFlow):
    """Handle a change of the choices."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the same choices again."""
        if user_input is not None:
            return self.async_create_entry(data=_options(user_input))
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                SCHEMA, self.config_entry.options
            ),
            description_placeholders=PLACEHOLDERS,
        )
