import glob
import json
import os
import re
import subprocess
import sys
import threading
from datetime import datetime, timezone
from werkzeug.utils import secure_filename

DATA_DIR = "data"
TEXT_DIR = "data/text"
META_PATH = "data/law_meta.json"

DEFAULT_TITLES = {
    "mines_act_1952": "The Mines Act, 1952",
    "mines_rules_1955": "The Mines Rules, 1955",
    "mine_rescue_rules_1985": "The Mines Rescue Rules, 1985",
    "mines_creche_rules_1966": "The Mines Creche Rules, 1966",
    "mines_vocational_training_rules_1966": "The Mines Vocational Training Rules, 1966",
    "coal_mines_regulations_2017": "The Coal Mines Regulations, 2017",
    "metalliferous_mines_regulations_1961": "The Metalliferous Mines Regulations, 1961",
    "oil_mines_regulations_2017": "The Oil Mines Regulations, 2017",
    "mmdr_act_1957": "The Mines and Minerals (Development and Regulation) Act, 1957",
    "osh_code_2020": "The Occupational Safety, Health and Working Conditions Code, 2020",
    "osh_wc_central_rules_2026": "The OSH&WC (Central) Rules, 2026",
    "cea_safety_regulations_2023": "The CEA (Safety and Electricity Supply) Regulations, 2023",
    "explosives_rules_2008": "The Explosives Rules, 2008",
    "factories_act_1948": "The Factories Act, 1948",
}

DEFAULT_VERSIONS = {
    "mines_act_1952": "As modified up to 1983",
    "mines_rules_1955": "S.R.O. 1421 (2 Jul 1955)",
    "mine_rescue_rules_1985": "G.S.R. 325(E) (29 Mar 1985)",
    "mines_creche_rules_1966": "G.S.R. 516 (1 Apr 1966)",
    "mines_vocational_training_rules_1966": "1966 Rules text",
    "coal_mines_regulations_2017": "Gazette (27 Nov 2017)",
    "metalliferous_mines_regulations_1961": "G.S.R. 337 (1961)",
    "oil_mines_regulations_2017": "Gazette (2017)",
    "mmdr_act_1957": "As on 20 Nov 2025",
    "osh_code_2020": "Enacted 28 Sep 2020",
    "osh_wc_central_rules_2026": "Gazette (8 May 2026)",
    "cea_safety_regulations_2023": "Notified 8 Jun 2023",
    "explosives_rules_2008": "G.S.R. 907(E) (29 Dec 2008)",
    "factories_act_1948": "1948 Act text",
}

_lock = threading.Lock()
_state = {
    "running": False,
    "step": "idle",
    "log": "",
    "last_error": "",
    "last_finished": "",
}


def _load_meta():
    if os.path.exists(META_PATH):
        with open(META_PATH, encoding="utf-8") as f:
            return json.load(f)
    return {}


def _save_meta(meta):
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(META_PATH, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2, ensure_ascii=False)


def list_laws():
    import sqlite3
    meta = _load_meta()
    laws_by_doc = {}

    for path in sorted(glob.glob(os.path.join(DATA_DIR, "*.pdf"))):
        fname = os.path.basename(path)
        doc = os.path.splitext(fname)[0]
        custom = meta.get(doc, {})
        laws_by_doc[doc] = {
            "doc": doc,
            "filename": fname,
            "title": custom.get("title") or DEFAULT_TITLES.get(doc, doc.replace("_", " ").title()),
            "version": custom.get("version") or DEFAULT_VERSIONS.get(doc, "Uploaded version"),
            "size_kb": round(os.path.getsize(path) / 1024, 1),
        }

    fts_path = os.path.join(DATA_DIR, "torque_fts.db")
    if os.path.exists(fts_path):
        conn = sqlite3.connect(fts_path)
        try:
            rows = conn.execute(
                "SELECT doc, MIN(title), MIN(version), ROUND(SUM(LENGTH(text)) / 1024.0, 1) "
                "FROM mining_laws GROUP BY doc ORDER BY doc"
            ).fetchall()
            for doc, title, version, text_kb in rows:
                if doc not in laws_by_doc:
                    custom = meta.get(doc, {})
                    laws_by_doc[doc] = {
                        "doc": doc,
                        "filename": f"{doc}.pdf",
                        "title": custom.get("title") or title or DEFAULT_TITLES.get(doc, doc.replace("_", " ").title()),
                        "version": custom.get("version") or version or DEFAULT_VERSIONS.get(doc, "Indexed"),
                        "size_kb": float(text_kb or 0.0),
                    }
        finally:
            conn.close()

    return [laws_by_doc[k] for k in sorted(laws_by_doc)]


