# stock-radar
1. Create a Telegram bot (@BotFather) -> token. Send it a message, get your chat id.
2. GitHub repo -> Settings -> Secrets: TELEGRAM_TOKEN, TELEGRAM_CHAT_ID, (optional) ANTHROPIC_API_KEY.
3. Put your Screener export at data/screener.xlsx. Fix column names at top of ranker.py.
4. Edit watchlist.txt and config.py keywords. Push. Both workflows run on schedule.
Always-on (true real time): `python alerts.py --loop` on a laptop/VPS in India.
Offline test: `python alerts.py --file sample.json`

Live viewer: enable GitHub Pages (Settings -> Pages -> main branch, root). Open https://<username>.github.io/<repo>/status.html on phone or PC. It reads status.json, written by alerts.py.

Telegram test: python alerts.py --file sample.json  (sends 2 sample alerts to your Telegram)

Sources: BSE announcements (main), BSE insider trading / board meetings / corporate actions (alerts only for stocks in watchlist.txt), SEBI. Edit SOURCES in alerts.py.

Compliance notes: personal, non-commercial use only. Do not republish BSE/SEBI/Yahoo content. NSE website is NOT accessed (its terms forbid automated collection).
Ranker needs no files: it reads universe.txt and Yahoo data. Alerts run every 3 hours (BSE RSS shows only the latest ~70 items: watch the WARNING line).

PIB: set USE_PIB=1 to add it (home PC only, GitHub is blocked). LLM: add secret ANTHROPIC_API_KEY.

Free LLM: workflow uses GitHub Models (LLM_PROVIDER=github, permission models: read). News: Google News + ET/Mint/Business Standard RSS, personal use only.
