"""A conversation agent for a home without a language model.

What the house understands by itself stays in the house. Only what it does not
understand is looked up on the web.
"""

import asyncio
from collections.abc import AsyncGenerator
from dataclasses import dataclass
import re
from typing import TYPE_CHECKING, Literal, override

from homeassistant.components import conversation
from homeassistant.const import MATCH_ALL
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, intent
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.llm import ToolInput, ToolResult
from homeassistant.helpers.translation import async_get_translations

from .client import Answer, State, WebAnswersError
from .const import ATTR_QUESTION, CONF_PLACE, DOMAIN, TOOL_NAME, URL_PAGE
from .words import async_get_words, base_language, say

if TYPE_CHECKING:
    from . import WebAnswersConfigEntry

PARALLEL_UPDATES = 0

# After so many seconds of silence somebody who waits hears that it is being
# looked up. The weather, a holiday or an exchange rate is mostly there before
QUIET = 2.0

# "In Cologne." and "Für Bayern!" name a place, "Who is the pope" does not. The
# words are those of the languages this extension speaks
BEFORE_A_PLACE = re.compile(
    r"^(?:in|at|for|near|für|bei|nahe|à|a|en|pour|para|per|voor|op|w|we|dla)\s+"
    r"(?:der\s+|the\s+)?",
    re.IGNORECASE,
)
NO_PLACE = re.compile(
    r"^(?:who|what|when|where|which|why|how|is|are|do|does|can"
    r"|wer|was|wann|wo|welche[mnrs]?|warum|wie|ist|sind|kann"
    r"|qui|que|quoi|quand|où|quel(?:le)?s?|pourquoi|comment|combien|est"
    r"|quién|qué|cuándo|dónde|cuál|cómo|cuánt[oa]s?"
    r"|chi|che|quando|dove|quale|perché|come|quant[oaie]"
    r"|wat|wanneer|waar|welke?|waarom|hoe"
    r"|kto|co|kiedy|gdzie|jak[aei]?|dlaczego|ile|czy)\b",
    re.IGNORECASE,
)
POLITE = re.compile(
    r",?\s+(?:please|bitte|s['’]il (?:te|vous) pla[iî]t|por favor|per favore|graag"
    r"|alsjeblieft|alstublieft|proszę)$",
    re.IGNORECASE,
)
WORDS_OF_A_PLACE = 4


