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


def retrieve(question, k_general=6, k_mining=14, per_doc=4, keep=10, scope="all"):
    q = _fts_query(normalize_query(question))
    if not q or not DB_PATH.exists():
        return []

    allowed = SCOPE_DOCS.get(scope)
    core_list = [d for d in CORE if (allowed is None or d in allowed)]
    found = {}
    with _connect() as conn:
        queries = []
        if allowed is None:
            queries.append((
                "SELECT id, doc, title, text, version, page_start, page_end, bm25(mining_laws, 0, 0, 2.0, 1.0, 0, 0, 0) AS score "
                "FROM mining_laws WHERE mining_laws MATCH ? ORDER BY score LIMIT ?",
                (q, k_general),
                1.0,
            ))
        else:
            ap = ",".join("?" for _ in allowed)
            queries.append((
                f"SELECT id, doc, title, text, version, page_start, page_end, bm25(mining_laws, 0, 0, 2.0, 1.0, 0, 0, 0) AS score "
                f"FROM mining_laws WHERE mining_laws MATCH ? AND doc IN ({ap}) ORDER BY score LIMIT ?",
                (q, *allowed, k_general + 4),
                1.0,
            ))
        if core_list:
            placeholders = ",".join("?" for _ in core_list)
            queries.append((
                f"SELECT id, doc, title, text, version, page_start, page_end, bm25(mining_laws, 0, 0, 2.0, 1.0, 0, 0, 0) AS score "
                f"FROM mining_laws WHERE mining_laws MATCH ? AND doc IN ({placeholders}) ORDER BY score LIMIT ?",
                (q, *core_list, k_mining),
                1.35,
            ))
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
        "If an official .gov.in or .nic.in statute conflicts with a third-party blog or another sector's guideline (such as coal vs. non-coal), treat the official statute as authoritative. "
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


def answer(question, mode="simple", language="en", scope="all", pdf_id="", pdf_action="qa"):
    mode = "detailed" if mode == "detailed" else "simple"
    language = language if language in ("hi", "kn") else "en"
    scope = scope if scope in SCOPE_DOCS else "all"
    pdf_action = pdf_action if pdf_action in ("summarize", "compare") else "qa"

    if pdf_id:
        _prune_pdfs()
        pdf = _uploaded_pdfs.get(pdf_id)
        if not pdf:
            return "Your uploaded PDF expired. Please upload it again.", [], []
        return _answer_with_uploaded_pdf(question, pdf, pdf_action, mode, language, scope)

    hits = retrieve(question, scope=scope)
    if hits:
        excerpts = "\n\n".join(
            f"[{i + 1}] {m['title']}, page {m['page_start']}:\n{d}"
            for i, (d, m, _) in enumerate(hits)
        )
        style_rule = _style_instruction(mode, language)
        scope_hint = f"\nScope filter active: {SCOPE_LABELS[scope]}." if scope != "all" else ""
        prompt = f"{INSTRUCTIONS}\n- Language & clarity rule: {style_rule}{scope_hint}\n\nEXCERPTS:\n{excerpts}\n\nQUESTION: {question}\n\nANSWER:"
        text = ask_gemini(prompt)
        if not _needs_web_fallback(text):
            used = cited_numbers(text, len(hits))
            sources = [(i, hits[i - 1][1], hits[i - 1][2]) for i in used]
            return text, sources, hits

    if not is_mining_law_relevant(question):
        return "I can only answer questions related to Indian mining laws and regulations.", [], []

    return answer_with_web_grounding(question)



import secrets as _secrets
from collections import OrderedDict as _OrderedDict

