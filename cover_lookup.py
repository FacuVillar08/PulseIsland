"""Optional public artwork lookup when Windows provides no thumbnail."""
import hashlib
import json
import re
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen
from pathlib import Path
from bridge import ROOT


def normalize(title):
    title = re.sub(r"\s*\[(?:from|for) [^\]]+\]\s*$", "", title or "", flags=re.I)
    title = re.sub(r"\s*\((?:feat\.?|ft\.?|featuring) [^)]+\)", "", title, flags=re.I)
    return " ".join(title.casefold().split())


def lookup(key):
    title, artist = key
    if not title or not artist:
        return b""
    cache = ROOT / "covers"
    digest = hashlib.sha256(json.dumps(key).encode()).hexdigest()
    path = cache / (digest + ".img")
    try:
        if path.exists():
            return path.read_bytes()
        query = urlencode(dict(term=normalize(title)+" "+artist, entity="song", limit=10))
        with urlopen("https://itunes.apple.com/search?"+query, timeout=6) as response:
            results = json.load(response).get("results", [])
        for item in results:
            if normalize(item.get("trackName")) != normalize(title):
                continue
            if (item.get("artistName") or "").casefold() != artist.casefold():
                continue
            url = (item.get("artworkUrl100") or "").replace("100x100bb", "300x300bb")
            host = urlparse(url)
            if host.scheme != "https" or not (host.hostname or "").endswith(".mzstatic.com"):
                continue
            with urlopen(Request(url, headers={"User-Agent":"Isla/1.0"}), timeout=6) as response:
                data = response.read(2_000_001)
            if not data or len(data) > 2_000_000 or not data.startswith((b"\xff\xd8\xff", b"\x89PNG")):
                continue
            cache.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            files = sorted(cache.glob("*.img"), key=lambda p: p.stat().st_mtime, reverse=True)
            for stale in files[200:]:
                stale.unlink(missing_ok=True)
            return data
    except (OSError, ValueError, TypeError):
        pass
    return b""
