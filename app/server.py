import hmac
import os
from dotenv import load_dotenv
from flask import Flask, jsonify, request, send_from_directory, Response
from app.admin import (
    delete_law_pdf,
    get_rebuild_status,
    list_laws,
    save_law_pdf,
    start_rebuild,
)
from app.ask import answer, get_chunk_count, reload_collection, remove_uploaded_pdf, save_uploaded_pdf
from app.db import clear_entries, delete_entry, init_db, list_entries, save_entry

load_dotenv(".env")
ADMIN_KEY = os.getenv("ADMIN_KEY", "").strip()

app = Flask(__name__, static_folder="static")
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024  # 50 MB max PDF upload
init_db()


def _check_admin():
    if not ADMIN_KEY:
        return False
    return hmac.compare_digest(request.headers.get("X-Admin-Key", ""), ADMIN_KEY)


@app.get("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.get("/admin")
def admin_page():
    return send_from_directory(app.static_folder, "admin.html")


@app.get("/health")
def health():
    return jsonify({"status": "ok"})


@app.post("/api/upload-pdf")
def upload_session_pdf():
    file = request.files.get("file")
    if not file or not file.filename:
        return jsonify({"error": "Please select a PDF file."}), 400
    if not file.filename.lower().endswith(".pdf"):
        return jsonify({"error": "Only .pdf files are allowed."}), 400
    raw = file.read(10 * 1024 * 1024 + 1)
    if len(raw) > 10 * 1024 * 1024:
        return jsonify({"error": "PDF must be 10 MB or smaller."}), 400
    try:
        info = save_uploaded_pdf(raw, file.filename)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except Exception:
        return jsonify({"error": "Could not read this PDF file. Please try another PDF."}), 400
    return jsonify(info)


@app.delete("/api/upload-pdf/<doc_id>")
def delete_session_pdf(doc_id):
    remove_uploaded_pdf(doc_id)
    return jsonify({"removed": True})


@app.post("/ask")
def ask():
    data = request.get_json(silent=True) or {}
    question = (data.get("question") or "").strip()
    if not question:
        return jsonify({"error": "Please provide a non-empty 'question'."}), 400

    mode = (data.get("mode") or "simple").strip()
    language = (data.get("language") or "en").strip()
    scope = (data.get("scope") or "all").strip()
    pdf_id = (data.get("pdfId") or "").strip()
    pdf_action = (data.get("pdfAction") or "qa").strip()

    text, sources, _ = answer(
        question, mode=mode, language=language, scope=scope, pdf_id=pdf_id, pdf_action=pdf_action
    )
    formatted_sources = [
        {
            "index": i,
            "doc": m.get("doc", ""),
            "isPdf": bool(m.get("isPdf")),
            "title": m["title"],
            "version": m.get("version", ""),
            "page": m["page_start"],
        }
        for i, m, _ in sources
    ]
    entry_id = save_entry(question, text, formatted_sources)
    return jsonify({"id": entry_id, "answer": text, "sources": formatted_sources, "language": language})


@app.get("/history")
def history():
    return jsonify({"items": list_entries()})


@app.delete("/history/<int:entry_id>")
def remove_history_item(entry_id):
    if not delete_entry(entry_id):
        return jsonify({"error": "History entry not found."}), 404
    return jsonify({"deleted": entry_id})


@app.delete("/history")
def clear_history():
    clear_entries()
    return jsonify({"cleared": True})


@app.get("/api/admin/laws")
def admin_list_laws():
    if not _check_admin():
        return jsonify({"error": "Invalid admin key."}), 401
    return jsonify({
        "laws": list_laws(),
        "chunks": get_chunk_count(),
        "rebuild": get_rebuild_status(),
    })


@app.post("/api/admin/upload")
def admin_upload():
    if not _check_admin():
        return jsonify({"error": "Invalid admin key."}), 401
    file = request.files.get("file")
    if not file or not file.filename:
        return jsonify({"error": "Please choose a PDF file to upload."}), 400
    title = request.form.get("title", "")
    version = request.form.get("version", "")
    try:
        doc = save_law_pdf(file, title=title, version=version)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    return jsonify({"uploaded": doc, "laws": list_laws()})


@app.delete("/api/admin/laws/<doc>")
def admin_delete_law(doc):
    if not _check_admin():
        return jsonify({"error": "Invalid admin key."}), 401
    try:
        removed = delete_law_pdf(doc)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    if not removed:
        return jsonify({"error": "Law PDF not found."}), 404
    return jsonify({"deleted": doc, "laws": list_laws()})


@app.post("/api/admin/rebuild")
def admin_rebuild():
    if not _check_admin():
        return jsonify({"error": "Invalid admin key."}), 401
    started = start_rebuild(on_complete=reload_collection)
    if not started:
        return jsonify({"error": "A rebuild is already running.", "rebuild": get_rebuild_status()}), 409
    return jsonify({"started": True, "rebuild": get_rebuild_status()})


@app.get("/api/admin/rebuild/status")
def admin_rebuild_status():
    if not _check_admin():
        return jsonify({"error": "Invalid admin key."}), 401
    # Enforce mining-law relevance on uploaded PDFs
    _tq_m = _tq_ask_mod()
    _tq_doc_id = locals().get('info', {}).get('docId') if 'info' in locals() else None
    if _tq_doc_id and hasattr(_tq_m, '_UPLOADED_PDFS') and _tq_doc_id in _tq_m._UPLOADED_PDFS:
        _tq_pdf = _tq_m._UPLOADED_PDFS[_tq_doc_id]
        if not _tq_m.is_mining_pdf_relevant(_tq_pdf.get('filename',''), _tq_pdf.get('pages',[])):
            _tq_m.remove_uploaded_pdf(_tq_doc_id)
            return jsonify({'error': "This PDF doesn't appear to be related to mining laws, mine safety, or worker regulations. Please upload a relevant mining circular, notice, Act, Rule, or Regulation."}), 400
    return jsonify({
        "chunks": get_chunk_count(),
        "rebuild": get_rebuild_status(),
    })


# === Torque v2 Routes: Laws Library, Search, Natural Gemini TTS ===
def _tq_ask_mod():
    try:
        from app import ask as _m
        return _m
    except ImportError:
        import ask as _m
        return _m


@app.route("/api/laws")
def api_list_laws():
    return jsonify(_tq_ask_mod().list_laws())


@app.route("/api/search")
def api_search_laws():
    q = (request.args.get("q") or "").strip()
    doc = (request.args.get("doc") or "").strip()
    if not q:
        return jsonify({"results": []})
    return jsonify({"results": _tq_ask_mod().search_chunks(q, doc_filter=doc, limit=15)})


@app.route("/api/tts", methods=["POST"])
def api_tts():
    data = request.get_json(silent=True) or {}
    text = str(data.get("text") or "").strip()
    language = str(data.get("language") or "en").strip().lower()
    if not text:
        return jsonify({"error": "No text provided for speech synthesis."}), 400
    try:
        res = _tq_ask_mod().synthesize_speech(text, language=language)
        audio_bytes, mime = res if isinstance(res, tuple) else (res, "audio/wav")
        return Response(audio_bytes, mimetype=mime, headers={"Cache-Control": "no-store"})
    except RuntimeError as e:
        msg = str(e)
        code = 503 if "GEMINI_API_KEY" in msg else 502
        return jsonify({"error": msg}), code
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        return jsonify({"error": f"Could not generate natural audio: {e}"}), 502



@app.route("/api/chunk")
def api_get_chunk():
    doc = request.args.get("doc", "")
    page = request.args.get("page", "1")
    import sqlite3
    conn = sqlite3.connect("data/torque_fts.db")
    conn.row_factory = sqlite3.Row
    row = conn.execute(
        "SELECT title, page_start, text FROM mining_laws WHERE doc = ? AND page_start = ?",
        (doc, page)
    ).fetchone()
    if not row:
        row = conn.execute(
            "SELECT title, page_start, text FROM mining_laws WHERE doc = ?",
            (doc,)
        ).fetchone()
    conn.close()
    if not row:
        return jsonify({"error": "Chunk not found"}), 404
    return jsonify({
        "title": row["title"],
        "page": row["page_start"],
        "text": row["text"]
    })


@app.after_request
def _tq_attach_followups(response):
    try:
        if request.path == "/ask" and request.method == "POST" and response.status_code == 200:
            data = response.get_json(silent=True)
            if isinstance(data, dict) and "followups" not in data and data.get("answer") and data.get("sources"):
                req_body = request.get_json(silent=True) or {}
                q = str(req_body.get("question") or "").strip()
                lang = str(data.get("language") or req_body.get("language") or "en")
                if q:
                    import json as _tq_json
                    fups = _tq_ask_mod().generate_followups(q, data["answer"], lang)
                    data["followups"] = fups
                    response.set_data(_tq_json.dumps(data))
                    response.headers["Content-Length"] = str(len(response.get_data()))
    except Exception:
        pass
    return response


@app.route("/api/scenario", methods=["POST"])
def api_scenario():
    data = request.get_json(silent=True) or {}
    scenario = str(data.get("question") or "").strip()
    mode = str(data.get("mode") or "simple").strip()
    language = str(data.get("language") or "en").strip()
    scope = str(data.get("scope") or "all").strip()
    if not scenario:
        return jsonify({"error": "Please describe a mining scenario."}), 400
    try:
        text, sources, followups = _tq_ask_mod().answer_scenario(scenario, mode=mode, language=language, scope=scope)
        return jsonify({"answer": text, "sources": sources, "followups": followups, "language": language, "isScenario": True})
    except Exception as e:
        return jsonify({"error": str(e)}), 502


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
