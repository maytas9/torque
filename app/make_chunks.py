import glob, json, os, re

TITLES = {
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

TARGET, MINIMUM = 900, 450
SECTION = re.compile(r"^(\d+[A-Z]?\.\s+\S|CHAPTER\s)")


def make_chunk(name, idx, buf):
    return {
        "id": f"{name}-{idx}",
        "doc": name,
        "title": TITLES.get(name, name),
        "page_start": buf[0][0],
        "page_end": buf[-1][0],
        "text": "\n".join(line for _, line in buf),
    }


all_chunks = []
for path in sorted(glob.glob("data/text/*.txt")):
    name = os.path.splitext(os.path.basename(path))[0]
    raw = open(path, encoding="utf-8").read()
    parts = re.split(r"=== PAGE (\d+) ===\n", raw)
    lines = []
    for k in range(1, len(parts), 2):
        page = int(parts[k])
        for line in parts[k + 1].split("\n"):
            if line.strip():
                lines.append((page, line.strip()))

    chunks, buf, size = [], [], 0
    for page, line in lines:
        new_section = bool(SECTION.match(line))
        if buf and (size + len(line) > TARGET or (new_section and size >= MINIMUM)):
            chunks.append(make_chunk(name, len(chunks), buf))
            buf = [] if new_section else buf[-2:]
            size = sum(len(l) + 1 for _, l in buf)
        buf.append((page, line))
        size += len(line) + 1
    if buf:
        chunks.append(make_chunk(name, len(chunks), buf))

    avg = sum(len(c["text"]) for c in chunks) // max(1, len(chunks))
    print(f"{name} | chunks={len(chunks)} avg_chars={avg}")
    all_chunks.extend(chunks)

with open("data/chunks.jsonl", "w", encoding="utf-8") as f:
    for c in all_chunks:
        f.write(json.dumps(c, ensure_ascii=False) + "\n")

print("\nTOTAL chunks:", len(all_chunks))
for c in all_chunks:
    if c["id"] in ("mines_act_1952-6", "mines_act_1952-7"):
        print(f"\n--- {c['id']} | {c['title']} | pages {c['page_start']}-{c['page_end']} ---")
        print(c["text"])
