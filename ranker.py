"""Daily ranker, no manual files. universe.txt -> Yahoo prices + fundamentals -> score -> top 10 on Telegram.
python ranker.py [--mode invest|trade] [--top 10]     Offline test: --prices px.csv --fund fund.csv"""
import argparse, glob, os, time, datetime as dt
import numpy as np, pandas as pd

MIN_TRADED = 5e7          # liquidity filter: median daily traded value, Rs (5 crore)
KEEP_SNAPSHOTS = 30       # days of top-10 history kept in the repo
W = {"invest": dict(quality=.30, growth=.25, value=.20, momentum=.15, risk=.10),
     "trade":  dict(quality=.05, growth=.05, value=.00, momentum=.60, risk=.30)}

def universe():
    return [l.strip().upper() for l in open("universe.txt") if l.strip() and not l.startswith("#")]

def load_prices(symbols):
    import yfinance as yf
    close, vol = [], []
    for i in range(0, len(symbols), 50):                       # small batches, polite to Yahoo
        d = yf.download([s + ".NS" for s in symbols[i:i + 50]], period="1y", auto_adjust=True, progress=False)
        if d.empty: continue
        close.append(d["Close"]); vol.append(d["Volume"]); time.sleep(2)
    if not close: raise RuntimeError("Yahoo returned no price data (blocked or rate-limited)")
    c, v = pd.concat(close, axis=1), pd.concat(vol, axis=1)
    c.columns = [x.replace(".NS", "") for x in c.columns]; v.columns = c.columns
    keep = c.dropna(axis=1, thresh=210).columns
    return c[keep], v[keep]

def load_fund(symbols):
    import yfinance as yf
    rows = {}
    for s in symbols:
        try:
            i = yf.Ticker(s + ".NS").info
            rows[s] = dict(name=i.get("shortName", s), roe=i.get("returnOnEquity"), de=i.get("debtToEquity"),
                           eg=i.get("earningsGrowth"), rg=i.get("revenueGrowth"), pe=i.get("trailingPE"))
        except Exception:
            pass
        time.sleep(0.5)
    df = pd.DataFrame.from_dict(rows, orient="index")
    for k in ["roe", "de", "eg", "rg", "pe"]:
        df[k] = pd.to_numeric(df[k], errors="coerce")
    return df

def pct(s, high_good=True):
    r = s.rank(pct=True) * 100
    return (r if high_good else 100 - r).fillna(50)           # missing data = neutral

def score(px, vol, fund, mode="invest", top=10):
    f = fund.reindex(px.columns).copy()
    f["ret6m"] = (px.iloc[-1] / px.iloc[-127] - 1) * 100
    f["above"] = (px.iloc[-1] > px.rolling(200).mean().iloc[-1]).astype(int) * 100
    f["vol"] = px.pct_change().std() * np.sqrt(252) * 100
    if vol is not None:
        f = f[(px * vol).median() >= MIN_TRADED]
    if mode == "invest":
        f = f[(f.pe > 0) & (f.roe > 0) & (f[["roe", "de", "eg", "rg", "pe"]].notna().sum(axis=1) >= 3)]
    S = pd.DataFrame(index=f.index)
    S["quality"] = (pct(f.roe) + pct(f.de, False)) / 2
    S["growth"] = (pct(f.eg) + pct(f.rg)) / 2
    S["value"] = pct(f.pe, False)
    S["momentum"] = (pct(f.ret6m) + f.above) / 2
    S["risk"] = pct(f.vol, False)
    f["miss"] = f[["roe", "de", "eg", "rg", "pe"]].isna().sum(axis=1)
    f["score"] = sum(S[k] * w for k, w in W[mode].items())
    f["why"] = [f"ROE {r.roe * 100:.0f}%, earnings growth {r.eg * 100:+.0f}%, 6M {r.ret6m:+.0f}%, "
                f"{'above' if r.above else 'below'} 200DMA" if pd.notna(r.roe) and pd.notna(r.eg)
                else f"6M {r.ret6m:+.0f}%, {'above' if r.above else 'below'} 200DMA" for r in f.itertuples()]
    f["flag"] = [", ".join(x for x in [f"D/E {r.de / 100:.1f}" if pd.notna(r.de) and r.de > 100 else "",
                 f"PE {r.pe:.0f}" if pd.notna(r.pe) and r.pe > 60 else "",
                 "limited data" if r.miss >= 2 else ""] if x) or "none"
                 for r in f.itertuples()]
    return f.sort_values("score", ascending=False).head(top)

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--mode", default="invest"); ap.add_argument("--top", type=int, default=10)
    ap.add_argument("--prices"); ap.add_argument("--fund"); a = ap.parse_args()
    if a.prices:
        px, vol, fund = pd.read_csv(a.prices, index_col=0, parse_dates=True), None, pd.read_csv(a.fund, index_col=0)
    else:
        syms = universe(); px, vol = load_prices(syms)
        # momentum first, so we ask Yahoo for fundamentals of the best 40 only
        mom = (px.iloc[-1] / px.iloc[-127] - 1).sort_values(ascending=False).head(40).index.tolist()
        fund = load_fund(mom); px, vol = px[mom], vol[mom]
    out = score(px, vol, fund, a.mode, a.top)
    os.makedirs("snapshots", exist_ok=True)
    out[["score"]].round(0).astype(int).to_csv(f"snapshots/{dt.date.today()}.csv")   # symbol + score only
    for old in sorted(glob.glob("snapshots/*.csv"))[:-KEEP_SNAPSHOTS]: os.remove(old)
    lines = [f"{i}. {s} | {r['name']} | {r.score:.0f} | {r.why} | flag: {r.flag}" for i, (s, r) in enumerate(out.iterrows(), 1)]
    from alerts import send
    send(f"📊 Top {a.top} ({a.mode}) · Yahoo data, latest-quarter growth\n" + "\n".join(lines) if lines else "📊 Ranker: no stock passed the filters")

if __name__ == "__main__":
    try:
        main()
    except Exception as e:                      # tell Telegram why, so it never fails silently
        from alerts import send
        send(f"⚠️ Ranker failed: {str(e)[:200]}"); raise
