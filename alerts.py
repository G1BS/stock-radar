"""Impact scan: free public sources -> an LLM keeps only items likely to move a stock price -> Telegram.
Run once: python alerts.py      Run forever: python alerts.py --loop"""
import json, os, re, sys, time, hashlib, urllib.request, urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from config import POLL_SECONDS, BATCH, MAX_BATCHES, MIN_IMPACT, MAX_ALERTS, ROUTINE

SEEN, STATUS = "seen.json", "status.json"
UA = "Mozilla/5.0 (compatible; stock-radar/1.0; personal, non-commercial; +https://github.com/G1BS/stock-radar)"
ICON = {"up": "🟢", "down": "🔴", "mixed": "🟡"}
STAT, EVENTS, NOTES = {}, [], {}
KIND = {"BSE Announcements": "Company filing", "SEBI": "Regulator", "RBI": "Macro/RBI",
        "Google News": "News", "Newspapers": "News"}

def _gn(q):   # Google News search feed (India). Unofficial; Google allows personal, non-commercial use only.
    return "https://news.google.com/rss/search?q=" + urllib.parse.quote(q) + "&hl=en-IN&gl=IN&ceid=IN:en"

# (name, urls). First = main source. Names in MERGE read ALL urls; others stop at the first url that works.
SOURCES = [
    ("BSE Announcements", ["https://www.bseindia.com/data/xml/announcements.xml",
                           "https://beta.bseindia.com/data/xml/announcements.xml"]),
    ("SEBI", ["https://www.sebi.gov.in/sebirss.xml"]),
    ("RBI", ["https://rbi.org.in/pressreleases_rss.xml", "https://rbi.org.in/notifications_rss.xml"]),
    ("Google News", [_gn('("target price" OR "initiates coverage" OR "upgrades" OR "downgrades") (NSE OR BSE) when:1d'),
                     _gn('"bulk deal" OR "block deal" stock India when:1d'),
                     _gn('("FII" OR "FPI" OR "mutual fund" OR "LIC") ("buys stake" OR "picks up stake" OR "raises stake") when:1d'),
                     _gn('("bags order" OR "wins order" OR "order win") (NSE OR BSE) when:1d')]),
    ("Newspapers", ["https://economictimes.indiatimes.com/markets/stocks/rssfeeds/2146842.cms",
                    "https://www.livemint.com/rss/markets",
                    "https://www.business-standard.com/rss/markets-106.rss"]),
]
MERGE = {"Google News", "Newspapers", "RBI"}

def fetch_rss(name, urls):
    last, pre, allout, fails = None, "" if name == SOURCES[0][0] else name + "|", [], 0
    for u in urls:
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA}), timeout=30) as r:
                root = ET.fromstring(r.read())
            got = []
            for it in (e for e in root.iter() if e.tag.split("}")[-1] in ("item", "entry")):   # RSS or Atom
                def g(k, it=it):
                    for c in it:
                        if c.tag.split("}")[-1] == k: return (c.text or c.get("href") or "").strip()
                    return ""
                title, link = g("title"), g("link")
                desc = re.sub(r"<[^>]+>", " ", g("description") or g("summary") or g("content"))
                got.append({"id": pre + (g("guid") or g("id") or link or hashlib.md5((title + g("pubDate")).encode()).hexdigest()),
                            "src": name, "title": title, "desc": re.sub(r"\s+", " ", desc).strip(), "link": link})
            if got:
                if name not in MERGE: return got
                allout += got
            else:
                fails += 1; last = RuntimeError(f"no items (root={root.tag.split(chr(125))[-1]})")
        except Exception as e:
            fails += 1; last = e
    if allout:
        if fails: NOTES[name] = f"{fails} of {len(urls)} feeds failed ({str(last)[:45]})"
        return allout
    raise last

def fetch_items():                                 # one failing source does not stop the others
    items, info = [], {}
    NOTES.clear()
    for name, urls in SOURCES:
        try:
            got = fetch_rss(name, urls); items += got; info[name] = {"ok": True, "n": len(got)}
            if name in NOTES: info[name]["note"] = NOTES[name]
        except Exception as e:
            info[name] = {"ok": False, "err": str(e)[:70]}
    if not any(v["ok"] for v in info.values()):
        raise RuntimeError("all sources failed: " + "; ".join(f"{k}: {v['err']}" for k, v in info.items())[:100])
    return items, info

