"""BSE announcements -> keyword match -> instant Telegram alert.
Run once:  python alerts.py        Run forever: python alerts.py --loop
Offline test: python alerts.py --file sample.json   (no network, no state saved)"""
import json, os, re, sys, time, hashlib, urllib.request, urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from config import KEYWORDS, POLL_SECONDS, MAX_PER_RUN

SEEN = "seen.json"
UA = "Mozilla/5.0 (compatible; stock-radar/1.0; personal, non-commercial; +https://github.com/G1BS/stock-radar)"
HDR = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
       "Accept": "application/json, text/plain, */*", "Accept-Language": "en-US,en;q=0.9",
       "Referer": "https://www.bseindia.com/", "Origin": "https://www.bseindia.com"}
ICON = {"+": "🟢", "-": "🔴", "?": "🟡"}
EVENTS = []

def write_status(state, activity, alerts=0, source=""):          # feeds status.html
    try: old = json.load(open("status.json"))
    except Exception: old = {}
    ev = old.get("events", []) + EVENTS; EVENTS.clear()
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    json.dump({"updated": now, "state": state, "activity": activity, "source": source, "polls": old.get("polls", 0) + 1,
               "alerts": old.get("alerts", 0) + alerts, "llm": STAT.get("llm") or {"on": False},
               "events": ev[-10:]}, open("status.json", "w"))

def fetch_bse(pages=3):
    now = datetime.now(); frm = now - timedelta(days=1)
    out = []
    for p in range(1, pages + 1):
        url = ("https://api.bseindia.com/BseIndiaAPI/api/AnnSubCategoryGetData/w?"
               f"pageno={p}&strCat=-1&strPrevDate={frm:%Y%m%d}&strScrip=&strSearch=P"
               f"&strToDate={now:%Y%m%d}&strType=C")
        with urllib.request.urlopen(urllib.request.Request(url, headers=HDR), timeout=30) as r:
            rows = json.load(r).get("Table") or []
        if not rows: break
        out += rows
    return out

# (name, urls, only_for_watchlist). The first one is the main source.
# Feed links below the first are from a public feed directory / unverified. A wrong link shows as FAILED in the viewer.
def _gn(q):   # Google News search feed (India edition). Unofficial; Google allows personal, non-commercial use only.
    return "https://news.google.com/rss/search?q=" + urllib.parse.quote(q) + "&hl=en-IN&gl=IN&ceid=IN:en"

# (name, urls, only_for_watchlist). A name in MERGE reads ALL its urls; others stop at the first url that works.
SOURCES = [
    ("BSE Announcements", ["https://www.bseindia.com/data/xml/announcements.xml",
                           "https://beta.bseindia.com/data/xml/announcements.xml"], False),   # all BSE-listed stocks
    ("SEBI", ["https://www.sebi.gov.in/sebirss.xml"], False),                                 # orders, circulars
    ("Google News", [_gn('"bulk deal" OR "block deal" stock India when:1d'),
                     _gn('("FII" OR "FPI" OR "mutual fund" OR "LIC") ("buys stake" OR "picks up stake" OR "raises stake") when:1d'),
                     _gn('("bags order" OR "wins order" OR "order win") (NSE OR BSE) when:1d')], False),
    ("Newspapers", ["https://economictimes.indiatimes.com/markets/stocks/rssfeeds/2146842.cms",   # ET Stocks
                    "https://www.livemint.com/rss/markets",                                       # Mint Markets
                    "https://www.business-standard.com/rss/markets-106.rss"], False),             # Business Standard (link unverified)
]
MERGE = {"Google News", "Newspapers"}
NOTES = {}

def fetch_rss(name, urls, wl_only):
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
                code = re.search(r"\b\d{6}\b", title)
                got.append({"NEWSID": pre + (g("guid") or g("id") or link or hashlib.md5((title + g("pubDate")).encode()).hexdigest()),
                            "SCRIP_CD": code.group(0) if code else "", "SLONGNAME": title.split(" - ")[0],
                            "HEADLINE": title, "NEWSSUB": desc, "NEWS_DT": g("pubDate") or g("updated"), "LINK": link,
                            "SRC": name, "WL_ONLY": wl_only})
            if got:
                if name not in MERGE: return got
                allout += got
            else:
                fails += 1; last = RuntimeError(f"no items (root={root.tag.split(chr(125))[-1]}, {len(root)} children)")
        except Exception as e:
            fails += 1; last = e
    if allout:
        if fails: NOTES[name] = f"{fails} of {len(urls)} feeds failed ({str(last)[:45]})"
        return allout
    raise last

