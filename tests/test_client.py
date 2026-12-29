"""What leaves the house, and what is made of the answer."""

import logging

import aiohttp
import pytest

from custom_components.mare_liberum import client as client_module
from custom_components.mare_liberum.client import (
    Answer,
    State,
    WebAnswersClient,
    WebAnswersError,
)
from homeassistant.const import __version__ as HA_VERSION
from homeassistant.core import HomeAssistant

from .common import ANSWERED
from .conftest import Door

QUESTION = "When is the next Formula 1 race?"


@pytest.fixture
def client(hass: HomeAssistant, door: Door) -> WebAnswersClient:
    """Return a client of a home in Germany."""
    hass.config.country = "DE"
    return WebAnswersClient(hass, "1.2.3")


async def test_sends_only_what_the_dialog_says(
    client: WebAnswersClient, door: Door
) -> None:
    """The question, language, country, a typed place and the versions: no more."""
    await client.async_ask(QUESTION, language="de-DE")
    assert door.asked == [
        {"question": QUESTION, "language": "de-DE", "country": "DE", "wait": 14}
    ]
    assert door.headers == {
        "Accept": "application/json",
        "User-Agent": f"HomeAssistant/{HA_VERSION} WebAnswers/1.2.3",
    }

    await client.async_ask(f"  {QUESTION}\n ", language="en", place=" Köln ")
    assert door.asked[-1]["question"] == QUESTION
    assert door.asked[-1]["place"] == "Köln"


async def test_question_stands_in_no_address(
    client: WebAnswersClient, door: Door
) -> None:
    """Addresses end up in logs, so none carries the words of a question."""
    await client.async_ask(QUESTION)
    for _, url, _, _ in door.mocker.mock_calls:
        assert str(url) == client_module.URL_ASK


async def test_unknown_language_and_country(
    hass: HomeAssistant, client: WebAnswersClient, door: Door
) -> None:
    """An agent for all languages asks in the language of Home Assistant."""
    hass.config.country = None
    await client.async_ask(QUESTION, language="*")
    assert door.asked == [{"question": QUESTION, "language": "en", "wait": 14}]


async def test_long_question_is_cut(client: WebAnswersClient, door: Door) -> None:
    """The server reads 300 characters."""
    await client.async_ask("why " * 200, place="x" * 90)
    assert len(door.asked[0]["question"]) <= 300
    assert len(door.asked[0]["place"]) == 60


async def test_answer(client: WebAnswersClient) -> None:
    """An answer keeps its source."""
    assert await client.async_ask(QUESTION) == Answer(
        state=State.ANSWERED,
        text="The Bahrain Grand Prix is on 14 March 2027.",
        source="Formula 1 (formula1.com)",
        url="https://formula1.com/x",
    )


async def test_uncertain_answer(client: WebAnswersClient, door: Door) -> None:
    """What the pages hold only in part is not certain."""
    door.says = [{**ANSWERED, "certain": False}]
    assert (await client.async_ask(QUESTION)).certain is False


async def test_asks_again_while_the_server_reads(
    client: WebAnswersClient, door: Door
) -> None:
    """The same words bring the answer once it is there."""
    door.says = [{"state": "reading", "answer": None}, ANSWERED]
    assert (await client.async_ask(QUESTION)).state is State.ANSWERED
    assert len(door.asked) == 2
    assert door.asked[0]["question"] == door.asked[1]["question"]


async def test_gives_up_when_time_is_over(
    client: WebAnswersClient, door: Door, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Nobody waits without end."""
    clock = iter(range(0, 1000, 10))
    monkeypatch.setattr(client_module, "monotonic", lambda: next(clock))
    door.says = [{"state": "reading", "answer": None}]
    assert (await client.async_ask(QUESTION)).state is State.READING
    assert 1 <= len(door.asked) <= 3


async def test_too_fast_is_a_pause(client: WebAnswersClient, door: Door) -> None:
    """A server that asks for a calmer pace is asleep for this home."""
    door.says = [429]
    assert (await client.async_ask(QUESTION)).state is State.ASLEEP


@pytest.mark.parametrize(
    "said",
    [
        500,
        302,
        "<html>Bad gateway</html>",
        "[]",
        {"state": "something new"},
        {"answer": "without a state"},
        {"state": "answered", "answer": ""},
        {"state": "answered", "answer": None},
        aiohttp.ClientConnectionError(f"cannot send {QUESTION}"),
        TimeoutError(),
    ],
)
async def test_trouble(
    client: WebAnswersClient, door: Door, said: object, caplog: pytest.LogCaptureFixture
) -> None:
    """Whatever is no answer is an error, and the question stands in no message."""
    caplog.set_level(logging.DEBUG)
    door.says = [said]
    with pytest.raises(WebAnswersError) as err:
        await client.async_ask(QUESTION)
    assert QUESTION not in str(err.value)
    assert QUESTION not in caplog.text


async def test_check_sends_no_question(client: WebAnswersClient, door: Door) -> None:
    """The look at the server before the setup carries nothing."""
    await client.async_check()
    assert door.asked == []
    assert [call[0] for call in door.mocker.mock_calls] == ["GET"]


async def test_check_knows_a_stranger(
    hass: HomeAssistant, client: WebAnswersClient, door: Door
) -> None:
    """Some other page at the address is not the server."""
    door.mocker.clear_requests()
    door.mocker.get(client_module.URL_ASK, json={"hello": "world"})
    with pytest.raises(WebAnswersError):
        await client.async_check()


def test_source_without_a_web_address() -> None:
    """Nothing but a web address is given on as one."""
    answer = Answer.from_json(
        {**ANSWERED, "source": {"name": " ", "url": "javascript:x"}}
    )
    assert answer.source is None
    assert answer.url is None
    assert Answer.from_json({**ANSWERED, "source": "x"}).source is None


def test_source_by_its_long_name() -> None:
    """Where there is no short name, the long one is better than none."""
    answer = Answer.from_json({**ANSWERED, "source": {"name": "Wikidata"}})
    assert answer.source == "Wikidata"
