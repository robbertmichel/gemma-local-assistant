"""Inventory every first-party module without executing imports or services."""

import ast
from collections import Counter
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
MEASURED = {
    "local_gemma.py": "Body/header cancellation measured; runtime/readiness waits tested; native abort pending",
    "browser_agent/pihole_filter.py": "Hosts parsing comparison measured; streaming selected; DOM filtering pending",
    "browser_agent/page_compact.py": "Real Chrome DOM compaction timing/JS heap comparison; bounded link loop selected",
    "web/jobs.py": "Status polling/expiry comparison measured; expired-ID-only scan selected",
    "web/storage.py": "Validated upload copy buffer comparison measured; 256KiB selected; image decode pending",
    "web/task_store.py": "500-task persistence comparison measured; current JSON writer retained; schedules excluded",
    "model_transport.py": "Real loopback HTTP cancellation comparison; no model-memory claim",
    "voice/audio_pcm.py": "PCM alternatives measured; C chosen",
    "voice_engine.py": "PCM and Kokoro startup/response/codec boundaries measured; lifecycle tests",
    "voice/mlx_worker.py": "PCM and Kokoro startup/synthesis boundaries measured; not full playback qualification",
    "voice/worker_protocol.py": "Readiness and response pipe alternatives measured; bounded framing and lifecycle tests",
    "voice/native_checker.py": "C++ base checker selected after repeated recording/robustness trials",
    "native/whisper_check/main.cpp": "Confidence/silence/recording boundaries measured; multilingual limits recorded",
    "voice/whisper_check_worker.py": "Python reference measured; C++ production default",
    "voice/transcription_check.py": "Comparison baseline measured; checker alternatives in report",
    "voice/transcription.py": "Wake-filter baseline measured",
    "voice/speech_text.py": "Cleanup/sentence baselines measured",
    "voice/apple_transcription.py": "Earlier Apple backend/retention measurements",
    "voice/apple_speech/Analysis.swift": "Earlier Apple backend/retention measurements",
    "voice/apple_speech/Main.swift": "Earlier Apple helper measurements",
    "web/context_filter.py": "History-filter baseline measured",
    "web/document_search.py": "Chunk/full-index/search comparison measured; scandir selected",
    "web/workbook_audit.py": "Repeated-range audit comparison measured; bounded totals cache selected",
    "web/diagnostics.py": "Read-only CLI startup/RSS measured; no model imports or worker starts",
    "web/static/transcription_review.js": "Bounded visible word alignment measured; full transcript evidence/choices preserved",
    "web/excel_mcp_server.py": "Streaming/eager values boundary measured; full tools pending",
    "attachments.py": "Bounded UTF-8 retention and plain-PDF extraction measured; DOCX/image boundaries pending",
    "pdf_sections.py": "Plain-PDF backend comparison only; chapter path pending",
    "pdf_chapter_export.py": "Chapter assembly/write comparison measured; section writes selected; parsing excluded",
}


def main() -> None:
    command = ["rg", "--files"]
    for pattern in ("*.py", "*.js", "*.swift", "*.rs", "*.c", "*.cpp",
                    "!test_*", "!**/test_*", "!benchmarks/**", "!build/**", "!dist/**"):
        command.extend(["-g", pattern])
    paths = sorted(subprocess.check_output(command, cwd=ROOT, text=True).splitlines())
    rows = []
    for name in paths:
        path = ROOT/name
        source = path.read_text()
        imports = []
        if path.suffix == ".py":
            tree = ast.parse(source, filename=name)
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    imports.extend(alias.name for alias in node.names)
                elif isinstance(node, ast.ImportFrom) and node.module:
                    imports.append(node.module)
        rows.append({"module": name, "lines": len(source.splitlines()),
                     "group": path.relative_to(ROOT).parts[0] if "/" in name else "root",
                     "imports": sorted(set(imports)),
                     "coverage": MEASURED.get(name, "Inventoried; individual benchmark/review pending")})
    report = {"modules": len(rows), "groups": dict(Counter(row["group"] for row in rows)),
              "boundary_covered_files": sum(row["module"] in MEASURED for row in rows),
              "limits": "Coverage describes measured boundaries, not complete module qualification. AST inventory is not runtime review or a performance result. Existing raw benchmark scripts at root remain listed as tooling.",
              "rows": rows}
    Path(__file__).with_name("module-inventory.json").write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps({key: value for key, value in report.items() if key != "rows"}, indent=2))


if __name__ == "__main__":
    main()
