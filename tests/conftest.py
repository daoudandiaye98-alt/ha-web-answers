"""Fixtures of Web Answers."""

from collections.abc import Callable
import contextlib
from typing import Any

import pytest

from custom_components.mare_liberum.client import URL_ASK
from custom_components.mare_liberum.const import DOMAIN
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component

from .common import (
    ANSWERED,
    AiohttpClientMocker,
    AiohttpClientMockResponse,
    MockConfigEntry,
)


@pytest.fixture(autouse=True)
def custom_integrations(request: pytest.FixtureRequest) -> None:
    """Load the extension also where the test kit does not do it by itself."""
    with contextlib.suppress(pytest.FixtureLookupError):
        request.getfixturevalue("enable_custom_integrations")


@pytest.fixture(autouse=True)
async def core(hass: HomeAssistant, custom_integrations: None) -> None:
    """Set up what every Home Assistant sets up first."""
    assert await async_setup_component(hass, "homeassistant", {})


class Door:
    """The server, played by the tests. It remembers what it was sent."""

    def __init__(self, mocker: AiohttpClientMocker) -> None:
        """Answer every question with the same until told otherwise."""
        self.mocker = mocker
        self.says: list[Any] = [ANSWERED]
        self.wait: Callable[[], Any] | None = None
        mocker.post(URL_ASK, side_effect=self._post)
        mocker.get(URL_ASK, json={"format": "mare.house/1"})

    async def _post(self, method: str, url: Any, body: Any) -> Any:
        """Give the next answer; the last one stays."""
        said = self.says.pop(0) if len(self.says) > 1 else self.says[0]
        if self.wait is not None:
            await self.wait()
        if isinstance(said, Exception):
            raise said
        if isinstance(said, int):
            return AiohttpClientMockResponse(method, url, status=said, text="no")
        if isinstance(said, str):
            return AiohttpClientMockResponse(method, url, text=said)
        return AiohttpClientMockResponse(method, url, json=said)

    @property
    def asked(self) -> list[dict[str, Any]]:
        """Return the bodies of all questions, in their order."""
        return [
            body for method, _, body, _ in self.mocker.mock_calls if method == "POST"
        ]

    @property
    def headers(self) -> dict[str, str]:
        """Return the headers of the last request."""
        return self.mocker.mock_calls[-1][3]


@pytest.fixture
def door(aioclient_mock: AiohttpClientMocker) -> Door:
    """Put a server that plays its part behind the address."""
    return Door(aioclient_mock)


@pytest.fixture
async def options() -> dict[str, Any]:
    """Return what the owner chose."""
    return {}


@pytest.fixture
async def entry(
    hass: HomeAssistant, door: Door, options: dict[str, Any]
) -> MockConfigEntry:
    """Set Web Answers up in a home in Germany that speaks English."""
    hass.config.country = "DE"
    entry = MockConfigEntry(
        domain=DOMAIN, title="Web Answers", data={}, options=options
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry
