"""User-defined, local slash shortcuts for chat prompts."""

import json
import re
from pathlib import Path
from threading import RLock


ACTION_FILE = Path(__file__).resolve().parent / "data" / "actions.json"
LOCK = RLock()
RESERVED = {"find", "search-files", "excel", "draw", "create-image", "image", "images",
            "browse", "todo", "jobs", "work"}
NAME = re.compile(r"^[a-z][a-z0-9-]{0,31}$")


def list_actions() -> list[dict[str, str]]:
    with LOCK:
        if not ACTION_FILE.exists():
            return []
        data = json.loads(ACTION_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []


def save_actions(actions: list[dict[str, str]]) -> None:
    with LOCK:
        ACTION_FILE.parent.mkdir(parents=True, exist_ok=True)
        temporary = ACTION_FILE.with_suffix(".tmp")
        temporary.write_text(json.dumps(actions, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temporary.replace(ACTION_FILE)


def upsert_action(name: str, template: str) -> dict[str, str]:
    name = name.strip().removeprefix("/").lower()
    template = template.strip()
    if not NAME.fullmatch(name) or name in RESERVED:
        raise ValueError("Choose a name of 1–32 letters, numbers, or hyphens that is not a built-in command")
    if not template or len(template) > 2000 or template.count("{input}") != 1:
        raise ValueError("Use a template under 2,000 characters with {input} exactly once")
    with LOCK:
        actions = [item for item in list_actions() if item["name"] != name]
        if len(actions) >= 50:
            raise ValueError("You can save up to 50 actions")
        action = {"name": name, "template": template}
        actions.append(action)
        save_actions(sorted(actions, key=lambda item: item["name"]))
        return action


def delete_action(name: str) -> bool:
    with LOCK:
        actions = list_actions()
        kept = [item for item in actions if item["name"] != name]
        if len(kept) == len(actions):
            return False
        save_actions(kept)
        return True


def expand_action(prompt: str) -> str:
    match = re.match(r"^/([a-z][a-z0-9-]{0,31})(?:\s+([\s\S]*))?$", prompt, re.I)
    if not match or match.group(1).lower() in RESERVED:
        return prompt
    action = next((item for item in list_actions() if item["name"] == match.group(1).lower()), None)
    if action is None:
        return prompt
    user_input = (match.group(2) or "").strip()
    if not user_input:
        raise ValueError(f"Add a description after /{action['name']}")
    return action["template"].replace("{input}", user_input)
