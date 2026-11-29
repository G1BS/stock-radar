# keyword -> (tier, tone). tier 1 = alert for ALL stocks. tier 2 = only for stocks in watchlist.txt.
# tone: "+" good, "-" bad, "?" unclear. Edit freely.
KEYWORDS = {
    # government / big orders (known early from filings)
    "award of order": (1, "+"), "receipt of order": (1, "+"), "bagging of order": (1, "+"), "bagged order": (1, "+"),
    "letter of award": (1, "+"), "letter of acceptance": (1, "+"), "letter of intent": (1, "+"),
    "work order": (1, "+"), "purchase order": (1, "+"), "order worth": (1, "+"), "contract worth": (1, "+"),
    "lowest bidder": (1, "+"), "l1 bidder": (1, "+"), "ministry of defence": (1, "+"), "indian railways": (1, "+"),
    "railway board": (1, "+"), "nhai": (1, "+"), "national highways": (1, "+"), "government of india": (1, "+"),
    # institutional / big-money dealings
    "regulation 29": (1, "?"), "reg. 29": (1, "?"), "reg 29": (1, "?"), "takeover regulations": (1, "?"),
    "substantial acquisition": (1, "?"), "open offer": (1, "?"), "preferential issue": (1, "?"),
    "preferential allotment": (1, "?"), "qualified institutions placement": (1, "?"),
    "foreign portfolio": (1, "?"), "foreign institutional": (1, "?"), "mutual fund": (1, "?"),
    "life insurance corporation": (1, "?"), "bulk deal": (1, "?"), "block deal": (1, "?"),
    "strategic investment": (1, "?"),
    "bags order": (1, "+"), "wins order": (1, "+"), "order win": (1, "+"), "order inflow": (1, "+"),
    "picks up stake": (1, "?"), "buys stake": (1, "?"), "raises stake": (1, "?"), "offloads stake": (1, "?"),
    # corporate moves
    "acquisition": (1, "?"), "merger": (1, "?"), "amalgamation": (1, "?"), "demerger": (1, "?"),
    "takeover": (1, "?"), "buyback": (1, "+"), "buy back": (1, "+"), "delisting": (1, "?"), "joint venture": (1, "?"),
    # risk
    "resignation of statutory auditor": (1, "-"), "auditor resign": (1, "-"), "fraud": (1, "-"),
    "forensic audit": (1, "-"), "default": (1, "-"), "sebi order": (1, "-"), "order in the matter of": (1, "-"),
    "show cause notice": (1, "-"), "search and seizure": (1, "-"), "invocation of pledge": (1, "-"),
    "pledge invoked": (1, "-"), "insolvency": (1, "-"), "credit rating": (1, "?"),
    "resignation of chief financial officer": (1, "-"), "resignation of ceo": (1, "-"),
    # tier 2: watchlist only
    "guidance": (2, "?"), "capacity expansion": (2, "+"), "capex": (2, "?"), "dividend": (2, "+"),
    "fund raise": (2, "?"), "rating upgrade": (2, "+"),
}
# PIB (government press releases) have no company names in the title, so use a simple rule:
PIB_ACTION = ["inks", "signs", "signed", "contract", "awarded", "work order", "mou"]
PIB_MONEY = ["crore", "worth"]
POLL_SECONDS = 10800       # used only with --loop
MAX_PER_RUN = 15           # most alerts sent in one scan; the rest are counted in one summary message
