"""Conversation, document, and speech orchestration for the CLI."""

import json
import os
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from attachments import read_attachment
from document_chat import describe_pdf_page, discuss_pdf, requested_figure_page
from voice.speech_text import complete_sentences, prepare_for_speech


def stream_reply(messages, model_name, chat, speak):
    """Print incoming tokens and speak sentences as they complete."""
    full_text = ""
    pending = ""
    with ThreadPoolExecutor(max_workers=1) as player:
        queued = deque()

        def enqueue(text):
            spoken = prepare_for_speech(text)
            if spoken:
                queued.append(player.submit(speak, spoken))
                if len(queued) >= 3:
                    queued.popleft().result()

        request_messages = messages
        if messages and messages[-1].get("role") == "user":
            now = datetime.now(ZoneInfo("Europe/Amsterdam"))
            current = messages[-1].copy()
            current["content"] = (f"[App clock: {now.isoformat(timespec='seconds')}; "
                                  "timezone Europe/Amsterdam.]\n\n" + current["content"])
            request_messages = [*messages[:-1], current]
        for chunk in chat(model=model_name, messages=request_messages, stream=True):
            token = chunk["message"]["content"]
            if not token:
                continue
            print(token, end="", flush=True)
            full_text += token
            pending += token
            sentences, pending = complete_sentences(pending)
            for sentence in sentences:
                enqueue(sentence)
        enqueue(pending)
        for job in queued:
            job.result()
    print()
    return full_text


def browser_reply(command, speak):
    """Use the local Stagehand agent for an explicit /browse request."""
    from browser_agent.bridge import browse

    parts = command.split(maxsplit=2)
    if len(parts) < 3:
        raise ValueError("Use /browse URL question, for example /browse https://example.com What is on this page?")
    print("Opening the page with Stagehand...", flush=True)
    result = browse(parts[1], parts[2])
    answer = result["answer"]
    print(answer, flush=True)
    spoken = prepare_for_speech(answer)
    if spoken:
        speak(spoken)
    return answer


def run(no_listen, wake_word, model_name, persona_prompt, stream_reply, browser_reply, speak, cleanup):
    """Run the typed or spoken CLI conversation until exit."""
    if not no_listen:
        from voice.listener import listen_for_speech
        from voice.wake_word import command_in_window

    print(f"\n--- AI Assistant Active (Model: {model_name}) ---")
    print("Text mode: microphone disabled. Type 'exit' to stop." if no_listen
          else "Say 'Hey Gemma' before a request. (Ctrl+C to stop)" if wake_word
          else "Speak to me! I'm listening. (Say 'exit' to stop)")
    print("-----------------------------------------------------------")

    messages = [{"role": "system", "content": persona_prompt}]
    active_until = 0.0
    try:
        while True:
            try:
                user_input = input("You: ").strip() if no_listen else listen_for_speech(wake=wake_word)
            except EOFError:
                break

            if wake_word and not no_listen and user_input:
                command = command_in_window(user_input, time.monotonic(), active_until)
                if command is None:
                    continue
                active_until = time.monotonic() + 120
                if not command:
                    print("[Activated: speak your request]")
                    continue
                user_input = command

            if user_input:
                if user_input.lower() in ["exit", "quit", "stop"]:
                    break

                try:
                    if no_listen and user_input.startswith("@attachment:"):
                        request = json.loads(user_input[len("@attachment:"):])
                        if Path(request["path"]).suffix.lower() == ".pdf":
                            question = request.get("question") or "Summarise this PDF chapter by chapter."
                            figure_page = requested_figure_page(question)
                            if figure_page:
                                ai_text = describe_pdf_page(request["path"], figure_page, model_name)
                                print(ai_text, flush=True)
                                spoken = prepare_for_speech(ai_text)
                                if spoken:
                                    speak(spoken)
                            else:
                                ai_text = discuss_pdf(request["path"], question, model_name, stream_reply)
                            messages.extend((
                                {"role": "user", "content": f"{question} [PDF: {Path(request['path']).name}]"},
                                {"role": "assistant", "content": ai_text},
                            ))
                            if os.getenv("ASSISTANT_GUI") == "1":
                                print("@reply_complete:" + json.dumps(ai_text), flush=True)
                            print("\n-------------------------------------------")
                            continue
                        content = read_attachment(request["path"])
                        question = request.get("question") or "Summarise this file."
                        user_input = f"{question}\n\nFile: {request['path']}\n\n{content}"
                    messages.append({"role": "user", "content": user_input})
                    print("\n[Assistant]: ", end="", flush=True)
                    ai_text = (browser_reply(user_input) if user_input.startswith("/browse ")
                               else stream_reply(messages))
                    messages.append({"role": "assistant", "content": ai_text})
                    if os.getenv("ASSISTANT_GUI") == "1":
                        print("@reply_complete:" + json.dumps(ai_text), flush=True)
                    if wake_word and not no_listen:
                        active_until = time.monotonic() + 120
                    print("\n-------------------------------------------")
                except Exception as exc:
                    print(f"\nError: {exc}")
                    if messages[-1]["role"] == "user":
                        messages.pop()

            time.sleep(0.1)

    except KeyboardInterrupt:
        print("\n\n[Manual Interrupt]")
    finally:
        cleanup()
