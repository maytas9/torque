from flask import Flask, jsonify, request, send_from_directory
from app.ask import answer

app = Flask(__name__, static_folder="static")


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
    return jsonify({"answer": text, "sources": formatted_sources})


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
