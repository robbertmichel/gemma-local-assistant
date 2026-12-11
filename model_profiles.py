"""Model files and llama.cpp settings shared by the installer and app."""

from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PROFILE_FILE = ROOT / "models/gemma-profile"


@dataclass(frozen=True)
class ModelProfile:
    repo: str
    directory: Path
    files: tuple[str, ...]
    context: int
    draft: str | None = None
    projector: str | None = None
    checksums: tuple[str, ...] = ()
    revision: str = "main"

    @property
    def target(self) -> Path:
        return self.directory / self.files[0]


FULL = ModelProfile(
    "unsloth/gemma-4-26B-A4B-it-GGUF", ROOT / "benchmarks/gemma_mtp/models",
    ("gemma-4-26B-A4B-it-UD-Q4_K_M.gguf", "mtp-gemma-4-26B-A4B-it.gguf", "mmproj-BF16.gguf"),
    16_384, draft="mtp-gemma-4-26B-A4B-it.gguf", projector="mmproj-BF16.gguf",
)
MEDIUM = ModelProfile(
    "unsloth/gemma-4-12b-it-GGUF", ROOT / "models/12b",
    ("gemma-4-12b-it-Q5_K_M.gguf", "mtp-gemma-4-12b-it.gguf", "mmproj-BF16.gguf"),
    16_384, draft="mtp-gemma-4-12b-it.gguf", projector="mmproj-BF16.gguf",
)
SMALL = ModelProfile(
    "unsloth/gemma-4-E2B-it-GGUF", ROOT / "models/e2b",
    ("gemma-4-E2B-it-Q4_K_M.gguf", "mmproj-BF16.gguf"),
    8_192, projector="mmproj-BF16.gguf",
    revision="e3a2496ed4c0f928c7df4f62aba7d5174c28cd0a",
    checksums=(
        "f3504b387ee0962b2b041cf3691b1520118822642d67c5294f85ea62c68614b3",
        "5399938a59d07b2ad2c30a7e6e9e51519eab4f696f68eb7e9a0e0bc360b4af34",
    ),
)
PROFILES = {"small": SMALL, "medium": MEDIUM, "full": FULL}


def active_profile() -> ModelProfile:
    try:
        name = PROFILE_FILE.read_text().strip()
    except FileNotFoundError:
        return FULL
    if name in {"small-q4", "e2b"}:
        name = "small"
    return PROFILES[name]
