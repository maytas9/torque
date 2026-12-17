import os, re, sqlite3, sys, time
from pathlib import Path
from dotenv import load_dotenv
from google import genai
from google.genai import types
from ddgs import DDGS

load_dotenv()
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
DB_PATH = Path("data/torque_fts.db")

client = genai.Client()

CORE = [
    "mines_act_1952", "mines_rules_1955", "coal_mines_regulations_2017",
    "metalliferous_mines_regulations_1961", "oil_mines_regulations_2017",
    "mine_rescue_rules_1985", "mines_creche_rules_1966",
    "mines_vocational_training_rules_1966",
]

STOPWORDS = {
    "a", "about", "act", "all", "am", "an", "and", "any", "are", "as", "at",
    "be", "been", "being", "by", "can", "could", "did", "do", "does",
    "explain", "for", "from", "had", "has", "have", "how", "i", "if", "in",
    "into", "is", "it", "its", "law", "laws", "me", "mine", "miner", "miners",
    "mines", "mining", "not", "of", "on", "or", "please", "rule", "rules",
    "should", "so", "some", "such", "tell", "than", "that", "the", "their",
    "them", "then", "there", "these", "they", "this", "those", "to", "was",
    "were", "what", "when", "where", "which", "who", "why", "will", "with",
    "worker", "workers", "would",
}

SYNONYMS = {
    "overtime": ['"overtime"', '"extra hours"', '"double shift"', '"spread over"', '"extra wages"'],
    "boss": ['"owner"', '"agent"', '"manager"', '"employer"', '"manager\'s agent"'],
    "worker": ['"employee"', '"miner"', '"employed in a mine"', '"adult worker"', '"persons employed"'],
    "hurt": ['"injury"', '"bodily injury"', '"serious bodily injury"', '"accident"', '"loss of life"', '"danger"'],
    "fired": ['"retrenchment"', '"discharge"', '"dismissal"', '"termination"'],
    "salary": ['"wages"', '"remuneration"', '"weekly payment"', '"rate of pay"'],
    "drinking water": ['"water supply"', '"cool drinking water"', '"hydration"'],
    "toilet": ['"latrines"', '"urinals"', '"sanitary facilities"'],
    "underground": ['"below ground"', '"underground"'],
    "surface": ['"above ground"', '"opencast"', '"surface"'],
    "working": ['"work"', '"working"', '"shift"'],
    "hours": ['"hours"', '"hour"', '"shift"', '"spreadover"'],
    "overtime": ['"overtime"', '"extra wages"'],
    "salary": ['"wages"', '"remuneration"'],
    "pay": ['"wages"', '"payment"'],
    "holiday": ['"weekly day of rest"', '"leave"', '"rest"'],
    "vacation": ['"leave with wages"', '"annual leave"'],
    "child": ['"adolescent"', '"young person"', '"age"'],
    "children": ['"adolescent"', '"young person"', '"age"'],
    "minor": ['"adolescent"', '"young person"', '"age"'],
    "minors": ['"adolescent"', '"young person"', '"age"'],
    "women": ['"woman"', '"female"', '"creche"'],
    "female": ['"woman"', '"women"', '"creche"'],
    "penalty": ['"penalty"', '"punishment"', '"imprisonment"', '"fine"'],
    "fine": ['"fine"', '"penalty"', '"punishment"'],
    "accident": ['"accident"', '"injury"', '"dangerous occurrence"', '"loss of life"'],
    "fatal": ['"fatal"', '"loss of life"', '"death"'],
    "death": ['"death"', '"loss of life"', '"fatal"'],
    "medical": ['"medical"', '"health"', '"first aid"', '"examination"'],
    "training": ['"vocational training"', '"training"'],
    "rescue": ['"rescue"', '"recovery"'],
}

INSTRUCTIONS = """You are Torque, an assistant that explains Indian mining laws in simple English.
Rules:
- Answer ONLY from the numbered excerpts below. If they do not answer the question, say so plainly.
- Use short, simple sentences that a mine worker can understand. Keep the answer under about 120 words.
- If the rule differs by situation (for example underground or surface work, adults or young persons), give each case separately.
- Say who has the duty (for example the owner, the manager or the worker). Do not use "you" for legal duties.
- If the question is general and the excerpts show different limits or cases (for example above ground and underground), include every case you find. Do not add notes in brackets.
- Prefer laws written for mines. If a rule comes from a general law such as the Factories Act, say so clearly.
- After each fact, cite the excerpt number like [2]. Cite ONLY excerpts that actually state that fact.
- End with one line: This is general information, not legal advice."""


def _connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def get_chunk_count():
    if not DB_PATH.exists():
        return 0
    with _connect() as conn:
        return conn.execute("SELECT COUNT(*) FROM mining_laws").fetchone()[0]


def reload_collection():
    return get_chunk_count()


