"""What the tests share.

Home Assistant brings its own test kit since 2026.11. Before that it was the
package pytest-homeassistant-custom-component.
"""

try:
    from pytest_homeassistant.common import MockConfigEntry
    from pytest_homeassistant.test_util.aiohttp import (
        AiohttpClientMocker,
        AiohttpClientMockResponse,
    )
except ImportError:
    from pytest_homeassistant_custom_component.common import MockConfigEntry
    from pytest_homeassistant_custom_component.test_util.aiohttp import (
        AiohttpClientMocker,
        AiohttpClientMockResponse,
    )

__all__ = ["AiohttpClientMockResponse", "AiohttpClientMocker", "MockConfigEntry"]

ANSWERED = {
    "question": "x",
    "state": "answered",
    "answer": "The Bahrain Grand Prix is on 14 March 2027.",
    "source": {
        "name": "F1 calendar 2027, all dates and results",
        "say": "Formula 1 (formula1.com)",
        "url": "https://formula1.com/x",
    },
}
