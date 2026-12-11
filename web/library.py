"""Read files deliberately placed in Gemma's local drop folder."""

from pathlib import Path
import re

from werkzeug.datastructures import FileStorage

from attachments import MAX_BYTES
from web.storage import ALLOWED, save_upload


FOLDER = Path(__file__).resolve().parents[1] / "Gemma Files"


def list_files() -> list[dict]:
    FOLDER.mkdir(exist_ok=True)
    files = []
    for path in FOLDER.rglob("*"):
        relative = path.relative_to(FOLDER)
        if any(part.startswith(".") for part in relative.parts) or path.is_symlink() or not path.is_file():
            continue
        if path.suffix.lower() not in ALLOWED:
            continue
        size = path.stat().st_size
        if 0 < size <= MAX_BYTES:
            files.append({"name": relative.as_posix(), "bytes": size,
                          "pdf": path.suffix.lower() == ".pdf"})
    return sorted(files, key=lambda item: item["name"].casefold())


def folder_reply(prompt: str) -> str | None:
    """Answer explicit questions about Gemma's permitted local folder."""
    words = prompt.casefold()
    about_files = bool(re.search(r"\b(files?|folders?|documents?|pdfs?)\b", words))
    asks_access = bool(re.search(r"\b(can you|do you|what|which|list|show|where|access|see|have)\b", words))
    if not (about_files and asks_access):
        return None
    if not (re.search(r"gemma files|your folder|local folder|my (?:files|documents|pdf)|dama", words)
            or re.search(r"(?:folders? or files?|files? or folders?)", words)):
        return None
    files = list_files()
    if "dama" in words:
        matching = [item["name"] for item in files if "dama" in item["name"].casefold()]
        if matching:
            pdfs = [name for name in matching if name.casefold().endswith(".pdf")]
            return (f"Yes. I can access {pdfs[0] if pdfs else matching[0]} in Gemma Files. "
                    f"There are {len(matching)} DAMA files or chapter files there. "
                    "Ask me to read a named file, or select one in Document lab.")
        return "I can access Gemma Files, but I don't see a DAMA file there right now."
    if not files:
        return "I can access my Gemma Files folder, but it contains no supported documents right now."
    direct = [item["name"] for item in files if "/" not in item["name"]]
    folders = sorted({item["name"].split("/", 1)[0] for item in files if "/" in item["name"]})
    names = direct[:8] + [f"{name}/" for name in folders[:8]]
    return (f"Yes. I can access Gemma Files, my local document folder. "
            f"It has {len(files)} supported files: {', '.join(names)}"
            f"{'…' if len(direct) > 8 or len(folders) > 8 else '.'} "
            "I can read a file you name or select; I cannot browse other folders on your Mac.")


def attach_file(name: str) -> dict:
    if not isinstance(name, str) or not name or Path(name).is_absolute() or ".." in Path(name).parts:
        raise ValueError("Choose a file in Gemma Files")
    path = FOLDER / name
    if (path.is_symlink() or not path.is_file() or path.suffix.lower() not in ALLOWED
            or not path.resolve().is_relative_to(FOLDER.resolve())):
        raise ValueError("That file is not available in Gemma Files")
    size = path.stat().st_size
    if not 0 < size <= MAX_BYTES:
        raise ValueError("Choose a nonempty file under 50 MB")
    with path.open("rb") as stream:
        identifier, saved_name = save_upload(FileStorage(stream=stream, filename=path.name))
    return {"id": identifier, "name": saved_name,
            "pdf": saved_name.lower().endswith(".pdf")}


def mentioned_file(prompt: str) -> Path | None:
    """Use a dropped document only when its distinctive name is in the request."""
    words = set(re.findall(r"[a-z0-9]{4,}", prompt.casefold()))
    words.discard("gemma")  # The assistant's name is not a request for gemma-avatar.png.
    matches = []
    for item in list_files():
        stem = Path(item["name"]).stem.casefold()
        distinctive = set(re.findall(r"[a-z0-9]{4,}", stem))
        distinctive.discard("gemma")
        if distinctive & words:
            matches.append(FOLDER / item["name"])
    direct = [path for path in matches if path.parent == FOLDER]
    if len(direct) == 1:
        return direct[0]
    return matches[0] if len(matches) == 1 else None
