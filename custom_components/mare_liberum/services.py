"""The action that asks one question, for automations and scripts."""

import probatio

from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv

from .client import MAX_PLACE, MAX_QUESTION, WebAnswersError
from .const import (
    ATTR_LANGUAGE,
    ATTR_PLACE,
    ATTR_QUESTION,
    CONF_PLACE,
    DOMAIN,
    SERVICE_ASK,
)
from .words import async_get_words, say

ASK_SCHEMA = probatio.Schema(
    {
        probatio.Required(ATTR_QUESTION): probatio.All(
            cv.string, probatio.Length(min=3, max=MAX_QUESTION)
        ),
        probatio.Optional(ATTR_PLACE): probatio.All(
            cv.string, probatio.Length(max=MAX_PLACE)
        ),
        probatio.Optional(ATTR_LANGUAGE): cv.language,
    }
)


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the action."""
    hass.services.async_register(
        DOMAIN,
        SERVICE_ASK,
        _async_ask,
        schema=ASK_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )


async def _async_ask(call: ServiceCall) -> ServiceResponse:
    """Ask one question and return what came back, also where that is nothing."""
    entries = call.hass.config_entries.async_loaded_entries(DOMAIN)
    if not entries:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="not_set_up"
        )
    entry = entries[0]
    language = call.data.get(ATTR_LANGUAGE) or call.hass.config.language
    try:
        answer = await entry.runtime_data.async_ask(
            call.data[ATTR_QUESTION],
            language=language,
            place=call.data.get(ATTR_PLACE) or entry.options.get(CONF_PLACE),
        )
    except WebAnswersError as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN, translation_key="unreachable"
        ) from err

    words = await async_get_words(call.hass, language)
    return {
        "state": answer.state.value,
        "answer": answer.text,
        "source": answer.source,
        "url": answer.url,
        "certain": answer.certain,
        "speech": say(words, answer, dict(entry.options)),
    }
