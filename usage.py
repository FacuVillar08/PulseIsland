"""Local usage summaries. Never reads credentials or sends data over the network."""
import json
import hashlib
import os
import time
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from threading import Thread
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from datetime import timezone
from codex_local import user_text
from pricing import add_cost


def day_of(value):
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone().date()
    except (AttributeError, TypeError, ValueError):
        return None


def summarize(path, provider, cutoff, costs=None):
    counts = defaultdict(int)
    rate = None
    previous = 0
    previous_parts = {}
    model = None
    seen = set()
    prompts = {}
    try:
        with path.open(encoding="utf8", errors="replace") as stream:
            for line in stream:
                try:
                    item = json.loads(line)
                    day = day_of(item.get("timestamp"))
                    payload = item.get("payload") or {}
                    if provider == "codex" and item.get("type") == "turn_context":
                        model = payload.get("model") or model
                    if provider == "claude" and item.get("type") == "user" and not item.get("isMeta"):
                        sid = item.get("sessionId")
                        message = item.get("message") or {}
                        prompt = user_text(message.get("content"))
                        if sid and prompt and not prompt.startswith("<"):
                            key = hashlib.sha256(f"claude/{sid}".encode()).hexdigest()[:16]
                            prompts[key] = prompt
                    if provider == "codex":
                        if item.get("type") != "event_msg" or payload.get("type") != "token_count":
                            continue
                        limits = payload.get("rate_limits")
                        if isinstance(limits, dict) and limits.get("primary"):
                            rate = (item.get("timestamp", ""), limits)
                        info = payload.get("info") or {}
                        total = (info.get("total_token_usage") or {}).get("total_tokens")
                        if isinstance(total, int):
                            delta = max(0, total - previous)
                            previous = total
                            if day and day >= cutoff:
                                counts[day] += delta
                                parts = info.get("total_token_usage") or {}
                                incoming = max(0, (parts.get("input_tokens") or 0)-(previous_parts.get("input_tokens") or 0))
                                cached = max(0, (parts.get("cached_input_tokens") or 0)-(previous_parts.get("cached_input_tokens") or 0))
                                outgoing = max(0, (parts.get("output_tokens") or 0)-(previous_parts.get("output_tokens") or 0))
                                add_cost(costs, day, model, max(0, incoming-cached), min(incoming, cached), outgoing)
                            previous_parts = dict(info.get("total_token_usage") or {})
                    elif item.get("type") == "assistant" and day and day >= cutoff:
                        message = item.get("message") or {}
                        usage = message.get("usage") or {}
                        key = message.get("id") or item.get("uuid")
                        if not usage or (key and key in seen):
                            continue
                        if key:
                            seen.add(key)
                        counts[day] += sum(max(0, int(usage.get(k) or 0)) for k in
                                           ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
                        add_cost(costs, day, message.get("model"), max(0, int(usage.get("input_tokens") or 0)),
                                 max(0, int(usage.get("cache_read_input_tokens") or 0)),
                                 max(0, int(usage.get("output_tokens") or 0)),
                                 max(0, int(usage.get("cache_creation_input_tokens") or 0)))
                except (ValueError, TypeError, AttributeError):
                    continue
    except OSError:
        return {}, None, {}
    return dict(counts), rate, prompts


class Usage:
    def __init__(self):
        self.data = {}
        self.api = {}
        self.prompts = {}

    def start(self):
        Thread(target=self.run, daemon=True).start()

    def run(self):
        roots = {
            "codex": (Path(os.getenv("CODEX_HOME", Path.home()/".codex"))/"sessions", "rollout-*.jsonl"),
            "claude": (Path.home()/".claude"/"projects", "*.jsonl"),
        }
        cache = {}
        next_api = 0
        while True:
            today = datetime.now().astimezone().date()
            cutoff = today - timedelta(days=6)
            result = {}
            prompts = {}
            fresh = {}
            for provider, (root, pattern) in roots.items():
                counts = defaultdict(int)
                cost_days = {}
                latest = None
                try:
                    for path in root.rglob(pattern):
                        try:
                            stat = path.stat()
                            if stat.st_mtime < time.time() - 9*86400:
                                continue
                            signature = (stat.st_size, stat.st_mtime_ns, cutoff)
                            old = cache.get(path)
                            if old and old[0] == signature:
                                value = old[1]
                            else:
                                costs = {}
                                value = (*summarize(path, provider, cutoff, costs), costs)
                            fresh[path] = (signature, value)
                            days, rate, messages, costs = value
                            prompts.update(messages)
                            for day, entry in costs.items():
                                if cutoff <= day <= today:
                                    total = cost_days.setdefault(day, {"usd": 0., "known": 0, "unknown": 0})
                                    for field in total:
                                        total[field] += entry[field]
                            for day, count in days.items():
                                if cutoff <= day <= today:
                                    counts[day] += count
                            if rate and (not latest or rate[0] > latest[0]):
                                latest = rate
                        except OSError:
                            continue
                except OSError:
                    pass
                if counts or latest:
                    def estimate(entries):
                        if not entries or not any(e["known"] for e in entries) or any(e["unknown"] for e in entries):
                            return None
                        return sum(e["usd"] for e in entries)
                    result[provider] = dict(today=counts.get(today, 0), week=sum(counts.values()),
                                            rate=latest[1] if latest else None,
                                            usd_today=estimate([cost_days[today]]) if today in cost_days else None,
                                            usd_week=estimate(list(cost_days.values())))
            cache = fresh
            self.data = result
            self.prompts = prompts
            if time.time() >= next_api:
                self.api = api_costs() if os.getenv("ISLA_API_USAGE") == "1" else {}
                next_api = time.time() + 600
            time.sleep(30)


def api_costs():
    """Opt-in organization cost reports, in UTC days. Keys stay in the environment."""
    start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=6)
    result = {}
    for provider, keyname in (("codex", "OPENAI_ADMIN_KEY"), ("claude", "ANTHROPIC_ADMIN_KEY")):
        key = os.getenv(keyname)
        if not key:
            continue
        if provider == "codex":
            base = "https://api.openai.com/v1/organization/costs"
            params = dict(start_time=int(start.timestamp()), bucket_width="1d", limit=7)
            headers = {"Authorization": "Bearer " + key}
        else:
            base = "https://api.anthropic.com/v1/organizations/cost_report"
            params = dict(starting_at=start.isoformat().replace("+00:00", "Z"), bucket_width="1d", limit=7)
            headers = {"x-api-key": key, "anthropic-version": "2023-06-01"}
        days = {}
        try:
            for _ in range(10):
                with urlopen(Request(base + "?" + urlencode(params), headers=headers), timeout=12) as response:
                    page = json.load(response)
                for bucket in page.get("data", []):
                    stamp = bucket.get("start_time") if provider == "codex" else bucket.get("starting_at")
                    day = (datetime.fromtimestamp(stamp, timezone.utc).date() if isinstance(stamp, (float, int))
                           else datetime.fromisoformat(stamp.replace("Z", "+00:00")).date())
                    for row in bucket.get("results", []):
                        if provider == "codex":
                            amount = row.get("amount") or {}
                            if amount.get("currency", "usd").lower() == "usd":
                                days[day] = days.get(day, 0) + float(amount.get("value") or 0)
                        else:
                            days[day] = days.get(day, 0) + float(row.get("amount") or 0)/100
                if not page.get("has_more") or not page.get("next_page"):
                    break
                params["page"] = page["next_page"]
            result[provider] = dict(today=days.get(datetime.now(timezone.utc).date(), 0), week=sum(days.values()))
        except (OSError, ValueError, TypeError, AttributeError):
            result[provider] = None
    return result
