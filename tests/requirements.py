"""Print what the parts of Home Assistant that the tests set up need.

Home Assistant installs the packages of an integration when it is set up. The
tests have no network, so they are installed before:

    python tests/requirements.py | pip install -r /dev/stdin
"""

import json
from pathlib import Path

import homeassistant

COMPONENTS = Path(homeassistant.__file__).parent / "components"
SET_UP = ["assist_pipeline", "conversation", "diagnostics", "intent", "light", "person"]


def requirements() -> list[str]:
    """Return the packages of these components and of all they depend on."""
    left, seen, found = list(SET_UP), set(), set()
    while left:
        name = left.pop()
        manifest = COMPONENTS / name / "manifest.json"
        if name in seen or not manifest.exists():
            continue
        seen.add(name)
        data = json.loads(manifest.read_text("utf-8"))
        found |= set(data.get("requirements", []))
        left += data.get("dependencies", []) + data.get("after_dependencies", [])
    return sorted(found)


if __name__ == "__main__":
    print("\n".join(requirements()))
