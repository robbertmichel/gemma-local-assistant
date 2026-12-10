"""Build local FP16 Kokoro v1.0 weights for MLX Audio."""

import json
import shutil
from pathlib import Path

import mlx.core as mx
from huggingface_hub import snapshot_download


REPO = "mlx-community/Kokoro-82M-bf16"
OUTPUT = Path(__file__).resolve().parents[1] / "models" / "kokoro-82m-v1.0-fp16"
FILES = ("config.json", "kokoro-v1_0.safetensors",
         "voices/af_heart.safetensors", "voices/af_bella.safetensors",
         "voices/bf_emma.safetensors")


def convert_file(source: Path, target: Path) -> int:
    weights = mx.load(str(source))
    converted = {name: value.astype(mx.float16) for name, value in weights.items()}
    target.parent.mkdir(parents=True, exist_ok=True)
    mx.save_safetensors(str(target), converted)
    return len(converted)


def build() -> None:
    source = Path(snapshot_download(REPO, revision="main", allow_patterns=list(FILES)))
    OUTPUT.mkdir(parents=True, exist_ok=True)
    model_count = convert_file(source / "kokoro-v1_0.safetensors",
                               OUTPUT / "model.safetensors")
    voice_count = sum(convert_file(source / f"voices/{voice}.safetensors",
                                   OUTPUT / f"voices/{voice}.safetensors")
                      for voice in ("af_heart", "af_bella", "bf_emma"))
    shutil.copy2(source / "config.json", OUTPUT / "config.json")
    (OUTPUT / "BUILD_INFO.json").write_text(json.dumps({
        "source_repo": REPO, "source_revision": source.name,
        "precision": "float16", "runtime": "MLX/Metal",
        "model_tensors": model_count, "voice_tensors": voice_count,
    }, indent=2) + "\n")
    print(OUTPUT)


if __name__ == "__main__":
    build()
