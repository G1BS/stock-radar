"""Rank stocks: Screener export (fundamentals) + Yahoo prices (momentum/risk).
python ranker.py data/screener.xlsx [--mode invest|trade] [--prices prices.csv] [--top 10]"""
import argparse, os, datetime as dt
import numpy as np, pandas as pd

# Edit to match the column names in YOUR Screener export
C = dict(symbol="NSE Code", name="Name", mcap="Market Capitalization", roce="Return on capital employed",
         de="Debt to equity", sg="Sales growth 3Years", pg="Profit growth 3Years",
         pe="Price to Earning", pledge="Pledged percentage")
MIN_MCAP, MAX_DE, MAX_PLEDGE = 1000, 1.5, 25
W = {"invest": dict(quality=.30, growth=.25, value=.20, momentum=.15, risk=.10),
     "trade":  dict(quality=.05, growth=.05, value=.00, momentum=.60, risk=.30)}

def load_prices(symbols, path=None):
    if path:
        return pd.read_csv(path, index_col=0, parse_dates=True)
    import yfinance as yf
    df = yf.download([s + ".NS" for s in symbols], period="1y", auto_adjust=True, progress=False)["Close"]
    df.columns = [c.replace(".NS", "") for c in df.columns]
    return df

def pct(s, high_good=True):
    r = s.rank(pct=True) * 100
    return r if high_good else 100 - r

def run(fund, px, mode="invest", top=10):
    f = fund.copy()
    f = f[(f[C["mcap"]] >= MIN_MCAP) & (f[C["de"]] <= MAX_DE) & (f[C["pledge"]].fillna(0) <= MAX_PLEDGE)
          & (f[C["pg"]] > 0) & (f[C["pe"]] > 0)]
    sym = f[C["symbol"]]
    px = px.reindex(columns=sym).dropna(axis=1, thresh=210)
    f = f[f[C["symbol"]].isin(px.columns)].set_index(C["symbol"])
    px = px[f.index]
    f["ret6m"] = (px.iloc[-1] / px.iloc[-127] - 1) * 100
    f["above200"] = (px.iloc[-1] > px.rolling(200).mean().iloc[-1]).astype(int) * 100
    f["vol"] = px.pct_change().std() * np.sqrt(252) * 100
    S = pd.DataFrame(index=f.index)
    S["quality"] = (pct(f[C["roce"]]) + pct(f[C["de"]], False)) / 2
    S["growth"] = (pct(f[C["sg"]]) + pct(f[C["pg"]])) / 2
    S["value"] = pct(f[C["pe"]], False)
    S["momentum"] = (pct(f["ret6m"]) + f["above200"]) / 2
    S["risk"] = (pct(f["vol"], False) + pct(f[C["pledge"]].fillna(0), False)) / 2
    f["score"] = sum(S[k] * w for k, w in W[mode].items())
    def why(r):
        return (f"ROCE {r[C['roce']]:.0f}%, profit CAGR {r[C['pg']]:.0f}%, 6M {r['ret6m']:+.0f}%, "
                f"{'above' if r['above200'] else 'below'} 200DMA")
    def flag(r):
        x = []
        if r[C["pledge"]] > 10: x.append(f"pledge {r[C['pledge']]:.0f}%")
        if r[C["pe"]] > 60: x.append(f"PE {r[C['pe']]:.0f}")
        if r[C["de"]] > 1: x.append(f"D/E {r[C['de']]:.1f}")
        return ", ".join(x) or "none"
    f["why"], f["red_flag"] = f.apply(why, axis=1), f.apply(flag, axis=1)
    return f.sort_values("score", ascending=False).head(top)[[C["name"], "score", "why", "red_flag"]]

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("file")
    ap.add_argument("--mode", default="invest"); ap.add_argument("--prices"); ap.add_argument("--top", type=int, default=10)
    a = ap.parse_args()
    fund = pd.read_csv(a.file) if a.file.endswith(".csv") else pd.read_excel(a.file)
    out = run(fund, load_prices(fund[C["symbol"]].dropna().tolist(), a.prices), a.mode, a.top)
    out["score"] = out["score"].round(0).astype(int)
    os.makedirs("snapshots", exist_ok=True); out.to_csv(f"snapshots/{dt.date.today()}.csv")
    lines = [f"{i}. {s} | {r[C['name']]} | {r['score']} | {r['why']} | flag: {r['red_flag']}"
             for i, (s, r) in enumerate(out.iterrows(), 1)]
    msg = f"📊 Top {a.top} ({a.mode})\n" + "\n".join(lines)
    from alerts import send; send(msg)

if __name__ == "__main__":
    main()
