"""BSE announcements -> keyword match -> instant Telegram alert.
Run once:  python alerts.py        Run forever: python alerts.py --loop
Offline test: python alerts.py --file sample.json   (no network, no state saved)"""
import json, os, re, sys, time, hashlib, urllib.request, urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from config import KEYWORDS, POLL_SECONDS

SEEN = "seen.json"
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
               "alerts": old.get("alerts", 0) + alerts, "llm": bool(os.getenv("ANTHROPIC_API_KEY")),
               "events": ev[-30:]}, open("status.json", "w"))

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

RSS_URLS = ["https://www.bseindia.com/data/xml/announcements.xml",
            "https://beta.bseindia.com/data/xml/announcements.xml"]

def fetch_rss():                                   # main source: BSE RSS feed
    last = None
    for u in RSS_URLS:
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers=HDR), timeout=30) as r:
                root = ET.fromstring(r.read())
            out = []
            for it in root.iter("item"):
                g = lambda k: (it.findtext(k) or "").strip()
                title, link = g("title"), g("link")
                desc = re.sub(r"<[^>]+>", " ", g("description"))
                code = re.search(r"\b\d{6}\b", title)
                out.append({"NEWSID": g("guid") or link or hashlib.md5((title + g("pubDate")).encode()).hexdigest(),
                            "SCRIP_CD": code.group(0) if code else "", "SLONGNAME": title.split(" - ")[0],
                            "HEADLINE": title, "NEWSSUB": desc, "NEWS_DT": g("pubDate"), "LINK": link})
            if out: return out
            last = RuntimeError("empty RSS feed")
        except Exception as e:
            last = e
    raise last

def fetch_items():                                 # RSS first, old BSE API as backup
    try: return fetch_rss(), "BSE RSS"
    except Exception as e: print("RSS failed, trying backup:", e)
    return fetch_bse(), "BSE API (backup)"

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
    tier = min(h[1] for h in hits)
    if tier == 2 and not in_watchlist(item, wl): return None
    if tier == 1 and wl and not in_watchlist(item, wl): return None
    best = sorted(hits, key=lambda h: h[1])[0]
    return tier, best[2], [h[0] for h in hits]

def llm_note(text):
    key = os.getenv("ANTHROPIC_API_KEY")
    if not key: return ""
    body = json.dumps({"model": os.getenv("LLM_MODEL", "claude-sonnet-4-6"), "max_tokens": 120,
        "messages": [{"role": "user", "content":
        "Indian stock exchange filing. In ONE line (max 25 words): is it positive, negative or unclear "
        "for shareholders, and why? Use only this text, do not invent numbers.\n\n" + text[:3000]}]}).encode()
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", body, {
        "x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return "\n🤖 " + json.load(r)["content"][0]["text"].strip()
    except Exception:
        return ""

def fmt(item, tier, tone, kws):
    att = item.get("ATTACHMENTNAME")
    link = (f"\n{item['LINK']}" if item.get("LINK") else
            f"\nhttps://www.bseindia.com/xml-data/corpfiling/AttachLive/{att}" if att else "")
    text = f"{item.get('HEADLINE','')} {item.get('NEWSSUB','')}".strip()
    return (f"{ICON[tone]} TIER {tier} | {item.get('SLONGNAME')} ({item.get('SCRIP_CD')})\n"
            f"Keywords: {', '.join(kws)}\n{text[:400]}\n{item.get('NEWS_DT','')}{link}"
            f"{llm_note(text)}")

def send(msg):
    tok, chat = os.getenv("TELEGRAM_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if not (tok and chat):
        print(msg, "\n" + "-" * 40); return
    data = urllib.parse.urlencode({"chat_id": chat, "text": msg[:4000]}).encode()
    urllib.request.urlopen(f"https://api.telegram.org/bot{tok}/sendMessage", data, timeout=30)

def cycle(items, seen, silent=False):
    wl, n = watchlist(), 0
    for it in items:
        nid = str(it.get("NEWSID"))
        if nid in seen: continue
        seen.add(nid)
        m = None if silent else match(it, wl)
        if m:
            send(fmt(it, *m)); n += 1
            EVENTS.append({"t": datetime.now().astimezone().isoformat(timespec="seconds"),
                           "text": f"{ICON[m[1]]} {it.get('SLONGNAME')}: {', '.join(m[2][:2])}"})
    return n

def main():
    if "--file" in sys.argv:                      # offline test
        items = json.load(open(sys.argv[sys.argv.index("--file") + 1]))
        print(cycle(items, set()), "alerts"); return
    first = not os.path.exists(SEEN)
    seen = set(json.load(open(SEEN))) if not first else set()
    while True:
        try:
            items, src = fetch_items(); n = cycle(items, seen, silent=first); first = False
            json.dump(sorted(seen)[-5000:], open(SEEN, "w"))
            write_status("live", f"Scanned {len(items)} filings · {n} alerts", n, src)
            print(f"{datetime.now():%H:%M:%S} checked {len(items)} filings via {src} · {n} alerts")
        except Exception as e:
            print("fetch failed:", e); write_status("error", f"Fetch failed: {str(e)[:120]}")
        if "--loop" not in sys.argv: break
        time.sleep(POLL_SECONDS)

if __name__ == "__main__":
    main()
