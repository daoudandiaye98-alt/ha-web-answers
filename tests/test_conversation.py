"""The agent of a home without a language model."""

import asyncio
from contextlib import AbstractContextManager
import inspect
from typing import Any

import pytest

from custom_components.mare_liberum import conversation as agent_module
from custom_components.mare_liberum.const import TOOL_NAME
from homeassistant.components import conversation
from homeassistant.components.homeassistant.exposed_entities import async_expose_entity
from homeassistant.core import Context, HomeAssistant, ServiceCall
from homeassistant.helpers import chat_session
from homeassistant.setup import async_setup_component

from .common import ANSWERED, MockConfigEntry
from .conftest import Door

AGENT = "conversation.web_answers"


async def _say(
    hass: HomeAssistant,
    text: str,
    conversation_id: str | None = None,
    language: str = "en",
) -> conversation.ConversationResult:
    """Say a sentence to the agent."""
    return await conversation.async_converse(
        hass, text, conversation_id, Context(), language=language, agent_id=AGENT
    )


def _session(hass: HomeAssistant) -> AbstractContextManager[chat_session.ChatSession]:
    """Open a chat as the voice pipeline does. 2026.10 asks for no context yet."""
    opens = chat_session.async_get_chat_session
    if "context" in inspect.signature(opens).parameters:
        return opens(hass, context=Context())
    return opens(hass)


def _speech(result: conversation.ConversationResult) -> str:
    return result.response.speech["plain"]["speech"]