# ---------- LLM (free): Gemini -> Groq -> GitHub Models -> Claude (paid, optional). First that works wins ----------
def llm_enabled():
    return bool(os.getenv("GEMINI_API_KEY") or os.getenv("GROQ_API_KEY") or os.getenv("ANTHROPIC_API_KEY")
                or os.getenv("LLM_PROVIDER") == "github")

def _post(url, hdr, body):
    hdr = {**hdr, "User-Agent": UA}
    with urllib.request.urlopen(urllib.request.Request(url, json.dumps(body).encode(), hdr), timeout=60) as r:
        raw = r.read().decode("utf-8", "replace")
    try: return json.loads(raw)
    except Exception:                                   # some servers return the answer as plain text
        if raw.strip() and raw.lstrip()[0] not in "<{[": return raw.strip()
        raise RuntimeError("bad reply: " + raw[:70].replace("\n", " "))

def llm_ask(prompt, max_tokens=1200):
    msgs, errs, tries = [{"role": "user", "content": prompt}], [], []
    if os.getenv("GEMINI_API_KEY"): tries.append("Gemini")
    if os.getenv("GROQ_API_KEY"): tries.append("Groq")
    if os.getenv("LLM_PROVIDER") == "github": tries.append("GitHub Models")
    if os.getenv("ANTHROPIC_API_KEY"): tries.append("Claude")
    for who in tries:
        try:
            if who == "Gemini":
                d = _post("https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
                          {"Authorization": "Bearer " + os.environ["GEMINI_API_KEY"], "Content-Type": "application/json"},
                          {"model": os.getenv("GEMINI_MODEL", "gemini-flash-latest"), "max_tokens": max_tokens,
                           "reasoning_effort": "low", "messages": msgs})
            elif who == "Groq":
                d = _post("https://api.groq.com/openai/v1/chat/completions",
                          {"Authorization": "Bearer " + os.environ["GROQ_API_KEY"], "Content-Type": "application/json"},
                          {"model": os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"), "max_tokens": max_tokens,
                           "reasoning_effort": "low", "messages": msgs})
            elif who == "GitHub Models":
                d = _post("https://models.github.ai/inference/chat/completions",
                          {"Authorization": "Bearer " + os.getenv("GITHUB_TOKEN", ""), "Content-Type": "application/json",
                           "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"},
                          {"model": os.getenv("LLM_MODEL", "openai/gpt-4o-mini"), "max_tokens": max_tokens, "messages": msgs})
            else:
                d = _post("https://api.anthropic.com/v1/messages",
                          {"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01", "content-type": "application/json"},
                          {"model": os.getenv("LLM_MODEL", "claude-sonnet-4-6"), "max_tokens": max_tokens, "messages": msgs})
            text = d if isinstance(d, str) else (d["content"][0]["text"] if who == "Claude" else d["choices"][0]["message"]["content"])
            if not (text or "").strip(): raise RuntimeError("empty answer")
            STAT["via"] = who; STAT["errs"] = errs
            return text.strip()
        except Exception as e:
            errs.append(f"{who}: {str(e)[:40]}")
    raise RuntimeError("; ".join(errs) or "no LLM configured")

PROMPT = ("You are a cautious Indian stock-market analyst. Below are numbered items from company filings, regulators, "
          "RBI and news. Pick ONLY items likely to move the share price of a specific listed company (or a clearly named "
          "sector) within days, for example: a large order or contract relative to company size, a big institutional stake "
          "change or deal, a results surprise, M&A, regulatory action, auditor or fraud issues, a rating change, a major "
          "RBI or SEBI decision hitting named sectors. Ignore routine compliance, opinion pieces, market wrap-ups, "
          "price-move recaps, generic tips, and repeats of the same event. "
          'Return ONLY a JSON array, no other text: [{"i":<item number>,"company":"<name>","direction":"up|down|mixed",'
          '"impact":<1-5>,"why":"<max 20 words, only from the text>"}]. Include only impact >= 4. '
          "Never invent numbers or facts. If nothing qualifies return [].\n\n")

