import io, os, re, sqlite3, sys, time
import html
import json
import urllib.request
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


_WEB_STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
    "what", "when", "where", "why", "who", "which", "how",
    "do", "does", "did", "can", "could", "should", "must", "may", "might", "will", "would",
    "for", "of", "to", "in", "on", "at", "by", "from", "with", "under", "about",
    "between", "into", "and", "or", "as", "if", "it", "its", "this", "that",
    "have", "has", "had", "me", "my", "please", "tell", "explain", "give", "describe",
}


def _web_keywords(question):
    tokens = re.findall(r"[A-Za-z0-9]+", question)
    kept = [t for t in tokens if t.lower() not in _WEB_STOPWORDS and len(t) > 1]
    return kept or tokens


def _web_search_queries(question):
    kept = _web_keywords(question)
    q1 = " ".join(kept[:10]).strip()
    core = [t for t in kept if t.lower() not in {"rule", "rules", "law", "laws"}]
    q2 = " ".join(core[:8]).strip()
    if q2 and "india" not in q2.lower():
        q2 = f"{q2} India"
    q3 = f"{' '.join(core[:7]).strip()} provisions requirements India".strip()
    queries = []
    for q in (q1, q2, q3):
        if q and q.lower() not in {x.lower() for x in queries}:
            queries.append(q)
    return queries


def _pick_best_chunks(text, keywords, max_chunks=3, max_chars=3600):
    text = re.sub(r"[ \t]+", " ", text or "")
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if not text:
        return ""
    if len(text) <= max_chars:
        return text

    kw_lower = [k.lower() for k in keywords if len(k) > 2]
    substantive = [
        k for k in kw_lower
        if k not in {"rule", "rules", "act", "india", "indian", "law", "laws", "mine", "mining"}
    ]
    bigrams = [f"{kw_lower[i]} {kw_lower[i + 1]}" for i in range(len(kw_lower) - 1)]

    step, size = 700, 1000
    windows = []
    for start in range(0, len(text), step):
        chunk = text[start:start + size].strip()
        if len(chunk) < 60:
            continue
        cl = chunk.lower()
        distinct = sum(1 for k in set(kw_lower) if k in cl)
        sub_hits = sum(min(cl.count(k), 3) for k in set(substantive))
        bg_hits = sum(1 for bg in set(bigrams) if bg in cl)
        score = distinct * 4 + sub_hits * 2 + bg_hits * 5
        windows.append((score, start, chunk))

    if not windows:
        return text[:max_chars]

    windows.sort(key=lambda x: x[0], reverse=True)
    chosen = []
    used_ranges = []
    total = 0
    for score, start, chunk in windows:
        if score <= 0 and chosen:
            break
        if any(abs(start - s) < 600 for s in used_ranges):
            continue
        if total + len(chunk) > max_chars and chosen:
            break
        chosen.append((start, chunk))
        used_ranges.append(start)
        total += len(chunk)
        if len(chosen) >= max_chunks:
            break

    chosen.sort(key=lambda x: x[0])
    return "\n\n...\n\n".join(c for _, c in chosen)


def _extract_pdf_bytes(raw, keywords):
    if not (isinstance(raw, (bytes, bytearray)) and raw.startswith(b"%PDF") and len(raw) <= 6_000_000):
        return ""
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(raw))
    pages_text = []
    for p_idx, page in enumerate(reader.pages[:120], 1):
        pt = (page.extract_text() or "").strip()
        if pt:
            pages_text.append(f"[Page {p_idx}] {pt}")
    return _pick_best_chunks("\n\n".join(pages_text), keywords)


def _html_to_text(raw_html):
    cleaned = re.sub(r"(?is)<(script|style|noscript|header|footer|nav).*?>.*?</\1>", " ", raw_html)
    cleaned = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>|</tr>|</h[1-6]>", "\n", cleaned)
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    return html.unescape(cleaned)


