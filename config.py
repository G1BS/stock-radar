# keyword -> (tier, tone).  tier 1 = alert for any stock, tier 2 = alert only for watchlist stocks
# tone: "+" good, "-" bad, "?" unclear.  Edit freely.
KEYWORDS = {
    # tier 1: serious
    "resignation of statutory auditor": (1, "-"), "auditor resign": (1, "-"),
    "fraud": (1, "-"), "forensic audit": (1, "-"), "default": (1, "-"),
    "sebi order": (1, "-"), "show cause notice": (1, "-"), "search and seizure": (1, "-"),
    "invocation of pledge": (1, "-"), "pledge invoked": (1, "-"), "insolvency": (1, "-"),
    "resignation of chief financial officer": (1, "-"), "resignation of ceo": (1, "-"),
    "credit rating downgrade": (1, "-"), "downgrade": (1, "-"),
    "receipt of order": (1, "+"), "bagging of order": (1, "+"), "letter of award": (1, "+"),
    "acquisition": (1, "?"), "buyback": (1, "+"), "delisting": (1, "?"),
    "rating upgrade": (1, "+"), "upgrade": (1, "+"),
    # tier 2: useful context
    "guidance": (2, "?"), "capacity expansion": (2, "+"), "capex": (2, "?"),
    "preferential issue": (2, "?"), "qip": (2, "?"), "fund raise": (2, "?"),
    "dividend": (2, "+"), "joint venture": (2, "?"), "merger": (2, "?"),
}
POLL_SECONDS = 10800         # used only with --loop