def triage(chunk):
    lines = [f"{n}. [{KIND.get(it['src'], 'News')}] {it['title'][:170]} | {it['desc'][:110]}" for n, it in enumerate(chunk, 1)]
    txt = llm_ask(PROMPT + "\n".join(lines))
    a, b = txt.find("["), txt.rfind("]")
    if a < 0 or b <= a: raise RuntimeError("no JSON in reply: " + txt[:50].replace("\n", " "))
    return json.loads(txt[a:b + 1])

# ---------- output ----------
def send(msg):
    tok, chat = os.getenv("TELEGRAM_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if not (tok and chat):
        print(msg, "\n" + "-" * 40); return True
    data = urllib.parse.urlencode({"chat_id": chat, "text": msg[:4000]}).encode()
    err = None
    for _ in range(2):                                   # one retry; a failed send never stops the scan
        try:
            urllib.request.urlopen(f"https://api.telegram.org/bot{tok}/sendMessage", data, timeout=30); return True
        except Exception as e:
            err = e; time.sleep(2)
    print("telegram failed:", err); STAT["tg_fail"] = STAT.get("tg_fail", 0) + 1
    return False

def write_status(state, activity, alerts, source):
    try: old = json.load(open(STATUS))
    except Exception: old = {}
    ev = old.get("events", []) + EVENTS; EVENTS.clear()
    llm = STAT.get("llm") or old.get("llm") or {"on": llm_enabled()}
    if not llm_enabled(): llm = {"on": False}
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    json.dump({"updated": now, "state": state, "activity": activity, "polls": old.get("polls", 0) + 1,
               "alerts": old.get("alerts", 0) + alerts, "llm": llm, "tg_fail": STAT.get("tg_fail", 0),
               "left": STAT.get("left", 0), "codepct": STAT.get("codepct"), "cats": STAT.get("cats"), "sample": STAT.get("sample"), "bse_total": STAT.get("bse_total"), "track": STAT.get("track") or old.get("track"), "source": source, "events": ev[-10:]}, open(STATUS, "w"))

def hid(it): return hashlib.md5(str(it["id"]).encode()).hexdigest()[:10]

def scan(items, seen, silent=False):
    STAT["left"] = 0
    fresh = {s for s in {it["src"] for it in items} if f"boot2:{s}" not in seen}
    new, main = [], SOURCES[0][0]
    unseen_main = total_main = code_main = 0
    cats = {}
    for it in items:
        h = hid(it)
        if it["src"] == main:
            total_main += 1; code_main += bool(re.search(r"\b\d{6}\b", it["title"]))
        if h in seen: continue
        if it["src"] == main:
            unseen_main += 1
            c = re.sub(r"[0-9]+", "#", it["title"].split(" - ")[-1].lower()).strip()[:60]; cats[c] = cats.get(c, 0) + 1
        text = (it["title"] + " " + it["desc"]).lower()
        if silent or it["src"] in fresh or any(w in text for w in ROUTINE):
            seen[h] = 1; continue                       # first sight of a source, or routine filing: never alerts
        new.append((h, it))
    bse = [it for it in items if it["src"] == main]                 # TEMP diagnostic: a few examples to learn the format
    STAT["sample"] = [[b["title"][:110], b["desc"][:90], b["link"][:70]] for b in bse[::max(1, len(bse) // 12)][:12]]
    STAT["cats"] = sorted(cats.items(), key=lambda x: -x[1])[:40]
    STAT["new"] = len(new); STAT["codepct"] = round(100 * code_main / total_main) if total_main else None; STAT["bse_total"] = total_main
    STAT["gap"] = (not silent and main not in fresh and total_main >= 50 and unseen_main >= 0.9 * total_main)
    today, yday = datetime.now().strftime("%Y%m%d"), (datetime.now() - timedelta(days=1)).strftime("%Y%m%d")
    sent = extra = done = 0
    for b in range(MAX_BATCHES):
        chunk = new[b * BATCH:(b + 1) * BATCH]
        if not chunk: break
        try: picks = triage([it for _, it in chunk])
        except Exception as e:
            STAT["llm"] = {"on": True, "ok": False, "err": str(e)[:90]}; break
        STAT["llm"] = {"on": True, "ok": True, "via": STAT.get("via"), "note": "; ".join(STAT.get("errs", []))}
        for h, _ in chunk: seen[h] = 1
        done += len(chunk)
        good = []
        for p in picks if isinstance(picks, list) else []:
            try: i, imp = int(p["i"]) - 1, int(p["impact"])
            except Exception: continue
            if 0 <= i < len(chunk) and imp >= MIN_IMPACT: good.append((imp, chunk[i][1], p))
        for imp, it, p in sorted(good, key=lambda x: -x[0]):
            d = str(p.get("direction", "mixed")).lower(); d = d if d in ICON else "mixed"
            co = str(p.get("company", "?"))[:60]
            key = hashlib.md5((co.lower() + d).encode()).hexdigest()[:8]
            if f"al:{key}:{today}" in seen or f"al:{key}:{yday}" in seen: continue      # same company+direction already alerted
            if sent >= MAX_ALERTS: extra += 1; continue
            link = f"\n{it['link']}" if it["link"] else ""
            if send(f"{ICON[d]} IMPACT {imp}/5 · {d.upper()} · {co}\n{str(p.get('why', ''))[:200]}\n"
                    f"{it['src']}: {it['title'][:140]}{link}"):
                sent += 1; seen[f"al:{key}:{today}"] = 1; ALERTS.append({"it": it, "co": co, "dir": d, "imp": imp})
                EVENTS.append({"t": datetime.now().astimezone().isoformat(timespec="seconds"),
                               "text": f"{ICON[d]} Impact {imp}/5 alert sent · {it['src']}"})
    STAT["left"] = len(new) - done
    if extra: send(f"⚠️ {extra} more high-impact items not sent (limit {MAX_ALERTS} per scan).")
    seen.update({f"boot2:{x}": 1 for x in fresh})
    return sent

# ---------- price check: did the stock move the way the alert said? (1 and 5 trading days, vs Nifty) ----------
TRACK, ALERTS = "track.json", []

def yget(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=30) as r:
        return json.load(r)

def closes(sym, rng="6mo"):
    res = yget("https://query1.finance.yahoo.com/v8/finance/chart/" + urllib.parse.quote(sym) + f"?range={rng}&interval=1d")["chart"]["result"][0]
    off, cl = res["meta"].get("gmtoffset", 19800), res["indicators"]["quote"][0]["close"]
    return [(datetime.fromtimestamp(t + off, timezone.utc).strftime("%Y-%m-%d"), c) for t, c in zip(res["timestamp"], cl) if c is not None]

def resolve(it, company):
    """BSE code in the filing title -> Yahoo symbol (checked against the company name). Else look the name up on Yahoo."""
    w = re.sub(r"[^a-z0-9 ]", "", company.lower()).split(); key = w[0] if w else ""
    m = re.search(r"\b\d{6}\b", it["title"])
    if m and it["src"] == "BSE Announcements":
        try:
            meta = yget("https://query1.finance.yahoo.com/v8/finance/chart/" + m.group(0) + ".BO?range=5d&interval=1d")["chart"]["result"][0]["meta"]
            if key and key in (meta.get("longName") or meta.get("shortName") or "").lower(): return m.group(0) + ".BO", "code"
        except Exception: pass
    try:
        qs = yget("https://query1.finance.yahoo.com/v1/finance/search?q=" + urllib.parse.quote(company) + "&quotesCount=6&newsCount=0")["quotes"]
    except Exception: return None, "none"
    for x in qs:
        s, nm = x.get("symbol", ""), (x.get("shortname") or x.get("longname") or "").lower()
        if s.endswith((".NS", ".BO")) and key and key in nm: return s, "name"
    return None, "none"

def track_run():
    try: recs = json.load(open(TRACK))
    except Exception: recs = []
    st = {"yahoo": "ok"}
    day = (datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)).strftime("%Y-%m-%d")
    try:
        for a in ALERTS:
            sym, via = resolve(a["it"], a["co"])
            recs.append({"d": day, "sym": sym, "via": via, "dir": a["dir"], "imp": a["imp"],
                         "src": "BSE" if a["it"]["src"] == "BSE Announcements" else "News"})
        bench, cache = dict(closes("^NSEI")), {}
        errs = 0
        for r in [r for r in recs if r["sym"] and r.get("x5") is None and r.get("bad", 0) < 3][:40]:
            try:
                if r["sym"] not in cache: cache[r["sym"]] = closes(r["sym"]); time.sleep(0.5)
                cl = cache[r["sym"]]
                idx = [n for n, (d, _) in enumerate(cl) if d <= r["d"]]
                if not idx: continue
                i = idx[-1]; p0 = cl[i][1]
                for k in (1, 5):
                    if r.get(f"x{k}") is None and len(cl) > i + k:
                        b0, bk = bench.get(cl[i][0]), bench.get(cl[i + k][0])
                        if b0 and bk: r[f"x{k}"] = round((cl[i + k][1] / p0 - 1) - (bk / b0 - 1), 4)
            except Exception as e:                    # one bad symbol must not stop the others
                r["bad"] = r.get("bad", 0) + 1; errs += 1
        if errs: st["yahoo"] = f"{errs} symbols failed"
    except Exception as e:
        st["yahoo"] = str(e)[:60]
    ALERTS.clear()
    recs = recs[-500:]
    json.dump(recs, open(TRACK, "w"))
    st.update({"n": len(recs), "unresolved": sum(1 for r in recs if not r["sym"])})
    for k in (1, 5):
        xs = [(r["dir"], r[f"x{k}"]) for r in recs if r.get(f"x{k}") is not None and r["dir"] in ("up", "down")]
        ok = [(x > 0) if d == "up" else (x < 0) for d, x in xs]
        st[f"h{k}"] = {"n": len(xs), "hit": round(100 * sum(ok) / len(ok)) if ok else None,
                       "avg": round(100 * sum(x if d == "up" else -x for d, x in xs) / len(xs), 2) if xs else None}
    STAT["track"] = st

def main():
    first = not os.path.exists(SEEN)
    seen = dict.fromkeys(json.load(open(SEEN))) if not first else {}
    while True:
        STAT.clear()
        try:
            if not llm_enabled(): raise RuntimeError("No LLM connected (add GEMINI_API_KEY or GROQ_API_KEY)")
            try: prev_llm = json.load(open(STATUS)).get("llm", {})
            except Exception: prev_llm = {}
            items, info = fetch_items(); n = scan(items, seen, silent=first); first = False
            keep = [k for k in seen if k.startswith(("boot2:", "al:"))] + [k for k in seen if not k.startswith(("boot2:", "al:"))][-3000:]
            json.dump(keep, open(SEEN, "w"))
            try: track_run()
            except Exception as e: STAT["track"] = {"yahoo": "tracker error: " + str(e)[:50]}
            llm = STAT.get("llm", {})
            if llm.get("ok") is False and prev_llm.get("ok") is not False:
                send("⚠️ Impact scan: no LLM is answering, new items wait for the next scan. " + str(llm.get("err", ""))[:150])
            warn = " · WARNING: possible missed items, scan more often" if STAT.get("gap") else ""
            write_status("live", f"{len(items)} items · {STAT.get('new', 0)} to judge · {n} alerts{warn}", n, info)
            print(f"{datetime.now():%H:%M:%S} {len(items)} items | " + ", ".join(f"{k}: {v['n'] if v['ok'] else 'FAILED'}" for k, v in info.items())
                  + f" | {STAT.get('new', 0)} judged | {n} alerts | LLM: {STAT.get('via', 'none')}" + warn)
        except Exception as e:
            print("scan failed:", e); write_status("error", f"Scan failed: {str(e)[:120]}", 0, {})
        if "--loop" not in sys.argv: break
        time.sleep(POLL_SECONDS)

if __name__ == "__main__":
    main()