SCOPE_DOCS = {
    "all": None,
    "coal": [
        "coal_mines_regulations_2017", "mines_act_1952", "mines_rules_1955",
        "mine_rescue_rules_1985", "mines_creche_rules_1966",
        "mines_vocational_training_rules_1966", "explosives_rules_2008",
        "cea_safety_regulations_2023",
    ],
    "metal": [
        "metalliferous_mines_regulations_1961", "mines_act_1952", "mines_rules_1955",
        "mine_rescue_rules_1985", "mines_creche_rules_1966",
        "mines_vocational_training_rules_1966", "explosives_rules_2008",
        "mmdr_act_1957", "cea_safety_regulations_2023",
    ],
    "oil": [
        "oil_mines_regulations_2017", "mines_act_1952", "mines_rules_1955",
        "mine_rescue_rules_1985", "mines_creche_rules_1966",
        "mines_vocational_training_rules_1966", "cea_safety_regulations_2023",
    ],
    "osh": [
        "osh_code_2020", "osh_wc_central_rules_2026", "mines_act_1952", "factories_act_1948",
    ],
}

SCOPE_LABELS = {
    "all": "All 14 Indexed Laws",
    "coal": "Coal Mines (CMR 2017 & Core Acts)",
    "metal": "Metalliferous Mines (MMR 1961 & Core Acts)",
    "oil": "Oil Mines (OMR 2017 & Core Acts)",
    "osh": "OSH Code 2020 & Central Rules",
}

_PDF_TTL = 2 * 60 * 60
_MAX_PDFS = 40
_uploaded_pdfs = _OrderedDict()


def _prune_pdfs():
    now = time.time()
    stale = [k for k, v in _uploaded_pdfs.items() if now - v["created_at"] > _PDF_TTL]
    for k in stale:
        _uploaded_pdfs.pop(k, None)
    while len(_uploaded_pdfs) > _MAX_PDFS:
        _uploaded_pdfs.popitem(last=False)


def save_uploaded_pdf(raw_bytes, filename):
    from pypdf import PdfReader
    if not isinstance(raw_bytes, (bytes, bytearray)) or not raw_bytes.startswith(b"%PDF"):
        raise ValueError("Please upload a valid .pdf file.")
    reader = PdfReader(io.BytesIO(raw_bytes))
    pages = []
    total_chars = 0
    for idx, page in enumerate(reader.pages[:60], 1):
        txt = re.sub(r"[ \t]+", " ", (page.extract_text() or "")).strip()
        if not txt:
            continue
        if total_chars >= 120000:
            break
        piece = txt[:120000 - total_chars]
        pages.append({"page": idx, "text": piece})
        total_chars += len(piece)
    if not pages:
        raise ValueError("No readable text found in this PDF. Please upload a text-based PDF (not a scanned image).")
    _prune_pdfs()
    doc_id = _secrets.token_hex(12)
    clean_name = os.path.basename(filename or "uploaded.pdf")[:120]
    _uploaded_pdfs[doc_id] = {
        "doc_id": doc_id,
        "filename": clean_name,
        "page_count": len(reader.pages) or len(pages),
        "pages": pages,
        "created_at": time.time(),
    }
    return {
        "docId": doc_id,
        "filename": clean_name,
        "pageCount": len(reader.pages) or len(pages),
        "chars": total_chars,
    }


def remove_uploaded_pdf(doc_id):
    _uploaded_pdfs.pop(doc_id, None)


def _style_instruction(mode, language):
    if language == "hi":
        return "Write your entire answer in simple, clear Hindi (Devanagari script) that a mine worker can easily read. Keep Act names, section numbers, and [n] citations accurate (Act names may stay in English/brackets for clarity)."
    if language == "kn":
        return "Write your entire answer in simple, clear Kannada script that a mine worker can easily read. Keep Act names, section numbers, and [n] citations accurate (Act names may stay in English/brackets for clarity)."
    if mode == "detailed":
        return "Use precise official legal terminology and mention exact sections, rules, and exceptions clearly (keep under ~200 words)."
    return "Use short, simple English sentences that a mine worker can understand (keep under ~130 words)."