async def test_agent(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """It can be chosen for every language."""
    info = conversation.async_get_agent_info(hass, AGENT)
    assert info is not None
    state = hass.states.get(AGENT)
    assert state is not None
    assert state.name == "Web Answers"
    agent = conversation.async_get_agent(hass, AGENT)
    assert agent is not None
    assert agent.supported_languages == "*"


async def test_command_stays_at_home(
    hass: HomeAssistant, entry: MockConfigEntry, door: Door
) -> None:
    """What the house understands by itself is never sent."""
    calls: list[ServiceCall] = []
    hass.services.async_register("light", "turn_on", calls.append)
    hass.states.async_set("light.kitchen", "off", {"friendly_name": "Kitchen lamp"})
    async_expose_entity(hass, conversation.DOMAIN, "light.kitchen", True)
    await hass.async_block_till_done()

    result = await _say(hass, "turn on the kitchen lamp")
    await hass.async_block_till_done()
    assert result.response.response_type.value == "action_done"
    assert len(calls) == 1
    assert door.mocker.call_count == 0


@pytest.mark.parametrize(
    ("text", "language", "asked"),
    [
        ("Who is the pope?", "en", True),
        ("Wer ist Bundeskanzler?", "de", True),
        ("Who is home?", "en", False),
        ("Who is at the office?", "en", False),
        ("Wer ist zu Hause?", "de", False),
        ("Wer ist zuhause?", "de-DE", False),
        ("Are any lights on?", "en", False),
        ("Where is Anna?", "en", False),
    ],
)
async def test_people_of_the_house_and_of_the_world(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    door: Door,
    text: str,
    language: str,
    asked: bool,
) -> None:
    """The house takes every "Who is …?" for one of its people; the pope is none."""
    assert await async_setup_component(hass, "person", {})
    hass.states.async_set("person.anna", "not_home", {"friendly_name": "Anna"})
    hass.states.async_set("light.lamp", "off", {"friendly_name": "Lamp"})
    hass.states.async_set("zone.office", "0", {"friendly_name": "Office"})
    for entity_id in ("person.anna", "light.lamp"):
        async_expose_entity(hass, conversation.DOMAIN, entity_id, True)
    await hass.async_block_till_done()

    result = await _say(hass, text, language=language)
    assert [body["question"] for body in door.asked] == ([text] if asked else [])
    assert _speech(result).startswith("The Bahrain Grand Prix") is asked


async def test_question(
    hass: HomeAssistant, entry: MockConfigEntry, door: Door
) -> None:
    """What the house does not understand is looked up."""
    result = await _say(hass, "When is the next Formula 1 race?")
    assert _speech(result) == (
        "The Bahrain Grand Prix is on 14 March 2027. Source: Formula 1 (formula1.com)."
    )
    assert not result.continue_conversation
    assert [body["question"] for body in door.asked] == [
        "When is the next Formula 1 race?"
    ]


@pytest.mark.parametrize("options", [{"say_source": False}])
async def test_without_the_source(
    hass: HomeAssistant, entry: MockConfigEntry, door: Door
) -> None:
    """The owner can turn it off; the doubt is still said."""
    result = await _say(hass, "When is the next Formula 1 race?")
    assert _speech(result) == "The Bahrain Grand Prix is on 14 March 2027."
    door.says = [{**ANSWERED, "certain": False}]
    result = await _say(hass, "When is the next Formula 1 race?")
    assert _speech(result).startswith("I am not quite certain: The Bahrain")


@pytest.mark.parametrize(
    ("said", "language", "speech"),
    [
        ({"state": "not_found"}, "en", "I did not find an answer to that."),
        ({"state": "not_found"}, "de-DE", "Dazu habe ich keine Antwort gefunden."),
        ({"state": "not_found"}, "tlh", "I did not find an answer to that."),
        (500, "en", "I cannot reach the web answers right now."),
        (429, "de", "Ich kann gerade nichts nachsehen. Versuch es bitte in ein paar"),
        ({"state": "share_used"}, "en", "I have looked up as much as I may for today."),
    ],
)
async def test_no_answer(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    door: Door,
    said: Any,
    language: str,
    speech: str,
) -> None:
    """It says so in the language of the person, and makes nothing up."""
    door.says = [said]
    result = await _say(hass, "Who is the pope?", language=language)
    assert _speech(result).startswith(speech)
    assert door.asked[0]["language"] == language


async def test_asks_for_the_place(
    hass: HomeAssistant, entry: MockConfigEntry, door: Door
) -> None:
    """The reply to "For which place?" belongs to the question before."""
    door.says = [{"state": "place_needed", "answer": None}, ANSWERED]
    first = await _say(hass, "What is the weather like tomorrow?")
    assert _speech(first) == "For which place?"
    assert first.continue_conversation

    await _say(hass, "In Cologne.", first.conversation_id)
    assert door.asked[1]["question"] == "What is the weather like tomorrow?"
    assert door.asked[1]["place"] == "Cologne"

    await _say(hass, "In Berlin", first.conversation_id)
    assert door.asked[2]["question"] == "In Berlin"
    assert "place" not in door.asked[2]


@pytest.mark.parametrize(
    ("reply", "place"),
    [
        ("Köln", "Köln"),
        ("Für Köln, bitte.", "Köln"),
        ("À Lyon.", "Lyon"),
        ("Pour Lyon", "Lyon"),
        ("En Sevilla", "Sevilla"),
        ("A Bologna!", "Bologna"),
        ("In Utrecht", "Utrecht"),
        ("Dla Krakowa", "Krakowa"),
        ("Qui est le pape", None),
        ("¿Quién es el papa?", None),
        ("Quanti anni ha il papa", None),
        ("Hoe oud is de paus", None),
        ("Kto jest papieżem", None),
        ("Mach bitte das Licht in der Küche an", None),
    ],
)
def test_reads_a_place(reply: str, place: str | None) -> None:
    """A short reply names a place in every language this extension speaks."""
    assert agent_module._place(reply) == place


async def test_another_question_instead_of_a_place(
    hass: HomeAssistant, entry: MockConfigEntry, door: Door
) -> None:
    """Whoever changes the subject is not asked for."""
    door.says = [{"state": "place_needed", "answer": None}, ANSWERED]
    first = await _say(hass, "What is the weather like tomorrow?")
    await _say(hass, "Who is the pope", first.conversation_id)
    assert door.asked[1]["question"] == "Who is the pope"
    assert "place" not in door.asked[1]


async def test_says_that_it_looks(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    door: Door,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Nobody waits in silence: a voice that streams speaks before the answer is there."""
    monkeypatch.setattr(agent_module, "QUIET", 0.01)
    door.wait = lambda: asyncio.sleep(0.1)
    heard: list[dict[str, Any]] = []
    with (
        _session(hass) as session,
        conversation.async_get_chat_log(
            hass,
            session,
            chat_log_delta_listener=lambda _, delta: heard.append(dict(delta)),
        ) as chat_log,
    ):
        chat_log.async_add_user_content(
            conversation.UserContent(content="When is the next Formula 1 race?")
        )
        result = await conversation.async_converse(
            hass,
            "When is the next Formula 1 race?",
            session.conversation_id,
            Context(),
            language="en",
            agent_id=AGENT,
        )
    assert heard[0] == {"role": "assistant", "content": "Let me look that up."}
    assert heard[1]["tool_calls"][0].tool_name == TOOL_NAME
    assert heard[1]["tool_calls"][0].external
    assert _speech(result).startswith("The Bahrain Grand Prix")
    assert [content.role for content in chat_log.content[1:]] == [
        "user",
        "assistant",
        "tool_result",
        "assistant",
    ]


async def test_quick_answer_comes_alone(
    hass: HomeAssistant, entry: MockConfigEntry, door: Door
) -> None:
    """Where the answer is there at once, nothing is said before it."""
    text = "What is the capital of France?"
    with (
        _session(hass) as session,
        conversation.async_get_chat_log(hass, session) as chat_log,
    ):
        chat_log.async_add_user_content(conversation.UserContent(content=text))
        await conversation.async_converse(
            hass, text, session.conversation_id, Context(), agent_id=AGENT
        )
    assert [content.role for content in chat_log.content[1:]] == ["user", "assistant"]


async def test_hanging_up_stops_the_request(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    door: Door,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Whoever stops the assistant stops the question too."""
    monkeypatch.setattr(agent_module, "QUIET", 0.01)
    started, stopped = asyncio.Event(), asyncio.Event()

    async def wait() -> None:
        started.set()
        try:
            await asyncio.sleep(30)
        except asyncio.CancelledError:
            stopped.set()
            raise

    door.wait = wait
    task = hass.async_create_task(_say(hass, "Who is the pope?"))
    await asyncio.wait_for(started.wait(), 5)
    await asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    await asyncio.wait_for(stopped.wait(), 1)
