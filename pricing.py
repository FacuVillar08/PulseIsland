"""Standard API prices in USD per million tokens. Estimates exclude tool fees and tiers.
Sources: https://developers.openai.com/api/docs/pricing
https://platform.claude.com/docs/en/about-claude/pricing
"""
from collections import defaultdict

# input, cached input, output, cache write (5-minute)
RATES = {
    "gpt-6.3-astra": (8, .4, 40, 10),
    "gpt-6.2-sol": (2, .1, 10, 2.5),
    "gpt-6.1-sol": (2, .1, 10, 2.5),
    "gpt-6-luna": (.1, .01, .5, .125),
    "gpt-5.3-codex": (1.75, .175, 14, 1.75),
    "claude-sonnet-5-5": (2, .1, 10, 2.5),
    "claude-sonnet-5": (2, .2, 10, 2.5),
    "claude-opus-5-5": (4, .2, 20, 5),
}


def rate_for(model):
    model = str(model or "").lower()
    for name in sorted(RATES, key=len, reverse=True):
        if model == name or model.startswith(name + "-"):
            return RATES[name]
    return None


def add_cost(costs, day, model, incoming, cached, outgoing, writes=0):
    rate = rate_for(model)
    if not costs is None and day:
        entry = costs.setdefault(day, {"usd": 0., "known": 0, "unknown": 0})
        total = incoming + cached + outgoing + writes
        if rate:
            a, b, c, d = rate
            entry["usd"] += (incoming*a + cached*b + outgoing*c + writes*d)/1_000_000
            entry["known"] += total
        else:
            entry["unknown"] += total
