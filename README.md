# stock-radar
Scans free public sources and alerts only on high-probability, price-moving items for listed stocks (impact 5 of 5, judged by a free LLM).
Mutual-fund and debt notices are dropped. Sources: BSE stock filings, SEBI, RBI, Google News, ET / Mint / Business Standard RSS.
Secrets needed: TELEGRAM_TOKEN, TELEGRAM_CHAT_ID, and a free LLM key (GROQ_API_KEY and/or GEMINI_API_KEY).
Viewer: GitHub Pages (main, root) -> status.html.

## Reliable timer (GitHub's own schedule is delayed by hours)
Use cron-job.org (free) to start the workflow on time:
- URL: https://api.github.com/repos/G1BS/stock-radar/actions/workflows/alerts.yml/dispatches   Method: POST
- Headers: Authorization: Bearer <fine-grained token: this repo only, Actions = Read and write>, Accept: application/vnd.github+json, User-Agent: stock-radar
- Body: {"ref":"main"}   Schedule: every 30 minutes
Personal, non-commercial use only. Do not republish content. NSE and Reddit are not used.