def _fts_query(question):
    tokens = re.findall(r"[A-Za-z0-9]+", question.lower())
    filtered = [t for t in tokens if t not in STOPWORDS and len(t) > 1]
    terms = filtered or tokens
    if not terms:
        return ""
    clauses = []
    for t in terms[:12]:
        if t in SYNONYMS:
            clauses.extend(SYNONYMS[t])
        else:
            clauses.append(f'"{t}"')
    # Deduplicate while preserving order
    return " OR ".join(dict.fromkeys(clauses))


INFORMAL_SYNONYMS = {
    "accident": "accident notice inquiry investigation dangerous occurrence",
    "penalty": "penalties offence punishment fine",
    "fine": "penalties fine punishment",
    "leave": "leave wages annual leave with wages",
    "overtime": "overtime wages extra hours",
    "safety": "safety committee officers duties",
    "creche": "creche facilities children",
    "training": "vocational training center",
    "mines act": "Mines Act 1952",
    "mcdr": "Metallic and Industrial Minerals Conservation and Development Rules",
}

def normalize_query(question):
    q_lower = question.lower()
    expanded_terms = [question]
    for slang, formal in INFORMAL_SYNONYMS.items():
        if slang in q_lower:
            expanded_terms.append(formal)
    return " ".join(expanded_terms)


def retrieve(question, k_general=6, k_mining=14, per_doc=4, keep=10):
    q = _fts_query(normalize_query(question))
    if not q or not DB_PATH.exists():
        return []

    found = {}
    placeholders = ",".join("?" for _ in CORE)
    with _connect() as conn:
        queries = [
            (
                "SELECT id, doc, title, text, version, page_start, page_end, bm25(mining_laws, 0, 0, 2.0, 1.0, 0, 0, 0) AS score "
                "FROM mining_laws WHERE mining_laws MATCH ? ORDER BY score LIMIT ?",
                (q, k_general),
                1.0,
            ),
            (
                f"SELECT id, doc, title, text, version, page_start, page_end, bm25(mining_laws, 0, 0, 2.0, 1.0, 0, 0, 0) AS score "
                f"FROM mining_laws WHERE mining_laws MATCH ? AND doc IN ({placeholders}) ORDER BY score LIMIT ?",
                (q, *CORE, k_mining),
                1.35,  # Boost core mining laws (more negative = better)
            ),
        ]
        for sql, params, boost in queries:
            for row in conn.execute(sql, params):
                id_ = row["id"]
                score = float(row["score"]) * boost
                meta = {
                    "doc": row["doc"],
                    "title": row["title"],
                    "version": row["version"],
                    "page_start": row["page_start"],
                    "page_end": row["page_end"],
                }
                if id_ not in found or score < found[id_][2]:
                    found[id_] = (row["text"], meta, score)

    picked, skipped, count = [], [], {}
    for h in sorted(found.values(), key=lambda h: h[2]):
        doc = h[1]["doc"]
        if count.get(doc, 0) >= per_doc:
            skipped.append(h)
            continue
        count[doc] = count.get(doc, 0) + 1
        picked.append(h)
        if len(picked) == keep:
            break
    if len(picked) < keep:
        picked.extend(skipped[:keep - len(picked)])
    return picked


FALLBACK_MODELS = list(dict.fromkeys([
    MODEL,
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-3.5-flash",
    "gemini-3.1-flash-lite",
]))


def ask_gemini(prompt):
    for attempt in range(2):
        for model_name in FALLBACK_MODELS:
            try:
                return client.models.generate_content(model=model_name, contents=prompt).text
            except Exception as e:
                msg = str(e)
                if "503" in msg or "429" in msg or "404" in msg:
                    print(f"[torque] {model_name} busy, trying fallback...", file=sys.stderr)
                    continue
                raise
        time.sleep(2)
    return "The AI service is busy right now. Please try again in a minute."


def cited_numbers(text, n):
    nums = set()
    for group in re.findall(r"\[(\d+(?:\s*,\s*\d+)*)\]", text):
        nums.update(int(x) for x in re.split(r"\s*,\s*", group))
    return sorted(i for i in nums if 1 <= i <= n)


def _normalize_hours(text):
    if not text:
        return text
    # Fix common OCR/PDF time glitches in women working hours
    text = text.replace("between the hours of 6 am and 7 am", "between the hours of 6 A.M. and 7 P.M.")
    text = text.replace("between 10 am and 5 am", "between 10 P.M. and 5 A.M.")
    text = text.replace("between the hours of 10 am and 5 am", "between the hours of 10 P.M. and 5 A.M.")
    return text

def _normalize_hours(text):
    if not text:
        return text
    # Fix common OCR/PDF time glitches in women working hours
    text = text.replace("between the hours of 6 am and 7 am", "between the hours of 6 A.M. and 7 P.M.")
    text = text.replace("between 10 am and 5 am", "between 10 P.M. and 5 A.M.")
    text = text.replace("between the hours of 10 am and 5 am", "between the hours of 10 P.M. and 5 A.M.")
    return text

