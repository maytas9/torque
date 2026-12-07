import glob, os, re, collections, unicodedata
import wordninja
from pypdf import PdfReader

DEVA = re.compile(r"[\u0900-\u097F]+")
GAZ = re.compile(r"^\s*\d*\s*THE GAZETTE OF INDIA\s*:\s*EXTRAORDINARY\s*\[PART\s*II\s*[—–-]\s*SEC\.?\s*3\s*\(i+\)\]\s*", re.I)
ROMAN = re.compile(r"^[ivxlcdm]+$", re.I)

CLEAN = ["mines_act_1952", "mines_rules_1955", "mine_rescue_rules_1985",
         "mines_creche_rules_1966", "mines_vocational_training_rules_1966",
         "factories_act_1948", "mmdr_act_1957",
         "metalliferous_mines_regulations_1961", "osh_code_2020",
         "cea_safety_regulations_2023", "explosives_rules_2008"]

docs = {}
for path in sorted(glob.glob("data/*.pdf")):
    name = os.path.splitext(os.path.basename(path))[0]
    reader = PdfReader(path)
    pages = []
    for page in reader.pages:
        lines = []
        for raw in (page.extract_text() or "").split("\n"):
            strict = bool(DEVA.search(raw)) or "\ufffd" in raw
            line = DEVA.sub(" ", raw)
            line = "".join(c for c in unicodedata.normalize("NFKD", line) if not unicodedata.combining(c))
            line = GAZ.sub("", line)
            line = " ".join(line.split())
            if line:
                lines.append((line, strict))
        pages.append(lines)
    docs[name] = pages
    print("read", name, flush=True)

counts = collections.Counter()
for name in CLEAN:
    for lines in docs.get(name, []):
        for line, _ in lines:
            counts.update(w.lower() for w in re.findall(r"[A-Za-z]{3,}", line))
vocab = {w for w, c in counts.items() if c >= 3}
print("vocabulary size:", len(vocab))


def keep(line, strict):
    toks = re.findall(r"[A-Za-z]{3,}", line)
    if strict:
        real = [t for t in toks if not ROMAN.match(t)]
        hits = sum(t.lower() in vocab for t in real)
        return hits >= 3 and hits / len(real) >= 0.5
    if not toks:
        return bool(re.fullmatch(r"\(?[A-Za-z]{1,4}\)?[.:;,]?", line))
    hits = sum(t.lower() in vocab for t in toks)
    return hits / len(toks) >= 0.5


def rescue(line):
    return re.sub(r"[A-Za-z]{14,}", lambda m: " ".join(wordninja.split(m.group(0))), line)


os.makedirs("data/text", exist_ok=True)
print()
for name, pages in docs.items():
    out, kept, repaired, dropped_lines, pages_kept = [], 0, 0, [], 0
    for i, lines in enumerate(pages):
        good = []
        for line, strict in lines:
            if keep(line, strict):
                good.append(line)
                continue
            fixed = rescue(line)
            if fixed != line and keep(fixed, strict):
                good.append(fixed)
                repaired += 1
            else:
                dropped_lines.append(line)
        kept += len(good)
        if good:
            pages_kept += 1
            out.append(f"=== PAGE {i + 1} ===\n" + "\n".join(good))
    with open(f"data/text/{name}.txt", "w", encoding="utf-8") as f:
        f.write("\n\n".join(out))
    print(f"{name} | pages={len(pages)} kept_pages={pages_kept} kept_lines={kept} repaired={repaired} dropped_lines={len(dropped_lines)}")
