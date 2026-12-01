# stock-radar
Scans free, public sources and alerts only on items an LLM judges likely to move a stock price (impact 4-5 of 5).
Sources: BSE company filings (all stocks), SEBI, RBI, Google News (incl. analyst calls), ET / Mint / Business Standard RSS.
Setup: repo secrets TELEGRAM_TOKEN, TELEGRAM_CHAT_ID, and at least one free LLM key: GEMINI_API_KEY or GROQ_API_KEY.
(GitHub Models works as a no-key backup.) Viewer: enable GitHub Pages (main, root) and open status.html.
Personal, non-commercial use only. Do not republish the content. NSE website is not accessed. Social media/forums: no free legal source found.
Always-on at home: python alerts.py --loop
