"""Upload documents and review uncertain PDF tables in the browser."""

import base64
from pathlib import Path
import subprocess

from flask import Blueprint, abort, request, send_file

from pdf_table_review import page_variants, save_choice, scan_pdf
from web.storage import save_upload, uploaded_path
from web.library import FOLDER, attach_file, list_files
from web.image_generation import ROOT as FLUX_FOLDER


file_api = Blueprint("file_api", __name__)


@file_api.get("/api/document-source/<path:name>")
def document_source(name: str):
    if not name or Path(name).is_absolute() or ".." in Path(name).parts:
        abort(404)
    path = FOLDER / name
    if (path.is_symlink() or not path.is_file() or path.suffix.lower() not in {".pdf", ".md", ".txt", ".csv", ".json", ".html", ".htm", ".xml", ".docx"}
            or not path.resolve().is_relative_to(FOLDER.resolve())):
        abort(404)
    expected = request.args.get('sha256')
    mimetype = 'application/pdf' if path.suffix.lower() == '.pdf' else 'text/plain'
    if expected is not None:
        import re
        from web.document_evidence import snapshot_stream

        if len(request.args.getlist('sha256')) != 1 or not re.fullmatch('[0-9a-f]{64}', expected):
            return {'error': 'Invalid source version'}, 400
        try:
            stream, digest, size = snapshot_stream(path)
        except (OSError, ValueError):
            return {'error': 'Source unavailable; search again'}, 409
        if digest != expected:
            stream.close()
            return {'error': 'Source changed since this citation; search again'}, 409
        try:
            response = send_file(stream, mimetype=mimetype, download_name=path.name,
                                 etag=digest, conditional=False)
            response.content_length = size
            response.make_conditional(request, accept_ranges=True, complete_length=size)
            response.call_on_close(stream.close)
        except BaseException:
            stream.close()
            raise
    else:
        response = send_file(path, mimetype=mimetype, conditional=True)
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@file_api.get("/api/library")
def library_files():
    return {"files": list_files()}


@file_api.post("/api/library/open")
def open_library():
    FOLDER.mkdir(exist_ok=True)
    result = subprocess.run(["open", str(FOLDER)], capture_output=True, text=True)
    if result.returncode:
        return {"error": "Could not open Gemma Files in Finder"}, 503
    return {"path": str(FOLDER)}


@file_api.post("/api/flux/open")
def open_flux_files():
    FLUX_FOLDER.mkdir(exist_ok=True)
    result = subprocess.run(["open", str(FLUX_FOLDER)], capture_output=True, text=True)
    if result.returncode:
        return {"error": "Could not open flux files in Finder"}, 503
    return {"path": str(FLUX_FOLDER)}


@file_api.post("/api/library/attach")
def attach_library_file():
    try:
        return attach_file((request.get_json(silent=True) or {}).get("name"))
    except ValueError as exc:
        return {"error": str(exc)}, 400


@file_api.post("/api/upload")
def upload():
    file = request.files.get("file")
    if file is None:
        return {"error": "Choose a file"}, 400
    try:
        identifier, name = save_upload(file)
    except ValueError as exc:
        return {"error": str(exc)}, 400
    return {"id": identifier, "name": name, "pdf": name.lower().endswith(".pdf")}


@file_api.get("/api/upload/<identifier>")
def saved_upload(identifier: str):
    try:
        path = uploaded_path(identifier)
    except ValueError as exc:
        return {"error": str(exc)}, 404
    return {"id": identifier, "name": path.name, "pdf": path.suffix.lower() == ".pdf"}


@file_api.post("/api/pdf/scan")
def scan():
    try:
        path = uploaded_path((request.get_json(silent=True) or {}).get("upload_id", ""))
        if path.suffix.lower() != ".pdf":
            raise ValueError("Attach a PDF first")
        _, review = scan_pdf(str(path))
    except ValueError as exc:
        return {"error": str(exc)}, 400
    choices = review["choices"]
    return {"issues": review["issues"], "choices": choices,
            "remaining": sum(str(issue["page"]) not in choices for issue in review["issues"])}


@file_api.get("/api/pdf/review/<identifier>/<int:page>")
def review_page(identifier: str, page: int):
    try:
        path = uploaded_path(identifier)
        _, review = scan_pdf(str(path))
        issue = next((item for item in review["issues"] if item["page"] == page), None)
        if issue is None:
            raise ValueError("This page has no flagged table")
        raw, proposed, image, boxes = page_variants(str(path), page)
    except ValueError as exc:
        return {"error": str(exc)}, 400
    return {"page": page, "reason": issue["reason"], "raw": raw,
            "proposed": proposed, "image": base64.b64encode(image).decode("ascii"),
            "boxes": boxes, "choice": review["choices"].get(str(page))}


@file_api.post("/api/pdf/review/<identifier>/<int:page>")
def choose_page(identifier: str, page: int):
    data = request.get_json(silent=True) or {}
    text = data.get("text", "")
    if not isinstance(text, str) or len(text) > 100_000:
        return {"error": "Edited narration is too long"}, 400
    try:
        path = uploaded_path(identifier)
        save_choice(str(path), page, data.get("mode", ""), text)
        _, review = scan_pdf(str(path))
    except ValueError as exc:
        return {"error": str(exc)}, 400
    choices = review["choices"]
    return {"remaining": sum(str(issue["page"]) not in choices for issue in review["issues"])}