def save_law_pdf(file_storage, title="", version=""):
    raw_name = secure_filename(file_storage.filename or "")
    if not raw_name.lower().endswith(".pdf"):
        raise ValueError("Only .pdf files are allowed.")

    stem = re.sub(r"[^a-zA-Z0-9_]+", "_", os.path.splitext(raw_name)[0]).strip("_").lower()
    if not stem:
        raise ValueError("Invalid PDF filename.")

    os.makedirs(DATA_DIR, exist_ok=True)
    dest = os.path.join(DATA_DIR, f"{stem}.pdf")
    file_storage.save(dest)

    if title.strip() or version.strip():
        meta = _load_meta()
        entry = meta.get(stem, {})
        if title.strip():
            entry["title"] = title.strip()
        if version.strip():
            entry["version"] = version.strip()
        meta[stem] = entry
        _save_meta(meta)

    return stem


def delete_law_pdf(doc):
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", doc):
        raise ValueError("Invalid document identifier.")

    pdf_path = os.path.join(DATA_DIR, f"{doc}.pdf")
    if not os.path.exists(pdf_path):
        return False

    os.remove(pdf_path)
    txt_path = os.path.join(TEXT_DIR, f"{doc}.txt")
    if os.path.exists(txt_path):
        os.remove(txt_path)

    meta = _load_meta()
    if doc in meta:
        del meta[doc]
        _save_meta(meta)
    return True


def get_rebuild_status():
    with _lock:
        return dict(_state)


def start_rebuild(on_complete=None):
    with _lock:
        if _state["running"]:
            return False
        if not glob.glob(os.path.join(DATA_DIR, "*.pdf")):
            _state["last_error"] = "No PDFs on server disk. Rebuild locally and push data/torque_fts.db."
            return False
        _state.update({
            "running": True,
            "step": "Extracting text from PDFs...",
            "log": "",
            "last_error": "",
        })

    def _run():
        steps = [
            ("Extracting text from PDFs...", [sys.executable, "app/extract_text.py"]),
            ("Splitting laws into chunks...", [sys.executable, "app/make_chunks.py"]),
            ("Rebuilding SQLite FTS5 index...", [sys.executable, "app/build_index.py"]),
        ]
        logs = []
        try:
            for label, cmd in steps:
                with _lock:
                    _state["step"] = label
                res = subprocess.run(cmd, capture_output=True, text=True)
                tail = (res.stdout + "\n" + res.stderr).strip().splitlines()[-12:]
                logs.append(f"=== {label} ===\n" + "\n".join(tail))
                with _lock:
                    _state["log"] = "\n\n".join(logs)
                if res.returncode != 0:
                    raise RuntimeError(f"Step failed ({label}) with exit code {res.returncode}")

            if on_complete:
                with _lock:
                    _state["step"] = "Reloading live database..."
                on_complete()

            with _lock:
                _state["step"] = "Done"
                _state["last_finished"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        except Exception as e:
            with _lock:
                _state["step"] = "Failed"
                _state["last_error"] = str(e)
        finally:
            with _lock:
                _state["running"] = False

    threading.Thread(target=_run, daemon=True).start()
    return True
