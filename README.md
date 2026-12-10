# Voice assistant

On macOS, double-click **Voice Assistant.app** in Finder, or double-click **Voice Assistant.command**. The launcher starts Gemma's local web interface and opens `http://127.0.0.1:8765` in your browser. The microphone stays off until you click **Record**; click **Stop** to transcribe with local Whisper, review the text, and send it when ready. Choose a Kokoro voice and enable **Speak replies on this Mac** if you want audio. The selected voice, speech setting, and light/dark theme are remembered in this browser. Chats are stored in browser local storage; **New conversation** clears the current chat. The anime icon in `web/static/gemma-avatar.png` was made for this interface.

The **Speech speed** slider starts at 1.2× and is remembered in this browser. It changes both spoken replies and new MP3 exports. The chat follows new replies at the bottom; the navigation and toolkit have separate scroll areas.

While Gemma is replying, the **Stop** button beside Send interrupts the current answer and Kokoro playback. Any text already shown stays visible, and your prompt is restored so you can edit or retry it.

Open **To-do & jobs** in the left panel to see Gemma's saved task list and installed Gemma schedules. Add or complete tasks there, or say “add Review DAMA to your to-do list”, “mark Review DAMA done”, `/todo list`, or `/jobs` in chat. Longer document work is tracked automatically with its current step and final state. The scheduled-jobs list currently includes the monthly Pi-hole hosts refresh; viewing it does not create a new schedule.

To show images found online, enable **Browse when needed** and click **Images**, then type a subject (or ask “show me photos of an Apple II”). Gemma shows up to three Wikimedia Commons images with artist, licence, and source links.

To create a new image locally, ask Gemma to draw or create an image, click **Create** and describe it, or type `/draw` followed by a description. Clear drawing requests go straight to FLUX rather than waiting for Gemma to print a command. Gemma uses the recent conversation to write a visual prompt, then FLUX.2 Klein 4B generates the image and displays it in chat. The first run downloads the 4-bit MLX model into `flux/cache`; finished PNGs and their prompt text files are kept in `flux/images`. This uses a separate `.venv-image` environment (`.venv-image/bin/python -m pip install mflux`). Gemma is unloaded before FLUX runs to leave memory for image generation. Generated pictures are best for illustrations and visual concepts; use code or SVG for exact labels and data charts.
The **Open flux files** item in the left menu opens that workfolder in Finder.

You can keep typing while Gemma works. **Steer** adds that text to the current request and restarts its generation in the same chat turn. **Stop** ends the request without sending new guidance.

For Excel workbooks, attach an `.xlsx` file or place it in **Gemma Files**, then ask Gemma about the workbook or click **Excel** in the composer. Gemma uses a local stdio MCP server to list workbooks, inspect sheets, read bounded ranges, inspect exact cells, run a read-only whole-workbook audit, create new workbooks, and save edited copies under `Gemma Files/excel-output`. Cell edits first preview the exact current and proposed values; the write requires that preview's token and refuses a changed source workbook. New copies are reopened to verify saved values. The audit reports stored formula errors, broken references, checked simple SUM totals, duplicate transaction IDs, and bank running-balance mismatches with sheet and cell references. It does not recalculate general formulas or verify accounting completeness, and it does not treat future months of an unfinished year as missing. Original workbooks are preserved.

For table questions, Gemma can filter up to 100,000 rows and 50 columns by an exact header, using text matching or numeric comparisons. The read-only result includes the full match count, up to 50 matching rows, and cell addresses for citations. Formula cells in returned rows show both their stored formula and cached result. `inspect_cell` also compares a simple same-sheet `SUM` against its cached result using saved operand values, and marks other formulas or missing caches as unverified. These checks do not recalculate the workbook.

For bookkeeping review requests involving an Excel workbook, Gemma loads [bookkeeping-review](web/skills/bookkeeping-review/SKILL.md) and offers read-only tools. She separates observed transactions, proposed entries, unresolved items, and verified conclusions; cites workbook cells; and does not assume a jurisdiction or accounting policy. This is a review workflow, not a general ledger or bank-to-book reconciliation system.

Excel tool calls are checked against the offered MCP schemas before execution. Run `.venv-app/bin/python -m web.tool_checks` to lint the Excel and document-search tool definitions after changing their parameters or descriptions.

For source-backed document search, click **Find** and ask a question, type `/find` followed by a topic, or ask Gemma to search your files. A read-only local document MCP indexes supported text files and PDFs in **Gemma Files**, refreshes changed files, and returns short passages with file and page references. Source links open the original file or PDF page; they are displayed in chat and are not spoken. The local SQLite index is `web/data/document-search.sqlite`. Search is text-based, so scanned PDFs without extractable text need OCR first.

