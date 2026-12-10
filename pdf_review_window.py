"""Visual review of uncertain PDF table reading order."""

import base64
import tkinter as tk
from tkinter import ttk
from typing import Callable

from pdf_table_review import page_variants, save_choice, scan_pdf


def open_review_window(root: tk.Tk, pdf: str,
                       on_complete: Callable[[], None] | None = None) -> None:
    _, review = scan_pdf(pdf)
    issues = review["issues"]
    if not issues:
        return
    window = tk.Toplevel(root)
    window.title("Review PDF tables")
    window.geometry("1330x850")
    position = 0
    info = tk.StringVar()
    ttk.Label(window, textvariable=info, wraplength=1250).pack(fill="x", padx=10, pady=8)
    body = ttk.PanedWindow(window, orient="horizontal")
    body.pack(fill="both", expand=True, padx=10)
    image_frame = ttk.Frame(body)
    body.add(image_frame, weight=1)
    canvas = tk.Canvas(image_frame, background="white", width=660)
    vertical = ttk.Scrollbar(image_frame, orient="vertical", command=canvas.yview)
    horizontal = ttk.Scrollbar(image_frame, orient="horizontal", command=canvas.xview)
    canvas.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
    vertical.pack(side="right", fill="y")
    horizontal.pack(side="bottom", fill="x")
    canvas.pack(side="left", fill="both", expand=True)
    notebook = ttk.Notebook(body)
    body.add(notebook, weight=1)
    original = tk.Text(notebook, wrap="word")
    proposed = tk.Text(notebook, wrap="word")
    notebook.add(original, text="Current reading order")
    notebook.add(proposed, text="Proposed row order (editable)")
    controls = ttk.Frame(window, padding=10)
    controls.pack(fill="x")

    def show() -> None:
        issue = issues[position]
        page = issue["page"]
        raw, rows, png, boxes = page_variants(pdf, page)
        original.configure(state="normal")
        original.delete("1.0", "end")
        original.insert("1.0", raw)
        original.configure(state="disabled")
        proposed.delete("1.0", "end")
        proposed.insert("1.0", review["choices"].get(str(page), {}).get("text") or rows)
        canvas.delete("all")
        window.page_image = tk.PhotoImage(data=base64.b64encode(png).decode("ascii"))
        canvas.create_image(0, 0, image=window.page_image, anchor="nw")
        for x0, y0, x1, y1 in boxes:
            canvas.create_rectangle(x0 * 1.2, y0 * 1.2, x1 * 1.2, y1 * 1.2,
                                    outline="red", width=3)
        canvas.configure(scrollregion=(0, 0, window.page_image.width(),
                                        window.page_image.height()))
        reviewed = len(review["choices"])
        choice = review["choices"].get(str(page), {}).get("mode", "unreviewed")
        info.set(f"Page {page} · {position + 1}/{len(issues)} flagged · {reviewed} reviewed. "
                 f"Reason: {issue['reason']}. Choice: {choice}. Red boxes show detected tables.")

    def move(step: int) -> None:
        nonlocal position
        position = (position + step) % len(issues)
        show()

    def choose(mode: str) -> None:
        page = issues[position]["page"]
        text = proposed.get("1.0", "end-1c").strip() if mode == "custom" else ""
        if mode == "custom" and not text:
            info.set("Edited narration is empty. Choose Skip page to omit it.")
            return
        save_choice(pdf, page, mode, text)
        review["choices"][str(page)] = {"mode": mode, "text": text}
        if len(review["choices"]) < len(issues):
            for offset in range(1, len(issues) + 1):
                candidate = (position + offset) % len(issues)
                if str(issues[candidate]["page"]) not in review["choices"]:
                    nonlocal_position(candidate)
                    return
        if on_complete:
            on_complete()
        show()

    def nonlocal_position(value: int) -> None:
        nonlocal position
        position = value
        show()

    ttk.Button(controls, text="Previous", command=lambda: move(-1)).pack(side="left", padx=4)
    ttk.Button(controls, text="Next", command=lambda: move(1)).pack(side="left", padx=4)
    ttk.Button(controls, text="Use row order", command=lambda: choose("rows")).pack(side="left", padx=12)
    ttk.Button(controls, text="Use edited text", command=lambda: choose("custom")).pack(side="left", padx=4)
    ttk.Button(controls, text="Keep current order", command=lambda: choose("original")).pack(side="left", padx=4)
    ttk.Button(controls, text="Skip page", command=lambda: choose("skip")).pack(side="left", padx=4)
    show()
