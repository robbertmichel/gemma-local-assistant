"""Small, explicit chat commands for Gemma's persistent task list."""

import re
from datetime import datetime, timedelta

from web.task_store import add_task, list_tasks, scheduled_jobs, update_task


def is_progress_question(prompt: str) -> bool:
    text = prompt.strip().casefold()
    return (bool(re.fullmatch(r"how far are you(?:\s+(?:with|on)\s+.+)?[?.!]?", text))
            or bool(re.fullmatch(r"(?:give|provide|show|tell me|any|what(?:'s| is))?\s*(?:me\s+)?(?:an?\s+)?update(?:\s+(?:on|about|with)\s+.+)?[?.!]?", text))
            or bool(re.search(r"\b(?:update|progress|status)\b.*\b(?:chapter|document|dama|book|task|extract|abbreviation|regulation)\b", text))
            or bool(re.search(r"\b(?:progress|status)\b.*\b(?:task|extract|dama|abbreviation|regulation)\b", text))
            or bool(re.fullmatch(r"are you (?:still )?working(?: on (?:it|the task))?[?.!]?", text))
            or bool(re.search(r"\b(?:still|currently|right now)\b.*\b(?:processing|extracting|working)\b", text))
            or bool(re.search(r"\b(?:processing|extracting|working)\b.*\b(?:dama|chapter|document|abbreviations|regulations)\b", text))
            or bool(re.fullmatch(r"(?:is gemma|are you) (?:actually )?doing anything[?.!]?", text))
            or bool(re.search(r"\b(?:how(?:'s| is)|what(?:'s| is))\b.*\b(?:dama|chapter|extraction|task)\b", text))
            or bool(re.search(r"\b(?:chapter|dama|extraction|task)\b.*\b(?:progress|going|done|finished|stalled|thick)\b", text))
            or bool(re.search(r"\b(?:heartbeat|last progress|stalled)\b", text)))


def refers_to_dama(history: list[dict]) -> bool:
    recent = " ".join(str(item.get("content", "")) for item in history[-6:])
    return bool(re.search(r"\bDAMA\b|Document and Content Management|sections? 131", recent, re.I))


def status_intent(prompt: str, history: list[dict]) -> bool:
    if is_progress_question(prompt):
        return True
    text = prompt.strip().casefold()
    if not refers_to_dama(history):
        return False
    if re.search(r"\b(?:current status|task status|persistent records)\b", text):
        return True
    if re.fullmatch(r"(?:yes|sure|go ahead|please do|carry on)[?.!]?", text):
        last = history[-1] if history else {}
        claim = str(last.get("content", "")) if last.get("role") == "assistant" else ""
        return bool(re.search(r"\b(?:processing|extracting|working)\b.*\b(?:continue|proceed|next)\b", claim, re.I))
    return False


def task_facts() -> str:
    """Current task ledger facts for Gemma's system prompt."""
    tasks = sorted(list_tasks(), key=lambda item: item.get("updated", ""), reverse=True)
    active = [item for item in tasks if item["state"] == "doing"]
    dama = next((item for item in tasks if "dama" in item["title"].casefold()
                 and "extract" in item["title"].casefold()), None)
    facts = ["Verified task ledger: " + (f"{len(active)} task(s) marked doing." if active else "No tasks marked doing.")]
    if dama:
        facts.append(f"DAMA extraction: {dama['state']}; {dama.get('progress') or 'no progress recorded'}; last update {dama.get('updated') or 'unknown'}.")
    facts.append("Only a task marked doing with a recent heartbeat may be described as currently running. A completed task must not be resumed by conversational agreement alone.")
    return " ".join(facts)


