#!/usr/bin/env python3
"""Archive the official Wurm Online server announcement feeds.

Reads servers.json (server name -> feed URL), fetches each feed once,
and merges the messages into data/<server>.json, keeping a history that
outlives the feed's own 50-message limit and server restarts.
Writes data/index.json with the last success time and message count per server.

Standard library only. Python 3.9+.
"""
import json
import os
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SERVERS_FILE = ROOT / "servers.json"
DATA_DIR = ROOT / "data"
INDEX_FILE = DATA_DIR / "index.json"

USER_AGENT = "wurm-server-feeds/1.0 (+https://github.com/KingTren/wurm-server-feeds)"
TIMEOUT_SECONDS = 20
MAX_BYTES = 2 * 1024 * 1024
MAX_AGE_SECONDS = 365 * 24 * 3600
MAX_MESSAGES = 20000
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_json(path, obj):
    """Write only if the content differs. Returns True when the file changed."""
    text = json.dumps(obj, ensure_ascii=False, indent=1) + "\n"
    try:
        if path.read_text(encoding="utf-8") == text:
            return False
    except OSError:
        pass
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)
    return True


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/xml, text/xml"})
    with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as resp:
        if resp.status != 200:
            raise RuntimeError(f"HTTP {resp.status}")
        body = resp.read(MAX_BYTES + 1)
    if len(body) > MAX_BYTES:
        raise RuntimeError("feed too large")
    return body


def parse_feed(body):
    """[(time, text)] from a server_feed.xml document, in feed order (newest first)."""
    root = ET.fromstring(body)
    if root.tag != "server_feed":
        raise ValueError(f"unexpected root element <{root.tag}>")
    out = []
    for el in root.iter("message"):
        text = el.get("text")
        t = el.get("time")
        if text is None or t is None:
            continue
        try:
            t = int(t)
        except ValueError:
            continue
        out.append((t, text))
    return out


def merge(old, new, now):
    seen = set()
    merged = []
    for t, text in list(new) + list(old):
        key = (t, text)
        if key in seen:
            continue
        seen.add(key)
        merged.append((t, text))
    cutoff = now - MAX_AGE_SECONDS
    merged = [m for m in merged if m[0] >= cutoff]
    merged.sort(key=lambda m: m[0], reverse=True)  # stable: keeps feed order for equal times
    return merged[:MAX_MESSAGES]


def main():
    now = int(time.time())
    servers = load_json(SERVERS_FILE, None)
    if not isinstance(servers, dict) or not servers:
        print("servers.json missing or empty", file=sys.stderr)
        return 1
    DATA_DIR.mkdir(exist_ok=True)
    index = load_json(INDEX_FILE, {})
    index_servers = index.get("servers", {}) if isinstance(index, dict) else {}
    if not isinstance(index_servers, dict):
        index_servers = {}

    ok = 0
    failed = []
    for name, url in servers.items():
        name = str(name).lower()
        if not NAME_RE.match(name):
            print(f"[{name}] skipped: invalid server name")
            failed.append(name)
            continue
        path = DATA_DIR / f"{name}.json"
        old_doc = load_json(path, {})
        old_msgs = []
        if isinstance(old_doc, dict):
            for m in old_doc.get("messages", []) or []:
                try:
                    old_msgs.append((int(m["time"]), str(m["text"])))
                except (KeyError, TypeError, ValueError):
                    continue
        prev = index_servers.get(name, {}) if isinstance(index_servers.get(name), dict) else {}
        try:
            fetched = parse_feed(fetch(url))
        except Exception as e:  # one server failing must not stop the others
            failed.append(name)
            print(f"[{name}] FAILED: {type(e).__name__}: {e}")
            kept = merge([], old_msgs, now)
            if old_msgs or path.exists():
                write_json(path, {"server": name, "updated": old_doc.get("updated", now) if isinstance(old_doc, dict) else now,
                                  "messages": [{"time": t, "text": x} for t, x in kept]})
            index_servers[name] = {
                "url": url,
                "ok": False,
                "last_success": prev.get("last_success"),
                "last_attempt": now,
                "count": len(kept) if (old_msgs or path.exists()) else 0,
                "error": f"{type(e).__name__}: {e}"[:200],
            }
            continue

        ok += 1
        merged = merge(old_msgs, fetched, now)
        old_set = set(old_msgs)
        added = sum(1 for m in merged if m not in old_set)
        msgs_json = [{"time": t, "text": x} for t, x in merged]
        old_updated = old_doc.get("updated") if isinstance(old_doc, dict) else None
        # "updated" = time this server's stored messages last changed (keeps commits meaningful)
        content_changed = msgs_json != (old_doc.get("messages") if isinstance(old_doc, dict) else None)
        updated = now if (content_changed or not isinstance(old_updated, int)) else old_updated
        changed = write_json(path, {"server": name, "updated": updated, "messages": msgs_json})
        index_servers[name] = {
            "url": url,
            "ok": True,
            "last_success": now,
            "last_attempt": now,
            "count": len(merged),
        }
        print(f"[{name}] ok: feed {len(fetched)}, new {added}, stored {len(merged)}{', written' if changed else ''}")

    # drop index entries for servers no longer configured
    configured = {str(n).lower() for n in servers}
    index_servers = {k: v for k, v in index_servers.items() if k in configured}
    new_index = {
        "updated": now,
        "servers": dict(sorted(index_servers.items())),
    }
    # avoid a commit when nothing but the clock moved and no server succeeded
    if ok == 0 and INDEX_FILE.exists():
        prev_index = load_json(INDEX_FILE, {})
        if isinstance(prev_index, dict):
            new_index["updated"] = prev_index.get("updated", now)
    write_json(INDEX_FILE, new_index)

    print(f"done: {ok} ok, {len(failed)} failed" + (f" ({', '.join(failed)})" if failed else ""))
    return 0 if ok > 0 else 2


if __name__ == "__main__":
    sys.exit(main())