def _normalize_hours(text):
    if not text:
        return text
    # Fix common OCR/PDF time glitches in women working hours
    text = text.replace("between the hours of 6 am and 7 am", "between the hours of 6 A.M. and 7 P.M.")
    text = text.replace("between 10 am and 5 am", "between 10 P.M. and 5 A.M.")
    text = text.replace("between the hours of 10 am and 5 am", "between the hours of 10 P.M. and 5 A.M.")
    return text


def is_mining_law_relevant(question):
    check_prompt = (
        "You are a strict domain classifier for an Indian mining law assistant. "
        "Is the following question related to Indian mining laws, mine safety, "
        "mineral regulations (such as Mines Act 1952, MCDR 2017, CMR 2017, MMR 1961), "
        "DGMS circulars, mine workers' welfare/rights, or mining compliance? "
        "Reply with ONLY 'YES' or 'NO'.\n\n"
        f"Question: {question}"
    )
    verdict = (ask_gemini(check_prompt) or "").strip().upper()
    return verdict.startswith("YES")


def _needs_web_fallback(text):
    lower = (text or "").lower()
    miss_phrases = (
        "do not answer",
        "does not answer",
        "not mentioned in the provided",
        "not covered in the provided",
        "couldn't find",
        "could not find",
        "no information in the provided",
        "provided excerpts do not",
    )
    return any(p in lower for p in miss_phrases)


def answer_with_web_grounding(question):
    web_hits = []
    queries = [
        f"{question} India mining law",
        question,
    ]
    seen_urls = set()
    for q in queries:
        results = None
        for backend in ("yahoo", "auto"):
            try:
                results = DDGS(timeout=10).text(q, backend=backend, max_results=6)
                if results:
                    break
            except Exception as e:
                print(f"[torque] ddgs ({backend}) failed for {q!r}: {e}", file=sys.stderr)
        if not results:
            continue
        for r in results or []:
            href = (r.get("href") or "").strip()
            clean_url = href if href.startswith(("http://", "https://")) else ""
            title = (r.get("title") or clean_url or "Online Legal Source").strip()
            body = (r.get("body") or "").strip()
            if not body or (href and href in seen_urls):
                continue
            if href:
                seen_urls.add(href)
            meta = {
                "title": f"[Web] {title}",
                "version": clean_url,
                "page_start": "Web",
                "page_end": "Web",
            }
            web_hits.append((body, meta, 0.0))
        if len(web_hits) >= 4:
            break

    if not web_hits:
        return (
            "I couldn't find this in the local PDFs, and online legal search returned no results right now. Please try again shortly.",
            [],
            [],
        )

    excerpts = "\n\n".join(
        f"[{i + 1}] {m['title']}" + (f" ({m['version']})" if m['version'] else "") + f":\n{d}"
        for i, (d, m, _) in enumerate(web_hits)
    )
    web_prompt = (
        "You are Torque, an AI legal assistant for Indian mining laws. "
        "The user's question is not covered in the local PDF index. "
        "Answer strictly from the web search excerpts below, prioritizing official Indian legal sources "
        "(such as indiacode.nic.in, dgms.gov.in, mines.gov.in, and ibm.gov.in). "
        "Cite sources inline using [1], [2], etc. "
        "Start your answer with: '*Note: Answered using online sources (not in local PDF index).*'\n\n"
        f"WEB EXCERPTS:\n{excerpts}\n\n"
        f"QUESTION: {question}\n\nANSWER:"
    )

    text = ask_gemini(web_prompt)
    used = cited_numbers(text, len(web_hits))
    if not used:
        sources = [(i + 1, web_hits[i][1], web_hits[i][2]) for i in range(min(3, len(web_hits)))]
    else:
        sources = [(i, web_hits[i - 1][1], web_hits[i - 1][2]) for i in used]
    return text, sources, web_hits


def answer(question):
    hits = retrieve(question)
    if hits:
        excerpts = "\n\n".join(
            f"[{i + 1}] {m['title']}, page {m['page_start']}:\n{d}"
            for i, (d, m, _) in enumerate(hits)
        )
        prompt = f"{INSTRUCTIONS}\n\nEXCERPTS:\n{excerpts}\n\nQUESTION: {question}\n\nANSWER:"
        text = ask_gemini(prompt)
        if not _needs_web_fallback(text):
            used = cited_numbers(text, len(hits))
            sources = [(i, hits[i - 1][1], hits[i - 1][2]) for i in used]
            return text, sources, hits

    if not is_mining_law_relevant(question):
        return "I can only answer questions related to Indian mining laws and regulations.", [], []

    return answer_with_web_grounding(question)


if __name__ == "__main__":
    for q in sys.argv[1:]:
        text, sources, hits = answer(q)
        print("\n" + "=" * 70)
        print("Q:", q)
        print(text)
        if sources:
            print("\nSources used:")
            for i, m, dist in sources:
                print(f"  [{i}] {m['title']}, page {m['page_start']}  (score {dist:.2f})")
        elif hits:
            print("\nNo excerpt was cited. Closest passages searched:")
            for d, m, dist in hits[:3]:
                print(f"  {m['title']}, page {m['page_start']}  (score {dist:.2f})")