def _select_pdf_pages(pdf, query, max_chars=10000):
    tokens = [t for t in re.findall(r"[a-z0-9]+", (query or "").lower()) if t not in STOPWORDS and len(t) > 1]
    if not tokens:
        out, total = [], 0
        for pg in pdf["pages"]:
            if total + len(pg["text"]) > max_chars and out:
                break
            out.append(pg)
            total += len(pg["text"])
        return out
    scored = []
    for pg in pdf["pages"]:
        low = pg["text"].lower()
        score = sum(min(low.count(t), 5) for t in tokens)
        scored.append((score, pg["page"], pg))
    scored.sort(key=lambda x: (-x[0], x[1]))
    picked, total = [], 0
    for score, _, pg in scored:
        if score == 0 and picked:
            break
        clipped = pg["text"][:3200]
        if total + len(clipped) > max_chars and picked:
            break
        picked.append({"page": pg["page"], "text": clipped})
        total += len(clipped)
        if len(picked) >= 5:
            break
    picked.sort(key=lambda x: x["page"])
    return picked


def _answer_with_uploaded_pdf(question, pdf, pdf_action, mode, language, scope):
    style_rule = _style_instruction(mode, language)
    chosen = _select_pdf_pages(pdf, "" if pdf_action == "summarize" else question, 12000 if pdf_action == "summarize" else 9000)
    combined = [
        (
            p["text"],
            {"doc": "", "isPdf": True, "title": f"Uploaded: {pdf['filename']}", "version": "Uploaded PDF", "page_start": p["page"], "page_end": p["page"]},
            0.0,
        )
        for p in chosen
    ]
    if pdf_action in ("compare", "qa"):
        q_search = (question + " " + " ".join(p["text"][:500] for p in chosen)[:700]) if pdf_action == "compare" else question
        combined.extend(retrieve(q_search, k_general=4, k_mining=8, per_doc=3, keep=6, scope=scope))

    excerpts = "\n\n".join(f"[{i + 1}] {m['title']}, page {m['page_start']}:\n{d}" for i, (d, m, _) in enumerate(combined))
    if pdf_action == "summarize":
        task = (
            "Summarize the uploaded mining document clearly using these 4 short bold headings:\n"
            "**What it says**\n**Who must act**\n**Deadlines & Limits**\n**Penalties**\n"
            "(If any heading is not mentioned in the document, write 'Not specified in this PDF.')\n"
            "Cite excerpt numbers like [1] after each fact. End with one line: This is general information, not legal advice."
        )
    elif pdf_action == "compare":
        task = (
            "Compare the uploaded PDF against the official Indian mining law excerpts below.\n"
            "Use these 3 short bold headings:\n"
            "**Matches official law**\n**Differences or stricter rules**\n**Points to verify**\n"
            "Cite excerpt numbers like [1] after each point. End with one line: This is general information, not legal advice."
        )
    else:
        task = (
            "Answer the user's question using the uploaded PDF excerpts first, and cross-reference the official Indian mining law excerpts where helpful.\n"
            "Say plainly if the PDF does not cover something.\n"
            "Cite excerpt numbers like [1] after each fact. End with one line: This is general information, not legal advice."
        )
    prompt = f"You are Torque, an assistant explaining Indian mining laws and notices.\nStyle rule: {style_rule}\n{task}\n\nEXCERPTS:\n{excerpts}\n\nREQUEST: {question}\n\nANSWER:"
    text = ask_gemini(prompt)
    used = cited_numbers(text, len(combined))
    indices = used or list(range(1, min(4, len(combined) + 1)))
    sources = [(i, combined[i - 1][1], combined[i - 1][2]) for i in indices]
    return text, sources, combined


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


# === Torque v2: Laws Library, Search, OSH Compare, Follow-Ups & Natural Gemini TTS ===
import base64 as _b64
import io as _io
import json as _json
import os as _os
import re as _re
import urllib.error as _urlerr
import urllib.request as _urlreq
import wave as _wave


def _is_osh_doc(doc_slug):
    d = str(doc_slug or "").lower()
    return "osh" in d or "occupational_safety" in d