def _fetch_relevant_excerpt(url, keywords, fallback_snippet):
    if not url.startswith(("http://", "https://")):
        return fallback_snippet

    is_pdf_url = url.lower().split("?", 1)[0].endswith(".pdf")

    # 1. Try DDGS extract first
    try:
        if is_pdf_url:
            res = DDGS(timeout=12).extract(url, fmt="content")
            raw = res.get("content") if isinstance(res, dict) else res
            picked = _extract_pdf_bytes(raw, keywords)
            if len(picked) > len(fallback_snippet):
                return picked
        else:
            res = DDGS(timeout=10).extract(url, fmt="text_plain")
            raw = res.get("content") if isinstance(res, dict) else res
            if isinstance(raw, bytes):
                raw = raw.decode("utf-8", errors="ignore")
            if isinstance(raw, str):
                picked = _pick_best_chunks(raw, keywords)
                if len(picked) > len(fallback_snippet):
                    return picked
    except Exception as e:
        print(f"[torque] ddgs extract failed for {url[:80]}: {e}", file=sys.stderr)

    # 2. Fallback: direct urllib fetch (keeps standard TLS verification)
    try:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/130.0 Safari/537.36"},
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            ctype = (resp.headers.get("Content-Type") or "").lower()
            raw = resp.read(6_000_001)
        if len(raw) <= 6_000_000:
            if is_pdf_url or "pdf" in ctype or raw.startswith(b"%PDF"):
                picked = _extract_pdf_bytes(raw, keywords)
            else:
                text = _html_to_text(raw.decode("utf-8", errors="ignore"))
                picked = _pick_best_chunks(text, keywords)
            if len(picked) > len(fallback_snippet):
                return picked
    except Exception as e:
        print(f"[torque] urllib fetch failed for {url[:80]}: {e}", file=sys.stderr)

    return fallback_snippet


def _tavily_search(question, max_results=5):
    api_key = (os.getenv("TAVILY_API_KEY") or "").strip()
    if not api_key:
        return []
    payload = json.dumps({
        "query": f"{question} India mining law",
        "search_depth": "basic",
        "max_results": max_results,
        "include_raw_content": False,
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://api.tavily.com/search",
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="ignore"))
        hits = []
        for r in data.get("results") or []:
            url = (r.get("url") or "").strip()
            title = (r.get("title") or url or "Online Legal Source").strip()
            body = (r.get("content") or "").strip()
            if body:
                hits.append((url, title, body))
        print(f"[torque] tavily returned {len(hits)} results", file=sys.stderr)
        return hits
    except Exception as e:
        print(f"[torque] tavily search failed: {e}", file=sys.stderr)
        return []


def _is_pdf_url(url):
    return (url or "").lower().split("?", 1)[0].endswith(".pdf")


def _source_priority(href):
    h = (href or "").lower()
    if not h.startswith(("http://", "https://")):
        return 4
    is_gov = any(dom in h for dom in (".gov.in", ".nic.in", "indiacode.nic.in"))
    is_pdf = _is_pdf_url(h)
    if is_gov and not is_pdf:
        return 0
    if is_gov and is_pdf:
        return 1
    if not is_pdf:
        return 2
    return 3


def _ddgs_collect(queries):
    raw_results = []
    seen_urls = set()
    backends = ("yahoo", "google", "duckduckgo", "startpage", "mojeek", "auto")

    for q in queries:
        got_direct = False
        for backend in backends:
            try:
                results = DDGS(timeout=10).text(q, backend=backend, max_results=6)
            except Exception as e:
                print(f"[torque] ddgs ({backend}) failed for {q!r}: {e}", file=sys.stderr)
                continue
            if not results:
                continue
            direct_count = 0
            for r in results:
                href = (r.get("href") or "").strip()
                title = (r.get("title") or href or "Online Legal Source").strip()
                body = (r.get("body") or "").strip()
                if not body or (href and href in seen_urls):
                    continue
                if href:
                    seen_urls.add(href)
                if href.startswith(("http://", "https://")):
                    direct_count += 1
                raw_results.append((_source_priority(href), href, title, body))
            print(f"[torque] ddgs ({backend}) q={q!r} -> {len(results)} rows ({direct_count} direct URLs)", file=sys.stderr)
            if direct_count >= 2:
                got_direct = True
                break
        if got_direct and len([x for x in raw_results if x[0] < 4]) >= 4:
            break

    return raw_results