Click **Open Gemma Files** in the left panel to open the local [Gemma Files](Gemma%20Files) folder in Finder. Copy supported documents there, then use **Refresh** in Document lab and select a file to attach it. Files in this folder are local and follow the same 50 MB limit as uploads.

You can ask Gemma “What files are in your folder?” or “Can you see the DAMA file?” She checks Gemma Files directly and can read a supported file you name or select. This access is limited to Gemma Files and selected uploads.

Gemma keeps persistent task notes in [Gemma Files/work](Gemma%20Files/work). Use `/work list` to see Markdown notes, `/work read notes.md` to read one, or `/work save notes.md` followed by a new line and text to save one. `/work append notes.md` adds text. Long DAMA extraction work saves its section checkpoint and chapter results there automatically, so progress survives a chat restart.

Gemma also uses a file in Gemma Files when your message names it unambiguously, such as “analyse the DAMA book”. A selected document stays selected for follow-up questions and is restored after a page reload or browser restart. Images are used for one chat attempt, then cleared even if that attempt is stopped; they are not restored after a page reload. Explicit image requests use the established Ollama vision model, which is unloaded afterward to leave memory for ordinary MTP text chat. Remove any attachment with × or start a new conversation to clear it. To split an attached PDF, say “Make a Markdown file for each chapter”; Gemma saves chapter files with PDF page markers in a subfolder of Gemma Files. Approved table narration is included. These files contain extracted text, so diagrams still need a separate visual description.

For a stopped PDF task, type **resume** or **continue** in chat. Gemma picks up the latest unfinished PDF task, reuses its saved results through the last completed chapter, and continues with the next chapter. This works after a browser or app restart; an attached PDF selects its unfinished task, while no attachment selects the most recently saved one. If a task stops during a chapter, that chapter starts again. Checkpoints begin only after a chapter finishes, so an older task cannot be resumed retroactively. The chat stream sends keepalive messages during long local model calls. A short “here is the book” message still waits for a clear task such as “list abbreviations and regulations in DAMA” or “summarise the PDF”. Chat failures are recorded locally in `web/data/chat-errors.log` without the prompt text.

To discuss a document or image, click **Attach file**, optionally type a question, then press **Send**. Supported files are TXT, Markdown, CSV, JSON, HTML, XML, Python, PDF, DOCX, XLSX, PNG, JPG/JPEG, and WebP. Images go to Gemma's local vision model; sending one without a question asks Gemma to describe it. The file stays local; text documents go to the local Gemma model, while XLSX files use the Excel MCP. Files can be up to 50 MB. PDFs are read in order: chapter bookmarks or printed chapter headings define sections when available, and long sections are split into 7,500-character parts. A request to summarise reports each part; other document tasks process parts silently and report task results. Abbreviation-and-regulation requests produce deduplicated lists by chapter with PDF page references; Gemma checks government sources for official links when browsing is enabled and marks links it cannot verify. A book-length task can take a while. Other document types still use the first 40,000 extracted characters. Scanned PDFs need OCR before upload.

Before reading or exporting a PDF, click **Review PDF tables**. The first scan compares detected table rows with the PDF's extracted text order. Flagged pages open with the rendered page, current reading order, and proposed narration. For each page, choose **Use this narration**, edit the proposed text first, **Keep current**, or **Skip page**. Choices are saved for that exact PDF. Gemma and the MP3 exporter wait until every flagged page has a choice. Table detection is heuristic, so inspect pages with complex or borderless tables even if no warning appears. The supplied DAMA PDF has 64 flagged pages.

For a specific diagram, attach the PDF and type **Describe the image on page 35** in the Message field, then press **Send**. Use the PDF page number; page 35 is printed as page 31 in the DAMA book. This direct request does not require the table review. Gemma uses its local vision capability to describe visible labels, arrows, and branches. If no captioned figure is detected, a direct page request examines the whole page. During full PDF reading or MP3 export, captioned figures are cropped and described as their pages are reached, and the descriptions are cached for later runs. The DAMA PDF has 118 detected figures; the first full pass can therefore take longer. Figure detection is heuristic and may miss uncaptained, scanned, or unusually laid-out images during a full-document read.

Click **Export MP3** to save spoken audio using the selected local Kokoro voice. It exports the attached file if one is selected; otherwise it exports text in the Message field, or Gemma's latest completed reply. To make an audiobook from a PDF, attach it and click **Export MP3** before pressing **Send**. The exporter works through the full document in short speech chunks and saves one MP3 without playing it. A book-length export can take hours. FFmpeg must be installed (`brew install ffmpeg`).

