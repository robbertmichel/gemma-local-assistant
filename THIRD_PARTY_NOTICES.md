# Third-party licences and sources

Original project code remains under [MIT](LICENSE). The single [Apache License 2.0 text](licenses/Apache-2.0.txt) applies to the Apache components identified below, not to everything in this repository. Attribution describes the component's actual role; using a dependency does not mean its source was copied into our adapters.

## Apache 2.0 components

| Component used here | Obtained from | Relevant part |
| --- | --- | --- |
| LiteRT-LM and its Python API | [Google AI Edge / LiteRT-LM](https://github.com/google-ai-edge/LiteRT-LM) · [licence](https://github.com/google-ai-edge/LiteRT-LM/blob/main/LICENSE) | External `litert-lm-nightly` and `litert-lm-api-nightly` packages used by our LiteRT adapter; pinned versions in `benchmarks/litert-provenance.json`. |
| LiteRT Apple SDK integration | [Google AI Edge / LiteRT](https://github.com/google-ai-edge/LiteRT) · [licence](https://github.com/google-ai-edge/LiteRT/blob/main/LICENSE) | External `ai-edge-litert-sdk-apple-coreai-nightly`; installed package metadata declares Apache 2.0. Its separate `coreai-core` package declares BSD-3-Clause. |
| Splash inference engine | [incoai / Splash](https://github.com/incoai/splash) | Qwen programmer runtime. Version 1.9.3 at revision `0f6074d4fb75d46f692ba410fe993916ae7b6cec`; source/archive pins in `benchmarks/splash-provenance.json`. The installed archive supplies Apache 2.0 and its own notices. |
| oMLX kernel material inside Splash | [jundot / oMLX](https://github.com/jundot/omlx) | Splash attributes its int8 prefill fragment schedule to oMLX. Copyright 2025 oMLX contributors. This is inherited through Splash, not a separately embedded oMLX server. |
| Misaki text processing | [hexgrad / Misaki](https://github.com/hexgrad/misaki) | External speech text-processing dependency, installed version 0.9.4. |
| Hugging Face model tooling | [huggingface_hub](https://github.com/huggingface/huggingface_hub), [Transformers](https://github.com/huggingface/transformers), [Tokenizers](https://github.com/huggingface/tokenizers), [Safetensors](https://github.com/huggingface/safetensors), [Xet](https://github.com/huggingface/xet-core) | External downloads, model metadata, tokenization and tensor loading. Versions differ between the isolated app, voice, image and runtime environments. |
| SentencePiece | [Google / SentencePiece](https://github.com/google/sentencepiece) | External tokenizer dependency in voice/image environments. |
| Browserbase Python SDK | [browserbase / sdk-python](https://github.com/browserbase/sdk-python) | External dependency of the browser environment. |

Other installed Apache dependencies include [Requests](https://github.com/psf/requests), [DiskCache](https://github.com/grantjenks/python-diskcache), [python-multipart](https://github.com/Kludex/python-multipart), [importlib-metadata](https://github.com/python/importlib_metadata), [OpenTelemetry](https://github.com/open-telemetry/opentelemetry-python), [distro](https://github.com/python-distro/distro), [segments](https://github.com/cldf/segments), [csvw](https://github.com/cldf/csvw), [RFC3986](https://github.com/python-hyper/rfc3986), [OpenCV](https://github.com/opencv/opencv-python) and [tzdata](https://github.com/python/tzdata). Their parts are external HTTP/cache/upload/metadata/telemetry/platform/text/image/time-zone support, rather than copied project modules. Package licences must travel with any redistributed environment. Dual-licensed packages and packages containing LLVM exceptions or additional third-party licences must retain their exact bundled terms; this table does not relicense them or replace their notices.

Splash's complete [third-party notices](licenses/Splash-THIRD_PARTY_NOTICES.txt) are preserved verbatim from the installed archive. They include additional MIT/BSD components and upstream source links. Retain the runtime's original licence/notice files when copying or packaging its binaries. Preserve applicable notices for other bundled packages too; this is a targeted attribution list, not certification of every dependency in a distributable build.

## Assessed projects and model weights

[Codex](https://github.com/openai/codex) and [WarpGrid](https://github.com/cglab-public/warpgrid) are Apache-2.0 projects we assessed. This project has not incorporated their source in the components listed above. Their assessment alone does not make our own harness their derivative.

Model weights, converted weights, voices and assets retain their own model-specific terms. The Apache licence of an inference engine does not grant rights to every model it can load. See the [upstream credits](docs/REFERENCE.md#upstream-projects-and-model-sources) and pinned model provenance.
