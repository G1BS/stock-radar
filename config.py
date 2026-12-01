# Impact scan settings. No keyword lists: an LLM judges what can move a stock price.
POLL_SECONDS = 3600     # used only with --loop
BATCH = 50              # items judged per LLM call
MAX_BATCHES = 8         # LLM calls per scan (keeps free limits safe)
MIN_IMPACT = 5          # alert only on impact 5 (scale 1-5): high-probability setups only
MAX_ALERTS = 5         # most alerts sent in one scan
# Routine filings that never move prices. Skipped only to save LLM quota (this is a noise cut, not a signal list).
ROUTINE = ["trading window", "newspaper publication", "newspaper advertisement", "loss of share certificate",
           "duplicate share certificate", "certificate under regulation 74", "compliance certificate",
           "statement of investor complaints", "reconciliation of share capital",
           "non-convertible", "debenture", "nav as on", "idcw"]