def fetch_items():                                 # all sources; one failing does not stop the others
    items, info = [], {}
    NOTES.clear()
    for name, urls, wl in SOURCES:
        try:
            got = fetch_rss(name, urls, wl); items += got; info[name] = {"ok": True, "n": len(got)}
            if name in NOTES: info[name]["note"] = NOTES[name]
        except Exception as e:
            info[name] = {"ok": False, "err": str(e)[:70]}
    if not info[SOURCES[0][0]]["ok"]:              # main source failed -> old BSE API as backup
        try:
            got = fetch_bse(); items += got; info["BSE API (backup)"] = {"ok": True, "n": len(got)}
        except Exception as e:
            info["BSE API (backup)"] = {"ok": False, "err": str(e)[:70]}
    if not any(v["ok"] for v in info.values()):
        raise RuntimeError("all sources failed: " + "; ".join(f"{k}: {v['err']}" for k, v in info.items())[:100])
    return items, info

def watchlist():
    if not os.path.exists("watchlist.txt"): return []
    return [l.strip().lower() for l in open("watchlist.txt") if l.strip() and not l.startswith("#")]

def in_watchlist(item, wl):
    name = str(item.get("SLONGNAME", "")).lower(); code = str(item.get("SCRIP_CD", ""))
    return any(w == code or w in name for w in wl)

def match(item, wl):
    text = f"{item.get('HEADLINE','')} {item.get('NEWSSUB','')}".lower()
    hits = [(k, *KEYWORDS[k]) for k in KEYWORDS if k in text]
    if not hits: return None
    if item.get("WL_ONLY") and not in_watchlist(item, wl): return None
    tier = min(h[1] for h in hits)
    if tier == 2 and not in_watchlist(item, wl): return None
    if tier == 1 and wl and not in_watchlist(item, wl): return None
    best = sorted(hits, key=lambda h: h[1])[0]
    return tier, best[2], [h[0] for h in hits]

def llm_enabled():
    return bool(os.getenv("GEMINI_API_KEY") or os.getenv("GROQ_API_KEY") or os.getenv("ANTHROPIC_API_KEY") or os.getenv("LLM_PROVIDER") == "github")

def _post(url, hdr, body):
    hdr = {**hdr, "User-Agent": UA}
    with urllib.request.urlopen(urllib.request.Request(url, json.dumps(body).encode(), hdr), timeout=30) as r:
        raw = r.read().decode("utf-8", "replace")
    try: return json.loads(raw)
    except Exception:                                   # some servers return the answer as plain text
        if raw.strip() and raw.lstrip()[0] not in "<{[": return raw.strip()
        raise RuntimeError("bad reply: " + raw[:70].replace("\n", " "))

