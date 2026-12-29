"""The door of Mare Liberum: one question goes in, one short answer comes out.

Nothing is sent before somebody asks. A request carries the question, the
language, the country set in Home Assistant and, where the owner typed one, a
place. No device, no room, no name and no ID of this home goes along.
"""

from dataclasses import dataclass
from enum import StrEnum
from http import HTTPStatus
from time import monotonic
from typing import Any, Final

import aiohttp

from homeassistant.const import MATCH_ALL, __version__ as HA_VERSION
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

URL_ASK: Final = "https://mareliberum.dev/home-assistant/ask"

# The longest question and place the server reads
MAX_QUESTION: Final = 300
MAX_PLACE: Final = 60

# Seconds: one question altogether, and one request that the server holds open
# while it is still reading
PATIENCE: Final = 28
HOLD: Final = 14
GRACE: Final = 6


class WebAnswersError(Exception):
    """The server cannot be reached or says something unexpected."""


class State(StrEnum):
    """How a question ended."""

    ANSWERED = "answered"
    PLACE_NEEDED = "place_needed"
    READING = "reading"
    SHARE_USED = "share_used"
    ASLEEP = "asleep"
    NOT_FOUND = "not_found"


@dataclass(frozen=True, slots=True, kw_only=True)
class Answer:
    """What came back for one question."""

    state: State
    text: str | None = None
    source: str | None = None
    url: str | None = None
    certain: bool = True

    @classmethod
    def from_json(cls, data: Any) -> Answer:
        """Read the answer of the server, and refuse what is none."""
        if not isinstance(data, dict):
            raise WebAnswersError("The answer is no object")
        try:
            state = State(data.get("state"))
        except ValueError as err:
            raise WebAnswersError("The answer has an unknown state") from err

        if state is not State.ANSWERED:
            return cls(state=state)

        text = data.get("answer")
        if not isinstance(text, str) or not text.strip():
            raise WebAnswersError("The answer is empty")
        source = data.get("source")
        if not isinstance(source, dict):
            source = {}
        # The server names a source twice: in full, and short enough to be spoken
        names = (source.get("say"), source.get("name"))
        url = source.get("url")
        return cls(
            state=state,
            text=text.strip(),
            source=next(
                (
                    name.strip()
                    for name in names
                    if isinstance(name, str) and name.strip()
                ),
                None,
            ),
            url=url
            if isinstance(url, str) and url.startswith(("https://", "http://"))
            else None,
            certain=data.get("certain") is not False,
        )


class WebAnswersClient:
    """Ask the server, and nothing else."""

    def __init__(self, hass: HomeAssistant, version: str) -> None:
        """Remember which versions ask."""
        self._hass = hass
        self._session = async_get_clientsession(hass)
        self._headers = {
            "Accept": "application/json",
            "User-Agent": f"HomeAssistant/{HA_VERSION} WebAnswers/{version}",
        }

    async def async_check(self) -> None:
        """Look once whether the server is there, without a question."""
        data = await self._async_request("GET", None, GRACE)
        if not isinstance(data, dict) or not str(data.get("format")).startswith(
            "mare.house/"
        ):
            raise WebAnswersError("The server does not know this extension")

    async def async_ask(
        self, question: str, *, language: str | None = None, place: str | None = None
    ) -> Answer:
        """Ask one question.

        The server says after a while that it is still reading. The same words
        then bring the answer, so they are sent again while there is time.
        """
        if not language or language == MATCH_ALL:
            language = self._hass.config.language
        body: dict[str, Any] = {
            "question": " ".join(question.split())[:MAX_QUESTION],
            "language": language,
            "country": self._hass.config.country,
            "place": " ".join(place.split())[:MAX_PLACE] if place else None,
        }
        body = {key: value for key, value in body.items() if value}

        end = monotonic() + PATIENCE
        while True:
            hold = min(HOLD, max(1, int(end - monotonic())))
            data = await self._async_request("POST", {**body, "wait": hold}, hold)
            answer = Answer.from_json(data)
            if answer.state is not State.READING or monotonic() >= end:
                return answer

    async def _async_request(
        self, method: str, body: dict[str, Any] | None, hold: int
    ) -> Any:
        """Send one request and return the JSON of its answer."""
        try:
            async with self._session.request(
                method,
                URL_ASK,
                json=body,
                headers=self._headers,
                timeout=aiohttp.ClientTimeout(total=hold + GRACE),
                allow_redirects=False,
            ) as response:
                if response.status == HTTPStatus.TOO_MANY_REQUESTS:
                    return {"state": State.ASLEEP}
                if response.status != HTTPStatus.OK:
                    raise WebAnswersError(f"The server said {response.status}")
                return await response.json()
        except TimeoutError as err:
            raise WebAnswersError("The server took too long") from err
        except (aiohttp.ClientError, ValueError) as err:
            raise WebAnswersError(
                f"The server cannot be reached: {type(err).__name__}"
            ) from err