@dataclass(frozen=True, slots=True)
class WaitsForPlace:
    """A question that was asked back for its place."""

    question: str


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WebAnswersConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the conversation agent."""
    async_add_entities([WebAnswersConversationEntity(entry)])


class WebAnswersConversationEntity(
    conversation.ConversationEntity, conversation.AbstractConversationAgent
):
    """An agent that does what the house can do and looks up the rest."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_supported_features = conversation.ConversationEntityFeature.CONTROL
    _attr_supports_streaming = True

    def __init__(self, entry: WebAnswersConfigEntry) -> None:
        """Initialize the agent."""
        self._entry = entry
        self._attr_unique_id = entry.entry_id
        self._attr_device_info = dr.DeviceInfo(
            configuration_url=URL_PAGE,
            entry_type=dr.DeviceEntryType.SERVICE,
            identifiers={(DOMAIN, entry.entry_id)},
            manufacturer="Mare Liberum",
            name=entry.title,
        )

    @property
    @override
    def supported_languages(self) -> list[str] | Literal["*"]:
        """Return a list of supported languages."""
        return MATCH_ALL

    @override
    async def async_prepare(self, language: str | None = None) -> None:
        """Load the sentences the house understands by itself."""
        await conversation.async_prepare_agent(
            self.hass,
            conversation.HOME_ASSISTANT_AGENT,
            language or self.hass.config.language,
        )

    @override
    async def _async_handle_message(
        self,
        user_input: conversation.ConversationInput,
        chat_log: conversation.ChatLog,
    ) -> conversation.ConversationResult:
        """Answer one sentence."""
        asked = _waiting(chat_log, self.entity_id)
        response = await conversation.async_handle_intents(
            self.hass, user_input, chat_log
        )
        if response is not None and not await self._async_took_for_a_place(
            response, user_input.language
        ):
            chat_log.async_add_assistant_content_without_tools(
                conversation.AssistantContent(
                    agent_id=self.entity_id,
                    content=response.speech.get("plain", {}).get("speech", ""),
                )
            )
            return conversation.ConversationResult(
                response=response,
                conversation_id=chat_log.conversation_id,
                continue_conversation=chat_log.continue_conversation,
            )

        words = await async_get_words(self.hass, user_input.language)
        async for _content in chat_log.async_add_delta_content_stream(
            self.entity_id, self._async_look_up(user_input, asked, words)
        ):
            pass
        return conversation.async_get_result_from_chat_log(user_input, chat_log)

    async def _async_took_for_a_place(
        self, response: intent.IntentResponse, language: str
    ) -> bool:
        """Tell whether the house took "Who is the pope?" for "Who is at work?".

        Its sentences look for people of the house at a place called "the pope"
        and answer that there is nobody. Where that is no place of this house, the
        question was about the world.
        """
        if (
            response.intent is None
            or response.intent.intent_type != intent.INTENT_GET_STATE
            or response.matched_states
        ):
            return False
        slots = {
            key: str(slot.get("value"))
            for key, slot in response.intent.slots.items()
            if isinstance(slot, dict)
        }
        if slots.get("domain") != "person" or "name" in slots or "state" not in slots:
            return False

        translations = await async_get_translations(
            self.hass, base_language(language), "entity_component", ["person"]
        )
        places = {"home", "not_home", "away"}
        places.update(state.name for state in self.hass.states.async_all("zone"))
        places.update(
            text
            for key, text in translations.items()
            if ".entity_component._.state." in key
        )
        return _plain(slots["state"]) not in {_plain(place) for place in places}

    async def _async_look_up(
        self,
        user_input: conversation.ConversationInput,
        asked: WaitsForPlace | None,
        words: dict[str, str],
    ) -> AsyncGenerator[
        conversation.AssistantContentDeltaDict | conversation.ToolResultContentDeltaDict
    ]:
        """Look the sentence up, and say so where it takes a moment."""
        place = _place(user_input.text) if asked else None
        question = asked.question if asked and place else user_input.text

        task = self.hass.async_create_task(
            self._entry.runtime_data.async_ask(
                question,
                language=user_input.language,
                place=place or self._entry.options.get(CONF_PLACE),
            ),
            f"{DOMAIN} answer",
        )
        try:
            await asyncio.wait({task}, timeout=QUIET)
            call: ToolInput | None = None
            if not task.done():
                call = ToolInput(
                    tool_name=TOOL_NAME,
                    tool_args={ATTR_QUESTION: question},
                    external=True,
                )
                yield {"role": "assistant", "content": words["moment"]}
                # A voice that can speak while it still reads begins here
                yield {"tool_calls": [call]}

            answer: Answer | None = None
            try:
                answer = await task
            except WebAnswersError:
                speech = words["unreachable"]
            else:
                speech = say(words, answer, dict(self._entry.options))
        finally:
            task.cancel()

        if call is not None:
            yield {
                "role": "tool_result",
                "tool_call_id": call.id,
                "tool_name": call.tool_name,
                "result": ToolResult(
                    data={
                        "answer": answer.text,
                        "source": answer.source,
                        "url": answer.url,
                    }
                    if answer
                    else {"error": "unreachable"},
                    error=answer is None,
                ),
            }
        yield {"role": "assistant", "content": speech}
        if answer and answer.state is State.PLACE_NEEDED:
            yield {"native": WaitsForPlace(question)}


def _plain(text: str) -> str:
    """Return a name without what a voice does not tell: "zu Hause", "Zuhause"."""
    return "".join(char for char in text.casefold() if char.isalnum())


def _waiting(chat_log: conversation.ChatLog, agent_id: str) -> WaitsForPlace | None:
    """Return the question whose place was asked for in the last answer."""
    for content in reversed(chat_log.content[:-1]):
        if isinstance(content, conversation.AssistantContent):
            if content.agent_id == agent_id and isinstance(
                content.native, WaitsForPlace
            ):
                return content.native
            return None
    return None


def _place(text: str) -> str | None:
    """Read a place out of a short reply, or nothing where it says more."""
    place = POLITE.sub("", BEFORE_A_PLACE.sub("", text.strip().rstrip(".!")))
    if (
        not place
        or "?" in place
        or NO_PLACE.match(place)
        or len(place.split()) > WORDS_OF_A_PLACE
    ):
        return None
    return place