def llm_ask(prompt):
    """Tries in order: Gemini (free key) -> Groq (free key) -> GitHub Models (free, no key) -> Claude (paid key). First one that works wins."""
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
                          {"model": os.getenv("GEMINI_MODEL", "gemini-flash-latest"), "max_tokens": 400,
                           "reasoning_effort": "low", "messages": msgs})
            elif who == "Groq":
                d = _post("https://api.groq.com/openai/v1/chat/completions",
                          {"Authorization": "Bearer " + os.environ["GROQ_API_KEY"], "Content-Type": "application/json"},
                          {"model": os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"), "max_tokens": 400, "reasoning_effort": "low", "messages": msgs})
            elif who == "GitHub Models":
                d = _post("https://models.github.ai/inference/chat/completions",
                          {"Authorization": "Bearer " + os.getenv("GITHUB_TOKEN", ""), "Content-Type": "application/json",
                           "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"},
                          {"model": os.getenv("LLM_MODEL", "openai/gpt-4o-mini"), "max_tokens": 120, "messages": msgs})
            else:
                d = _post("https://api.anthropic.com/v1/messages",
                          {"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01", "content-type": "application/json"},
                          {"model": os.getenv("LLM_MODEL", "claude-sonnet-4-6"), "max_tokens": 120, "messages": msgs})
            text = d if isinstance(d, str) else (d["content"][0]["text"] if who == "Claude" else d["choices"][0]["message"]["content"])
            if not (text or "").strip(): raise RuntimeError("empty answer")
            STAT["via"] = who; STAT["errs"] = errs
            return text.strip()
        except Exception as e:
            errs.append(f"{who}: {str(e)[:40]}")
    raise RuntimeError("; ".join(errs) or "no LLM configured")

def llm_note(text):
    STAT["calls"] = STAT.get("calls", 0) + 1
    if not llm_enabled() or STAT["calls"] > 8: return ""       # at most 8 LLM calls per scan (free limits)
    try:
        return "\n🤖 " + llm_ask("Indian stock market item. In ONE line (max 25 words): is it positive, negative or unclear "
                                 "for shareholders, and why? Use only this text, do not invent numbers.\n\n" + text[:3000])
    except Exception:
        return ""

def fmt(item, tier, tone, kws):
    att = item.get("ATTACHMENTNAME")
    link = (f"\n{item['LINK']}" if item.get("LINK") else
            f"\nhttps://www.bseindia.com/xml-data/corpfiling/AttachLive/{att}" if att else "")
    text = f"{item.get('HEADLINE','')} {item.get('NEWSSUB','')}".strip()
    return (f"{ICON[tone]} TIER {tier} | {item.get('SLONGNAME')}{' (' + str(item['SCRIP_CD']) + ')' if item.get('SCRIP_CD') else ''}\n"
            f"Keywords: {', '.join(kws)} · {item.get('SRC', 'BSE')}\n{text[:400]}\n{item.get('NEWS_DT','')}{link}"
            f"{llm_note(text)}")

def send(msg):
    tok, chat = os.getenv("TELEGRAM_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if not (tok and chat):
        print(msg, "\n" + "-" * 40); return
    data = urllib.parse.urlencode({"chat_id": chat, "text": msg[:4000]}).encode()
    urllib.request.urlopen(f"https://api.telegram.org/bot{tok}/sendMessage", data, timeout=30)

STAT = {"new": 0, "gap": False}

def cycle(items, seen, silent=False):
    STAT["calls"] = 0
    wl, n, fresh, tot, new, extra = watchlist(), 0, set(), {}, {}, 0
    for it in items:
        src = it.get("SRC", "")
        if src and f"boot2:{src}" not in seen: fresh.add(src)     # first time seeing a source: stay silent
        nid = hashlib.md5(str(it.get("NEWSID")).encode()).hexdigest()[:10]
        tot[src] = tot.get(src, 0) + 1
        if nid in seen: continue
        seen[nid] = 1; new[src] = new.get(src, 0) + 1
        m = None if (silent or src in fresh) else match(it, wl)
        if m:
            if n >= MAX_PER_RUN: extra += 1; continue
            send(fmt(it, *m)); n += 1
            EVENTS.append({"t": datetime.now().astimezone().isoformat(timespec="seconds"),
                           "text": f"{ICON[m[1]]} Tier {m[0]} alert sent · {m[2][0]} · {src or 'BSE'}"})
    if extra: send(f"⚠️ {extra} more matches not sent (limit {MAX_PER_RUN} per scan). Tune keywords in config.py.")
    seen.update({f"boot2:{x}": 1 for x in fresh})
    main_src = SOURCES[0][0]
    STAT["new"] = sum(new.values())
    STAT["gap"] = (not silent and main_src not in fresh and tot.get(main_src, 0) >= 50
                   and new.get(main_src, 0) >= 0.9 * tot[main_src])   # feed shows only latest ~70: we may have missed items
    return n

def main():
    if "--file" in sys.argv:                      # offline test
        items = json.load(open(sys.argv[sys.argv.index("--file") + 1]))
        print(cycle(items, {}), "alerts"); return
    first = not os.path.exists(SEEN)
    seen = dict.fromkeys(json.load(open(SEEN))) if not first else {}
    while True:
        try:
            items, info = fetch_items(); n = cycle(items, seen, silent=first); first = False
            keep = [k for k in seen if k.startswith("boot2:")] + [k for k in seen if not k.startswith("boot2:")][-3000:]
            json.dump(keep, open(SEEN, "w"))
            if llm_enabled():                                         # self-test: tells the viewer if the LLM works
                try: llm_ask("Reply with the single word OK."); STAT["llm"] = {"on": True, "ok": True, "via": STAT.get("via"),
                                           "note": "; ".join(STAT.get("errs", []) + ([] if os.getenv("GROQ_API_KEY") else ["Groq key not found"]))}
                except Exception as e: STAT["llm"] = {"on": True, "ok": False, "err": str(e)[:80]}
            warn = " · WARNING: possible missed items, scan more often" if STAT["gap"] else ""
            write_status("live", f"{len(items)} items · {STAT['new']} new · {n} alerts{warn}", n, info)
            print(f"{datetime.now():%H:%M:%S} checked {len(items)} items | " + ", ".join(f"{k}: {v['n'] if v['ok'] else 'FAILED'}" for k, v in info.items()) + f" | {STAT['new']} new | {n} alerts" + (" | WARNING: possible missed items" if STAT["gap"] else ""))
        except Exception as e:
            print("fetch failed:", e); write_status("error", f"Fetch failed: {str(e)[:120]}")
        if "--loop" not in sys.argv: break
        time.sleep(POLL_SECONDS)

if __name__ == "__main__":
    main()