def _select_balanced(raw_results, limit=5):
    raw_results.sort(key=lambda x: x[0])
    chosen = []
    pdf_count = 0
    deferred = []
    for item in raw_results:
        _, href, _, _ = item
        if _is_pdf_url(href):
            if pdf_count < 2:
                chosen.append(item)
                pdf_count += 1
            else:
                deferred.append(item)
        else:
            chosen.append(item)
        if len(chosen) >= limit:
            break
    for item in deferred:
        if len(chosen) >= limit:
            break
        chosen.append(item)
    return chosen


def _is_empty_web_answer(text):
    lower = (text or "").lower()
    return any(p in lower for p in (
        "no mention",
        "no information",
        "do not mention",
        "does not mention",
        "do not contain",
        "does not contain",
        "do not answer",
        "does not answer",
        "not covered",
        "not mentioned",
    ))


def _synthesize_web_hits(question, web_hits):
    excerpts = "\n\n".join(
        f"[{i + 1}] {m['title']}" + (f" ({m['version']})" if m['version'] else "") + f":\n{d}"
        for i, (d, m, _) in enumerate(web_hits)
    )
    web_prompt = (
        "You are Torque, an AI legal assistant for Indian mining laws. "
        "The user's question is not covered in the local PDF index. "
        "Answer strictly from the web excerpts below, prioritizing official Indian legal sources "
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
    return text, sources


def _build_web_hits(selected, keywords, skip_fetch_if_long=False):
    web_hits = []
    fetched = 0
    for item in selected:
        if len(item) == 4:
            _, href, title, body = item
        else:
            href, title, body = item
        clean_url = href if href.startswith(("http://", "https://")) else ""
        excerpt = body
        needs_fetch = clean_url and fetched < 3 and (not skip_fetch_if_long or len(body) < 400)
        if needs_fetch:
            excerpt = _fetch_relevant_excerpt(clean_url, keywords, body)
            if len(excerpt) > len(body):
                fetched += 1
        meta = {
            "title": f"[Web] {title}",
            "version": clean_url,
            "page_start": "Web",
            "page_end": "Web",
        }
        web_hits.append((excerpt, meta, 0.0))
    print(f"[torque] web_hits lengths={[len(d) for d, _, _ in web_hits]} urls={[bool(m['version']) for _, m, _ in web_hits]}", file=sys.stderr)
    return web_hits


def answer_with_web_grounding(question):
    keywords = _web_keywords(question)

    # 1. Preferred on Render: Tavily Search API (if TAVILY_API_KEY is configured)
    tavily_rows = _tavily_search(question, max_results=5)
    if tavily_rows:
        web_hits = _build_web_hits(tavily_rows, keywords, skip_fetch_if_long=True)
        text, sources = _synthesize_web_hits(question, web_hits)
        if not _is_empty_web_answer(text):
            return text, sources, web_hits

    # 2. Keyless fallback: DDGS across direct-URL backends with HTML+PDF balance
    queries = _web_search_queries(question)
    raw_results = _ddgs_collect(queries[:2])
    if not raw_results:
        return (
            "I couldn't find this in the local PDFs, and online legal search returned no results right now. Please try again shortly.",
            [],
            [],
        )

    selected = _select_balanced(raw_results, limit=5)
    web_hits = _build_web_hits(selected, keywords)
    text, sources = _synthesize_web_hits(question, web_hits)

    # 3. Retry once with an explainer-focused query if excerpts missed the rules
    if _is_empty_web_answer(text) and len(queries) > 2:
        print("[torque] first web pass lacked rule text; retrying with provisions query...", file=sys.stderr)
        retry_raw = _ddgs_collect([queries[2]])
        if retry_raw:
            retry_hits = _build_web_hits(_select_balanced(retry_raw, limit=5), keywords)
            retry_text, retry_sources = _synthesize_web_hits(question, retry_hits)
            if not _is_empty_web_answer(retry_text):
                return retry_text, retry_sources, retry_hits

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
