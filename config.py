# Impact scan settings. No keyword lists: an LLM judges what can move a stock price.
POLL_SECONDS = 3600     # used only with --loop
BATCH = 50              # items judged per LLM call
MAX_BATCHES = 20         # LLM calls per scan (keeps free limits safe)
MIN_IMPACT = 4          # alert only if the LLM scores impact 4 or 5 (scale 1-5)
MAX_ALERTS = 10         # most alerts sent in one scan
# Routine filings that never move prices. Skipped only to save LLM quota (this is a noise cut, not a signal list).
ROUTINE = ["trading window", "newspaper publication", "newspaper advertisement", "loss of share certificate",
           "duplicate share certificate", "certificate under regulation 74", "compliance certificate",
           "statement of investor complaints", "reconciliation of share capital"]
