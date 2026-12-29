"""What the assistant says around an answer, in the language somebody speaks."""

from homeassistant.core import HomeAssistant
from homeassistant.helpers.translation import async_get_translations

from .client import Answer, State
from .const import CONF_SAY_SOURCE, DOMAIN

DEFAULT_LANGUAGE = "en"


def base_language(language: str) -> str:
    """Return the language without its region: "de" for "de-AT"."""
    return language.replace("_", "-").split("-")[0].lower() or DEFAULT_LANGUAGE


async def async_get_words(hass: HomeAssistant, language: str) -> dict[str, str]:
    """Return the sentences of this extension.

    A language that has none of its own gets the English ones, which Home
    Assistant fills in by itself.
    """
    prefix = f"component.{DOMAIN}.common."
    translations = await async_get_translations(
        hass, base_language(language), "common", [DOMAIN]
    )
    return {
        key.removeprefix(prefix): text
        for key, text in translations.items()
        if key.startswith(prefix)
    }


def say(words: dict[str, str], answer: Answer, options: dict[str, object]) -> str:
    """Put an answer into sentences that can be spoken."""
    if answer.state is not State.ANSWERED or answer.text is None:
        return words[answer.state.value]

    text = answer.text
    if not answer.certain:
        text = words["unsure"].format(answer=text)
    if answer.source and options.get(CONF_SAY_SOURCE, True):
        end = "" if text.endswith((".", "!", "?", "…")) else "."
        text = f"{text}{end} {words['source'].format(source=answer.source)}"
    return text
