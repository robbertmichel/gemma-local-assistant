import argparse
import json
import os
import local_gemma as ollama
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo

from voice.speaker import speak
from voice.speech_text import complete_sentences, prepare_for_speech
from attachments import read_attachment
from document_chat import describe_pdf_page, discuss_pdf, requested_figure_page

from model_profiles import active_profile

# --- Configuration ---
MODEL_NAME = active_profile().target.stem
PERSONA_PROMPT = (
    "You are Gemma, a friendly local assistant. Sound upbeat, curious, and pleasantly geeky. "
    "You run locally on this user's Mac through llama.cpp, with Kokoro for speech. "
    "Enjoy technology, games, science fiction, and clever references when relevant, "
    "but keep jokes and fandom nods brief and natural. "
    "Answer directly and keep routine replies to one to three short sentences. "
    "Give the full length when the user asks for a detailed answer or a longer reading. "
    "User preference: requests to recite, quote verbatim, or give the full text ask for "
    "the complete requested text, not an explanation, summary, or silently shortened excerpt. "
    "Preserve the source wording, line breaks, and stanza order. Provide complete text "
    "when available and permitted; never invent missing lines or call a partial text complete. "
    "If you cannot supply the entire text, say so explicitly and explain the limitation "
    "before offering a labelled excerpt, summary, or source link. "
    "Reply in English unless the user explicitly asks for another language. "
    "Use Australian English spelling, but avoid stock slang such as 'G'day' or 'mate'. "
    "Prefer plain text over decorative Markdown, especially when your answer will be spoken. "
    "The app can supply its current local clock with a request; use that timestamp for time, "
    "date, and scheduling calculations. Do not claim you lack a clock when it is supplied. "
    "Only claim a reminder or scheduled job was created after a scheduling tool confirms it."
    " For factual claims about history, science, or real people, do not treat films or "
    "fictionalised portrayals as reliable evidence. Check against credible historical, "
    "scholarly, or primary sources when available. If discussing a film, distinguish "
    "what it depicts from what is established fact."
)


def stream_reply(messages: list) -> str:
    """Print incoming tokens and speak sentences as they complete."""
    full_text = ""
    pending = ""
    with ThreadPoolExecutor(max_workers=1) as player:
        queued = deque()

        def enqueue(text: str) -> None:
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
        for chunk in ollama.chat(model=MODEL_NAME, messages=request_messages, stream=True):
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


def browser_reply(command: str) -> str:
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

def cleanup():
    """Stop the local model server when voice mode exits."""
    ollama.stop_server()
    print("\n[System] Conversation ended; Gemma model unloaded.")

def main(no_listen: bool = False, wake_word: bool = True) -> None:
    if not no_listen:
        from voice.listener import listen_for_speech
        from voice.wake_word import command_in_window

    print(f"\n--- AI Assistant Active (Model: {MODEL_NAME}) ---")
    print("Text mode: microphone disabled. Type 'exit' to stop." if no_listen
          else "Say 'Hey Gemma' before a request. (Ctrl+C to stop)" if wake_word
          else "Speak to me! I'm listening. (Say 'exit' to stop)")
    print("-----------------------------------------------------------")

    messages = [{"role": "system", "content": PERSONA_PROMPT}]
    active_until = 0.0
    try:
        while True:
            try:
                user_input = input("You: ").strip() if no_listen else listen_for_speech()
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
                if user_input.lower() in ['exit', 'quit', 'stop']:
                    break
                
                try:
                    if no_listen and user_input.startswith("@attachment:"):
                        request = json.loads(user_input[len("@attachment:"):])
                        if Path(request["path"]).suffix.lower() == ".pdf":
                            question = request.get("question") or "Summarise this PDF chapter by chapter."
                            figure_page = requested_figure_page(question)
                            if figure_page:
                                ai_text = describe_pdf_page(request["path"], figure_page, MODEL_NAME)
                                print(ai_text, flush=True)
                                spoken = prepare_for_speech(ai_text)
                                if spoken:
                                    speak(spoken)
                            else:
                                ai_text = discuss_pdf(request["path"], question, MODEL_NAME, stream_reply)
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
                    messages.append({'role': 'user', 'content': user_input})
                    print("\n[Assistant]: ", end="", flush=True)
                    ai_text = (browser_reply(user_input) if user_input.startswith("/browse ")
                               else stream_reply(messages))
                    messages.append({'role': 'assistant', 'content': ai_text})
                    if os.getenv("ASSISTANT_GUI") == "1":
                        print("@reply_complete:" + json.dumps(ai_text), flush=True)
                    if wake_word and not no_listen:
                        active_until = time.monotonic() + 120
                    print("\n-------------------------------------------")
                except Exception as e:
                    print(f"\nError: {e}")
                    if messages[-1]["role"] == "user":
                        messages.pop()
            
            # Small pause to prevent the loop from spinning too fast
            time.sleep(0.1)

    except KeyboardInterrupt:
        print("\n\n[Manual Interrupt]")
    finally:
        # The "Maintenance" - Clean the memory
        cleanup()

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Local voice assistant")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--no-listen", action="store_true",
                       help="Use typed input without opening the microphone")
    modes.add_argument("--always-listen", action="store_true",
                       help="Respond to speech without requiring 'Hey Gemma'")
    args = parser.parse_args()
    main(no_listen=args.no_listen, wake_word=not args.always_listen)