def list_laws():
    conn = _connect()
    try:
        rows = conn.execute(
            """
            SELECT doc, title, version, COUNT(*) AS chunks,
                   COALESCE(SUM(LENGTH(text)), 0) AS bytes
            FROM mining_laws
            GROUP BY doc, title, version
            ORDER BY title COLLATE NOCASE ASC
            """
        ).fetchall()
        laws = [
            {
                "doc": r[0],
                "title": r[1] or r[0],
                "version": r[2] or "Indexed",
                "chunks": int(r[3] or 0),
                "size_kb": round((r[4] or 0) / 1024.0, 1),
            }
            for r in rows
        ]
        total = sum(x["chunks"] for x in laws)
        return {"totalChunks": total, "laws": laws}
    finally:
        conn.close()


def search_chunks(query, doc_filter="", limit=15):
    q = str(query or "").strip()
    if not q:
        return []
    fts_q = _fts_query(q)
    if not fts_q:
        return []
    terms = [t.lower() for t in _re.findall(r"[a-zA-Z0-9]{2,}", q)]
    conn = _connect()
    try:
        if doc_filter:
            rows = conn.execute(
                """
                SELECT doc, title, version, page_start, text
                FROM mining_laws
                WHERE mining_laws MATCH ? AND doc = ?
                ORDER BY bm25(mining_laws)
                LIMIT ?
                """,
                (fts_q, doc_filter, int(limit)),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT doc, title, version, page_start, text
                FROM mining_laws
                WHERE mining_laws MATCH ?
                ORDER BY bm25(mining_laws)
                LIMIT ?
                """,
                (fts_q, int(limit)),
            ).fetchall()
        results = []
        for doc, title, version, page, text in rows:
            clean = _re.sub(r"\s+", " ", str(text or "")).strip()
            low = clean.lower()
            pos = -1
            for t in terms:
                idx = low.find(t)
                if idx != -1 and (pos == -1 or idx < pos):
                    pos = idx
            start = max(0, pos - 40 if pos > 40 else 0)
            snippet = ("…" if start > 0 else "") + clean[start : start + 210] + ("…" if start + 210 < len(clean) else "")
            results.append(
                {
                    "doc": doc,
                    "title": title,
                    "version": version or "",
                    "page": page,
                    "snippet": snippet,
                }
            )
        return results
    except Exception:
        return []
    finally:
        conn.close()


def extract_followups(raw_text):
    text = str(raw_text or "").strip()
    m = _re.search(r"(?:^|\n)\s*FOLLOWUPS\s*:\s*(.+)$", text, _re.IGNORECASE)
    if not m:
        return text, []
    items = [p.strip(" -\t\"'") for p in m.group(1).split("|") if p.strip(" -\t\"'")]
    cleaned = text[: m.start()].strip()
    return cleaned, items[:3]


def generate_followups(question, answer_text, language="en"):
    try:
        lang_name = "Hindi (Devanagari script)" if language == "hi" else "Kannada (Kannada script)" if language == "kn" else "simple English"
        prompt = (
            f"Based on this Indian mining law Q&A, suggest exactly 3 short, useful follow-up questions "
            f"a worker or student might ask next. Write them in {lang_name}. "
            f"Return ONLY one line in this exact format:\n"
            f"FOLLOWUPS: question 1 | question 2 | question 3\n\n"
            f"Question: {question}\n"
            f"Answer: {str(answer_text)[:1200]}"
        )
        raw = ask_gemini(prompt)
        _, items = extract_followups(raw)
        return items
    except Exception:
        return []


def answer_compare_osh(question, mode="simple", language="en"):
    hits = retrieve(question, k_general=10, k_mining=20, per_doc=5, keep=28, scope="all")
    legacy_hits = [h for h in hits if not _is_osh_doc(h[1].get("doc", ""))][:5]
    osh_hits = [h for h in hits if _is_osh_doc(h[1].get("doc", ""))][:5]
    combined = legacy_hits + osh_hits
    if not combined:
        return ("I could not find matching sections to compare in the indexed laws.", [], [])

    blocks = []
    for i, (txt, meta) in enumerate(combined, start=1):
        label = "OSH Code / Rules" if _is_osh_doc(meta.get("doc", "")) else "Legacy Law"
        blocks.append(f"[{i}] ({label}) {meta.get('title','')} ({meta.get('version','')}, p. {meta.get('page_start','1')}):\n{txt}")

    style = _style_instruction(mode, language)
    prompt = (
        f"You are Torque, an Indian mining law assistant.\n"
        f"{style}\n"
        f"Compare the **Old/Legacy Mining Law** against the **OSH Code 2020 / OSH&WC Rules** for this question.\n"
        f"Use clear headings:\n"
        f"**Old Law (Legacy Acts/Rules)**\n"
        f"**New OSH Code 2020 & Rules**\n"
        f"**What Changed / Practical Takeaway**\n"
        f"Cite inline like [1], [2] using ONLY the provided excerpts. "
        f"If one side is not covered in the excerpts, say so plainly.\n"
        f"End with a single line:\nFOLLOWUPS: q1 | q2 | q3\n\n"
        f"Question: {question}\n\nExcerpts:\n" + "\n\n".join(blocks)
    )
    raw = ask_gemini(prompt)
    clean_text, followups = extract_followups(raw)
    used = cited_numbers(clean_text, len(combined))
    sources = [
        {
            "index": i,
            "doc": combined[i - 1][1].get("doc", ""),
            "title": combined[i - 1][1].get("title", ""),
            "version": combined[i - 1][1].get("version", ""),
            "page": combined[i - 1][1].get("page_start", "1"),
        }
        for i in used
    ]
    return clean_text, sources, followups


def _pcm_to_wav(pcm_bytes, sample_rate=24000, channels=1, sampwidth=2):
    buf = _io.BytesIO()
    with _wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(sampwidth)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


def _clean_for_tts(raw_text, max_chars=1400):
    t = str(raw_text or "")
    t = _re.sub(r"\[\d+(?:\s*,\s*\d+)*\]", "", t)
    t = _re.sub(r"https?://\S+", "", t)
    t = _re.sub(r"\*\*([^*]+)\*\*", r"\1", t)
    t = _re.sub(r"\*([^*]+)\*", r"\1", t)
    t = _re.sub(r"^#{1,4}\s+", "", t, flags=_re.MULTILINE)
    t = _re.sub(r"^\s*[-*•]\s+", "", t, flags=_re.MULTILINE)
    t = _re.sub(r"\s+", " ", t).strip()
    if len(t) <= max_chars:
        return t
    cut = t[:max_chars]
    last_end = max(cut.rfind("."), cut.rfind("।"), cut.rfind("?"), cut.rfind("!"))
    return cut[: last_end + 1].strip() if last_end > 300 else cut.strip()


_TTS_PREF = None


def _extract_audio_bytes(obj):
    if isinstance(obj, dict):
        if obj.get("type") == "audio" and isinstance(obj.get("data"), str) and obj["data"]:
            raw = _b64.b64decode(obj["data"])
            mime = str(obj.get("mime_type") or obj.get("mimeType") or "").lower()
            return raw if ("wav" in mime or raw[:4] == b"RIFF") else _pcm_to_wav(raw, 24000, 1, 2)
        if "inlineData" in obj and isinstance(obj["inlineData"], dict) and obj["inlineData"].get("data"):
            raw = _b64.b64decode(obj["inlineData"]["data"])
            mime = str(obj["inlineData"].get("mimeType") or "").lower()
            return raw if ("wav" in mime or raw[:4] == b"RIFF") else _pcm_to_wav(raw, 24000, 1, 2)
        for key in ("output_audio", "outputs", "steps", "content", "parts", "candidates"):
            if key in obj:
                found = _extract_audio_bytes(obj[key])
                if found:
                    return found
        if "data" in obj and isinstance(obj["data"], str) and len(obj["data"]) > 200:
            mime = str(obj.get("mime_type") or obj.get("mimeType") or "").lower()
            if "audio" in mime:
                raw = _b64.b64decode(obj["data"])
                return raw if ("wav" in mime or raw[:4] == b"RIFF") else _pcm_to_wav(raw, 24000, 1, 2)
    elif isinstance(obj, list):
        for item in obj:
            found = _extract_audio_bytes(item)
            if found:
                return found
    return None


_TTS_CACHE = {}


def _edge_tts_mp3(text, language="en"):
    import asyncio
    import edge_tts

    voice = (
        "hi-IN-SwaraNeural"
        if language == "hi"
        else "kn-IN-SapnaNeural"
        if language == "kn"
        else "en-IN-NeerjaNeural"
    )

    async def _gen():
        comm = edge_tts.Communicate(text, voice)
        chunks = []
        async for chunk in comm.stream():
            if chunk.get("type") == "audio":
                chunks.append(chunk["data"])
        return b"".join(chunks)

    return asyncio.run(_gen())


def synthesize_speech(raw_text, language="en"):
    cleaned = _clean_for_tts(raw_text, max_chars=1400)
    if not cleaned:
        raise ValueError("No readable text provided.")

    lang = str(language or "en").lower()
    lang_tag = "hi-IN" if lang == "hi" else "kn-IN" if lang == "kn" else "en-IN"
    cache_key = f"{lang_tag}::{cleaned}"
    if cache_key in _TTS_CACHE:
        return _TTS_CACHE[cache_key]

    def _store(data, mime):
        if len(_TTS_CACHE) >= 40:
            _TTS_CACHE.pop(next(iter(_TTS_CACHE)))
        _TTS_CACHE[cache_key] = (data, mime)
        return (data, mime)

    api_key = _os.getenv("GEMINI_API_KEY", "").strip()
    if api_key:
        style = (
            "Natural, warm, clear Indian Hindi speaker reading helpful guidance smoothly."
            if lang == "hi"
            else "Natural, warm, clear Indian Kannada speaker reading helpful guidance smoothly."
            if lang == "kn"
            else "Natural, warm, clear Indian English speaker reading helpful guidance smoothly."
        )
        # Primary: Gemini 3.8 Flash Lite TTS
        try:
            payload = {
                "model": "gemini-3.8-flash-lite-tts",
                "input": [{"type": "text", "text": cleaned, "annotations": [{"type": "speech_metadata", "style": style}]}],
                "response_format": {"type": "audio"},
                "generation_config": {"speech_config": [{"language": lang_tag, "voice": "Kore"}]},
                "store": False,
            }
            req = _urlreq.Request(
                "https://generativelanguage.googleapis.com/v1beta/interactions",
                data=_json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
                method="POST",
            )
            with _urlreq.urlopen(req, timeout=18) as resp:
                data = _json.loads(resp.read().decode("utf-8"))
            wav = _extract_audio_bytes(data)
            if wav:
                return _store(wav, "audio/wav")
        except Exception:
            pass

    # Fallback: free neural Indian voices via edge-tts (no 10/day cap)
    try:
        mp3 = _edge_tts_mp3(cleaned, lang)
        if mp3:
            return _store(mp3, "audio/mpeg")
    except Exception as e:
        raise RuntimeError(f"Voice quota temporarily reached and fallback failed: {e}")


def is_mining_pdf_relevant(filename, pages):
    parts = []
    for p in (pages or [])[:4]:
        if isinstance(p, dict):
            parts.append(str(p.get("text") or ""))
        elif isinstance(p, (list, tuple)) and len(p) >= 2:
            parts.append(str(p[1] or ""))
        else:
            parts.append(str(p))
    sample = "\n".join(parts)[:3500]
    cleaned = _re.sub(
        r"\b(?:data|text|crypto(?:currency)?|bitcoin|opinion|web)\s+mining\b",
        " ",
        f"{filename} {sample}",
        flags=_re.IGNORECASE,
    )
    kw_hits = sum(1 for pat in _MINING_PDF_PATTERNS if _re.search(pat, cleaned, _re.IGNORECASE))

    if _os.getenv("GEMINI_API_KEY", "").strip():
        try:
            prompt = (
                "You are a strict domain classifier for an Indian mining law assistant called Torque. "
                "Does the uploaded PDF below relate to Indian mining, mining laws, mine safety, "
                "mineral regulations, DGMS circulars/notices, explosives in mines, quarries, oil/coal/metal mines, "
                "or mine workers' safety, health, welfare, wages, or working-condition rules (including OSH Code 2020)? "
                "Reject unrelated documents such as resumes, CVs, recipes, personal invoices, unrelated college "
                "assignments, novels, crypto/data mining articles, or general non-mining PDFs. "
                "Reply with ONLY 'YES' or 'NO'.\n\n"
                f"Filename: {filename}\n\nExcerpt:\n{sample}"
            )
            verdict = str(ask_gemini(prompt) or "").strip().upper()
            return verdict.startswith("YES")
        except Exception:
            pass
    return kw_hits >= 2


def _unpack_hit(hit):
    if isinstance(hit, dict):
        return str(hit.get("text") or ""), (hit.get("meta") if isinstance(hit.get("meta"), dict) else hit)
    if isinstance(hit, (tuple, list)):
        if len(hit) >= 2 and isinstance(hit[1], dict):
            return str(hit[0] or ""), hit[1]
        if len(hit) >= 3 and isinstance(hit[2], dict):
            return str(hit[1] or ""), hit[2]
        if len(hit) >= 2 and isinstance(hit[0], dict):
            return str(hit[1] or ""), hit[0]
    return str(hit), {}


def answer_scenario(scenario, mode="simple", language="en", scope="all"):
    if not is_mining_law_relevant(scenario):
        return (
            "Please describe an Indian mining law, mine safety, incident, or worker-welfare scenario "
            "(for example, an underground injury, gas detection, blasting misfire, or overtime dispute).",
            [],
            [],
        )
    raw_hits = retrieve(scenario, k_general=5, k_mining=12, per_doc=4, keep=12, scope=scope)
    hits = [_unpack_hit(h) for h in (raw_hits or [])]
    if not hits:
        return (
            "I couldn't find matching excerpts in the indexed Indian mining laws for this scenario. "
            "Try adding details like coal/metal/oil mine, underground vs. opencast, or the safety issue.",
            [],
            [],
        )
    style = _style_instruction(mode, language)
    excerpts = "\n\n".join(
        f"[{i}] {meta.get('title','')}, page {meta.get('page_start','1')}:\n{txt}"
        for i, (txt, meta) in enumerate(hits, start=1)
    )
    prompt = (
        f"You are Torque Scenario Advisor, an emergency and compliance action guide grounded strictly in Indian mining laws.\n"
        f"Style rule: {style}\n"
        f"Analyze the real-life mining scenario below and reply using ONLY these exact 4 bold headings with concise, practical bullets under each:\n"
        f"**Immediate Action (Right Now)**\n"
        f"**Who to Notify & Deadlines**\n"
        f"**Manager / Employer Legal Duties**\n"
        f"**Penalties or Risks**\n"
        f"If any heading is not covered by the excerpts, write: \"Not specified in the matched excerpts — verify with DGMS or the full Act.\"\n"
        f"After each fact, cite the excerpt number like [2].\n"
        f"End with one line: This is general information, not legal advice.\n"
        f"Also end with a single line: FOLLOWUPS: q1 | q2 | q3\n\n"
        f"EXCERPTS:\n{excerpts}\n\n"
        f"SCENARIO: {scenario}\n\nACTION PLAYBOOK:"
    )
    raw = ask_gemini(prompt)
    clean_text, followups = extract_followups(raw)
    used = cited_numbers(clean_text, len(hits))
    indices = used if used else list(range(1, min(5, len(hits) + 1)))
    sources = [
        {
            "index": i,
            "doc": hits[i - 1][1].get("doc", ""),
            "title": hits[i - 1][1].get("title", ""),
            "version": hits[i - 1][1].get("version", ""),
            "page": hits[i - 1][1].get("page_start", "1"),
        }
        for i in indices
    ]
    return clean_text, sources, followups


