"""Small desktop control panel for Open WebUI and model updates."""

import json
import os
import queue
import signal
import subprocess
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk
from typing import Callable

from model_updates import UpdateStatus, check_updates, download_updates
from mp3_export import export_mp3
from pdf_review_window import open_review_window
from pdf_table_review import scan_pdf


def launch_control_panel(open_gemma_chat: Callable[[], None],
                         open_webui_window: Callable[[], None]) -> None:
    root = tk.Tk()
    root.title("Voice Assistant")
    root.geometry("700x440")
    status_text = tk.StringVar(value="Type a message below, or start voice mode.")
    events = queue.Queue()
    available = []
    assistant_process = None
    assistant_mode = None
    attachment = tk.StringVar(value="")
    pending_attachment = None
    last_reply = ""

    frame = ttk.Frame(root, padding=16)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text="Voice Assistant", font=("Helvetica", 17)).pack(anchor="w")
    ttk.Label(frame, textvariable=status_text, wraplength=570).pack(anchor="w", pady=8)
    intro = ("Ready to chat. Type a message or attach a document, then press Send.\n\n"
             "The microphone stays off until you click Start voice assistant.")
    details = tk.Text(frame, height=6, width=70, state="normal")
    details.insert("1.0", intro)
    details.configure(state="disabled")
    details.pack(fill="both", expand=True)
    buttons = ttk.Frame(frame)
    buttons.pack(fill="x", pady=10)
    message_row = ttk.Frame(frame)
    message_row.pack(fill="x", pady=(0, 10))
    ttk.Label(message_row, text="Message:").pack(side="left", padx=(0, 8))
    message = ttk.Entry(message_row)
    message.pack(side="left", fill="x", expand=True, padx=(0, 8))
    ttk.Label(frame, text="To read a page: /browse https://example.com What does it say?").pack(
        anchor="w")
    web_buttons = ttk.Frame(frame)
    web_buttons.pack(fill="x", pady=(8, 0))
    tools = ttk.Frame(frame)
    tools.pack(fill="x")

    def show(lines: str) -> None:
        details.configure(state="normal")
        details.delete("1.0", "end")
        details.insert("1.0", lines)
        details.configure(state="disabled")

    def append_line(line: str) -> None:
        details.configure(state="normal")
        if details.get("1.0", "end-1c") == intro:
            details.delete("1.0", "end")
        details.insert("end", line)
        details.see("end")
        details.configure(state="disabled")

    def background(action: Callable[[], object], event: str) -> None:
        def worker() -> None:
            try:
                events.put((event, action()))
            except Exception as exc:
                events.put(("error", str(exc)))
        threading.Thread(target=worker, daemon=True).start()

    def check() -> None:
        check_button.configure(state="disabled")
        download_button.configure(state="disabled")
        status_text.set("Checking Hugging Face model revisions...")
        background(check_updates, "checked")

    def download() -> None:
        download_button.configure(state="disabled")
        status_text.set("Downloading selected model updates...")
        background(lambda: download_updates(available), "downloaded")

    def start_assistant(typed: bool = False) -> None:
        nonlocal assistant_process, assistant_mode
        if assistant_process is not None and assistant_process.poll() is None:
            return
        try:
            assistant_process = subprocess.Popen(
                [str(Path(__file__).resolve().parent / ".venv-app/bin/python"),
                 "-u", "assistant.py"] + (["--no-listen"] if typed else []),
                cwd=Path(__file__).resolve().parent,
                stdin=subprocess.PIPE if typed else subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                env={**os.environ, "ASSISTANT_GUI": "1", "KOKORO_VOICE": {
                    "Emma (British)": "bf_emma", "Heart (American)": "af_heart",
                    "Bella (American)": "af_bella"}[voice_choice.get()]},
            )
        except OSError as exc:
            status_text.set(f"Could not start assistant: {exc}")
            return
        assistant_mode = "typed" if typed else "voice"
        start_button.configure(state="disabled")
        stop_button.configure(state="normal")
        voice_selector.configure(state="disabled")
        status_text.set("Typing mode. Microphone is off." if typed else
                        "Listening. Say 'Hey Gemma' followed by your request.")

        process = assistant_process

        def watch() -> None:
            assert process.stdout is not None
            for line in process.stdout:
                if line.startswith("@reply_complete:"):
                    events.put(("reply_complete", json.loads(line[len("@reply_complete:"):])))
                else:
                    events.put(("assistant_output", line))
            events.put(("assistant_stopped", process.wait()))

        threading.Thread(target=watch, daemon=True).start()

    def stop_assistant() -> None:
        if assistant_process is not None and assistant_process.poll() is None:
            assistant_process.send_signal(signal.SIGINT)
            status_text.set("Stopping assistant...")

    def send_message(_event=None) -> None:
        nonlocal pending_attachment
        text = message.get().strip()
        if not text and not attachment.get():
            return
        if assistant_process is None or assistant_process.poll() is not None:
            start_assistant(typed=True)
        if assistant_mode != "typed" or assistant_process is None or assistant_process.stdin is None:
            status_text.set("Stop voice mode before typing a message.")
            return
        try:
            payload = ("@attachment:" + json.dumps({"path": attachment.get(), "question": text})
                       if attachment.get() else text)
            assistant_process.stdin.write(payload + "\n")
            assistant_process.stdin.flush()
        except OSError as exc:
            status_text.set(f"Could not send message: {exc}")
            return
        default_question = ("Summarise this PDF chapter by chapter."
                            if Path(attachment.get()).suffix.lower() == ".pdf" else "Summarise this file.")
        append_line(f"You: {text or default_question}"
                    + (f" [file: {Path(attachment.get()).name}]" if attachment.get() else "") + "\n")
        message.delete(0, "end")
        if Path(attachment.get()).suffix.lower() == ".pdf":
            pending_attachment = attachment.get()
        else:
            attachment.set("")
        status_text.set("Gemma is responding. Microphone is off.")

    def attach_file() -> None:
        path = filedialog.askopenfilename(
            title="Attach a document",
            filetypes=[("Documents", "*.txt *.md *.csv *.json *.html *.htm *.xml *.py *.pdf *.docx"),
                       ("All files", "*")])
        if path:
            attachment.set(path)
            status_text.set(f"Attached {Path(path).name}. For a figure, type 'Describe image on page 35'; review tables before reading the full PDF.")

    def review_tables() -> None:
        path = attachment.get()
        if not path or Path(path).suffix.lower() != ".pdf":
            status_text.set("Attach a PDF first, then click Review PDF tables.")
            return
        status_text.set("Checking PDF tables and reading order...")
        background(lambda: (path, scan_pdf(path)[1]), "pdf_scanned")

    def save_mp3() -> None:
        source_path = attachment.get() or None
        source_text = "" if source_path else (message.get().strip() or last_reply)
        if not source_path and not source_text:
            status_text.set("Attach a file, type text, or wait for Gemma's reply first.")
            return
        output = filedialog.asksaveasfilename(title="Save spoken MP3", defaultextension=".mp3",
                                              initialfile="Gemma.mp3",
                                              filetypes=[("MP3 audio", "*.mp3")])
        if not output:
            return
        voice = {"Emma (British)": "bf_emma", "Heart (American)": "af_heart",
                 "Bella (American)": "af_bella"}[voice_choice.get()]
        mp3_button.configure(state="disabled")
        status_text.set("Creating MP3 with local Kokoro. Long documents may take a while...")
        background(lambda: export_mp3(output, voice, text=source_text, path=source_path), "mp3_saved")

    start_button = ttk.Button(buttons, text="Start voice assistant", command=start_assistant)
    start_button.pack(side="left", padx=(0, 8))
    stop_button = ttk.Button(buttons, text="Stop assistant", command=stop_assistant,
                             state="disabled")
    stop_button.pack(side="left", padx=(0, 8))
    ttk.Label(buttons, text="Voice:").pack(side="left", padx=(8, 4))
    voice_choice = tk.StringVar(value="Emma (British)")
    voice_selector = ttk.Combobox(buttons, textvariable=voice_choice, state="readonly",
                                  values=("Emma (British)", "Heart (American)",
                                          "Bella (American)"), width=18)
    voice_selector.pack(side="left")
    ttk.Button(message_row, text="Attach file", command=attach_file).pack(side="left", padx=(0, 8))
    ttk.Button(message_row, text="Send", command=send_message).pack(side="left")
    mp3_button = ttk.Button(message_row, text="Export MP3", command=save_mp3)
    mp3_button.pack(side="left", padx=(8, 0))
    message.bind("<Return>", send_message)

    ttk.Button(web_buttons, text="Open WebUI window",
               command=lambda: background(open_webui_window, "window_opened")).pack(
                   side="left", padx=(0, 8))
    ttk.Button(web_buttons, text="Open in browser",
               command=lambda: background(open_gemma_chat, "opened")).pack(side="left", padx=(0, 8))
    check_button = ttk.Button(tools, text="Check for updates", command=check)
    check_button.pack(side="left", padx=(0, 8))
    ttk.Button(tools, text="Review PDF tables", command=review_tables).pack(side="left", padx=(0, 8))
    download_button = ttk.Button(tools, text="Download updates", command=download,
                                 state="disabled")
    download_button.pack(side="left")

    def poll() -> None:
        nonlocal available, last_reply, pending_attachment
        while not events.empty():
            event, result = events.get_nowait()
            if event == "opened":
                status_text.set("Gemma chat is ready in your browser.")
            elif event == "window_opened":
                status_text.set("Open WebUI is opening in a desktop window.")
            elif event == "assistant_output":
                append_line(result)
            elif event == "reply_complete":
                last_reply = result
                if pending_attachment and attachment.get() == pending_attachment:
                    attachment.set("")
                    pending_attachment = None
            elif event == "mp3_saved":
                mp3_button.configure(state="normal")
                status_text.set(f"MP3 saved: {result}")
            elif event == "pdf_scanned":
                path, review = result
                if review["issues"]:
                    open_review_window(root, path, lambda: status_text.set(
                        "PDF table review complete. Ready to read or export."))
                    remaining = len(review["issues"]) - len(review["choices"])
                    status_text.set(f"Review {remaining} uncertain table pages before reading or exporting.")
                else:
                    status_text.set("No uncertain table pages detected. The PDF is ready.")
            elif event == "assistant_stopped":
                start_button.configure(state="normal")
                stop_button.configure(state="disabled")
                voice_selector.configure(state="readonly")
                status_text.set("Assistant stopped. Microphone is off.")
            elif event == "checked":
                available = result
                lines = [f"{s.repo_id}: {'update available' if s.needs_update else 'current'}"
                         for s in available]
                show("\n".join(lines))
                status_text.set("Check complete. Downloads use only the files this app needs.")
                download_button.configure(state="normal" if any(
                    s.needs_update for s in available) else "disabled")
                check_button.configure(state="normal")
            elif event == "downloaded":
                show("Updated: " + (", ".join(result) if result else "nothing needed"))
                status_text.set("Download complete. Restart the assistant and llama-server to use new files.")
                check_button.configure(state="normal")
            elif event == "error":
                status_text.set("Operation failed: " + result)
                check_button.configure(state="normal")
                mp3_button.configure(state="normal")
        root.after(100, poll)

    def close() -> None:
        stop_assistant()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", close)
    root.after(100, poll)
    root.mainloop()