def correct_false_dama_claim(answer: str, prompt: str, history: list[dict]) -> str | None:
    """Block invented ongoing DAMA work before any model tokens reach the client."""
    context = prompt + " " + " ".join(str(item.get("content", "")) for item in history[-6:])
    if not re.search(r"\bDAMA\b|Document and Content Management|sections? 131", context, re.I):
        return None
    tasks = list_tasks()
    extraction = next((item for item in sorted(tasks, key=lambda x: x.get("updated", ""), reverse=True)
                       if "dama" in item["title"].casefold() and "extract" in item["title"].casefold()), None)
    if not extraction or extraction["state"] != "done":
        return None
    if any(item["state"] == "doing" and "dama" in item["title"].casefold() for item in tasks):
        return None
    if not re.search(r"\b(?:currently|now|still)\s+(?:processing|extracting|working)|\b(?:moving from|starting the next|will now (?:output|extract|process))\b|\bsections?\s+131\s+(?:to|through|-)\s+135\b", answer, re.I):
        return None
    return (f"Correction: The DAMA extraction is already done. {extraction.get('progress') or 'Completion is recorded'}. "
            "No separate granular extraction job is recorded or running.")


def progress_reply(prompt: str, history: list[dict] | None = None) -> str | None:
    """Report persisted task state, never inferred work from chat history."""
    if not status_intent(prompt, history or []):
        return None
    text = prompt.strip().casefold()
    tasks = list_tasks()
    terms = [word for word in ("dama", "extract", "abbreviation", "regulation") if word in text]
    candidates = [task for task in tasks if not terms
                  or any(word in task["title"].casefold() for word in terms)]
    candidates.sort(key=lambda item: item.get("updated", ""), reverse=True)
    task = next((item for item in candidates if item["state"] == "doing"), None)
    if task is None:
        task = next((item for item in candidates if item["state"] in {"error", "stopped", "todo"}), None)
    if task is None:
        task = next((item for item in candidates if item["state"] == "done"), None)
    if task is None:
        return "I have no matching task record, so I can't verify progress."
    if task["state"] == "doing":
        stamp = task.get("heartbeat_at") or task.get("updated")
        try:
            fresh = datetime.fromisoformat(stamp) >= datetime.now().astimezone() - timedelta(seconds=45)
        except (TypeError, ValueError):
            fresh = False
        activity = "Worker heartbeat is recent" if fresh else "Worker heartbeat is stale; I can't confirm it is running"
        return (f"{task['title']}: {task['progress'] or 'no progress recorded'}. "
                f"{activity}. Last recorded progress: {task.get('progress_at') or 'unknown'}.")
    return (f"{task['title']} is {task['state']}: {task['progress'] or 'no progress recorded'}. "
            f"Last update: {task.get('updated') or 'unknown'}. No work is currently recorded as running.")


def task_command(prompt: str) -> str | None:
    text = prompt.strip()
    add = re.match(r"^/todo add\s+(.+)$", text, re.I)
    if not add:
        add = re.match(r"^add\s+(.+?)\s+to\s+(?:your|the)\s+to[- ]do\s+list[.!]?$", text, re.I)
    if add:
        item = add_task(add.group(1).strip())
        return f"Added to my to-do list: {item['title']}"
    done = re.match(r"^/todo done\s+(.+)$", text, re.I)
    if not done:
        done = re.match(r"^mark\s+(.+?)\s+(?:as\s+)?done[.!]?$", text, re.I)
    if done:
        title = done.group(1).strip().casefold()
        matches = [item for item in list_tasks() if item["title"].casefold() == title]
        if len(matches) != 1:
            return "I couldn't identify one matching task. Open To-do to choose it."
        update_task(matches[0]["id"], state="done")
        return f"Marked done: {matches[0]['title']}"
    if re.fullmatch(r"/todo(?: list)?|(?:show|what(?:'s| is) on)\s+(?:your|the)\s+to[- ]do\s+list\??", text, re.I):
        tasks = [item for item in list_tasks() if item["state"] != "done"]
        return ("My to-do list is empty." if not tasks else
                "My to-do list:\n" + "\n".join(
                    f"- {item['title']} ({item['state']})" for item in tasks[:20]))
    if re.fullmatch(r"/jobs|(?:show|list)\s+(?:your\s+)?scheduled jobs\??", text, re.I):
        jobs = scheduled_jobs()
        return ("I have no scheduled jobs." if not jobs else
                "My scheduled jobs:\n" + "\n".join(
                    f"- {job['title']}: {job['schedule']} ({'active' if job['active'] else 'not loaded'})"
                    for job in jobs))
    return None