Google DeepMind's [Gemma reference implementation](https://github.com/google-deepmind/gemma) and [documentation](https://gemma-llm.readthedocs.io/en/latest/) are references for Gemma 4 model behavior, tokenization, and tool-use patterns. The package uses JAX; this app runs a quantized GGUF through llama.cpp and has its own local MCP tool handler.

For a browser task, type `/browse https://example.com What does this page say?` in the message field. The local llama.cpp model and Stagehand open Chrome, inspect the page, and return a sourced answer. Browser tasks require a full URL and a question.

With **Internet access → Browse when needed** on, Gemma decides whether a question needs current information. It searches Qwant first, uses a visible fallback search if Qwant is unavailable, opens a relevant page in local Chrome, and shows the source link with its answer. Turn the switch off for a fully local chat; this also disables `/browse` in the web interface. The search and browser filter use the default Pi-hole hosts-list source to omit blocked domains, ads, and sponsored material from what Stagehand reads. This is page filtering inside Gemma's browser, not a system-wide DNS installation. A per-user LaunchAgent refreshes the cached hosts list on the first day of each month at 09:00; browsing also refreshes a list older than 30 days when possible.

All active project Python environments use Homebrew Python 3.15.2. Install `python@3.15` and `python-tk@3.15` with Homebrew, then create the main environment with `python3.15 -m venv .venv-app` and `.venv-app/bin/python -m pip install -r requirements-app.txt`.

After changing the app code, rebuild its local macOS wrapper with `.venv-app/bin/python setup_app.py py2app -A`, then replace `Voice Assistant.app` with `dist/Voice Assistant.app`. Alias mode keeps the Python environment and source files in this project folder.

Run the assistant from this directory with the main environment:

```bash
.venv-app/bin/python assistant.py
```

By default, voice mode waits for **Hey Gemma**. Say `Hey Gemma, tell me a joke` in one utterance, or say `Hey Gemma`, pause, then speak the request. Follow-up requests do not need the phrase for two minutes after each reply. After that, say **Hey Gemma** again. Speech outside the active window is ignored.

Browser replies start preparing speech when Gemma completes the first sentence. Kokoro generates speech locally and the browser plays each sentence. Markdown formatting is removed from speech while the written reply keeps its original formatting. CLI voice mode also speaks completed sentences during generation.

To play videos without the microphone opening, use typed input:

```bash
.venv-app/bin/python assistant.py --no-listen
```

For the previous voice behavior without the activation phrase:

```bash
.venv-app/bin/python assistant.py --always-listen
```

Kokoro and Whisper run locally. Microphone transcription uses multilingual **Whisper small**. Speech output uses **Kokoro-82M v1.0, FP16 weights, MLX/Metal**. The default is `bf_emma`, a British voice that may feel a little closer to Australian English. The web voice selector also offers `af_heart` and `af_bella`, both American voices. Kokoro v1.0 has no official Australian voice. The model and all three voices are stored in `models/kokoro-82m-v1.0-fp16`. Ordinary text chat uses a 26B-A4B Q4 GGUF model in llama.cpp with its matching MTP draft assistant and a 16K-token context. The private text server starts on demand at `127.0.0.1:18082`. Explicit image requests use the established Ollama vision model instead, with the text server stopped first; that vision model unloads before speech begins. Model files are in `benchmarks/gemma_mtp/models`. PDFs are read in sections of up to 18,000 characters; other text attachments include up to 48,000 characters in one request. The separate Stagehand browser agent is documented in [browser_agent/README.md](browser_agent/README.md).

The FP16 speech worker uses a separate Python 3.15.2 environment. Misaki 0.9.4 still declares Python <3.13, so its metadata check must be overridden; local FP16 generation has been verified on 3.15.2. To rebuild the environment and model:

```bash
python3.15 -m venv .venv-mlx315
.venv-mlx315/bin/python -m pip install --ignore-requires-python -r voice/requirements-mlx.txt
.venv-mlx315/bin/python -m spacy download en_core_web_sm
.venv-mlx315/bin/python -m voice.build_mlx_model
```

You can also start the web interface with `.venv-app/bin/python app.py` or `.venv-app/bin/python web_server.py`. **Check model updates** compares Kokoro, Gemma 4 26B GGUF, and FLUX with their Hugging Face versions. **Download updates** appears when a file this project uses is newer or missing. Downloads are manual; restart the assistant after updating Gemma. Internet access uses the same Gemma 4 26B server for Stagehand browsing. The **Open WebUI** link starts the separate Docker service and opens it at `http://localhost:3000`; it remains configured for the older Ollama model. `nomic-embed-text` remains available for embeddings. The app's Gemma GGUF target, MTP assistant, and vision projector are managed separately from that Docker service.
