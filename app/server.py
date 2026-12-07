from flask import Flask, jsonify, request, send_from_directory
from app.ask import answer
from app.db import clear_entries, delete_entry, init_db, list_entries, save_entry

app = Flask(__name__, static_folder="static")
init_db()


@app.get("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.get("/health")
def health():
    return jsonify({"status": "ok"})


@app.post("/ask")
def ask():
    data = request.get_json(silent=True) or {}
    question = (data.get("question") or "").strip()
    if not question:
        return jsonify({"error": "Please provide a non-empty 'question'."}), 400

    text, sources, _ = answer(question)
    formatted_sources = [
        {
            "index": i,
            "title": m["title"],
            "version": m.get("version", ""),
            "page": m["page_start"],
        }
        for i, m, _ in sources
    ]
    entry_id = save_entry(question, text, formatted_sources)
    return jsonify({"id": entry_id, "answer": text, "sources": formatted_sources})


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


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
