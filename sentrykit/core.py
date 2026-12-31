"""Strict input adapters and UTC time buckets. No network or disk writes."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from ipaddress import ip_address
import json
import re

MAX_BYTES = 4096
MAX_ROWS = 100_000
MAX_TOTAL = 32 * 1024 * 1024
MAX_WINDOWS = 288
WEB_CODES = (401, 403, 429)
FIELDS = ("requests", "auth", "server_errors", "accept", "reject", "skip", "idle")
HEADER = ("version account-id interface-id srcaddr dstaddr srcport dstport "
          "protocol packets bytes start end action log-status").split()


def require(condition):
    if not condition:
        raise ValueError


def unique(pairs):
    data = dict(pairs)
    require(len(data) == len(pairs))
    return data


def web_event(line):
    record = json.loads(line, object_pairs_hook=unique)
    require(isinstance(record, dict) and set(record) == {"time", "status"})
    ts, status = record["time"], record["status"]
    require(type(status) is int and 100 <= status <= 599)
    require(isinstance(ts, str) and re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(Z|[+-]([01][0-9]|2[0-3]):[0-5][0-9])", ts))
    instant = int(datetime.fromisoformat(ts).timestamp())
    return instant, Counter(requests=1, auth=int(status in WEB_CODES),
                            server_errors=int(status >= 500))


def number(raw, upper):
    require(raw.isascii() and raw.isdecimal() and len(raw) <= 20)
    value = int(raw)
    require(value <= upper)
    return value


def flow_event(parts):
    require(len(parts) == 14 and parts[0] == "2")
    start, end = [number(x, 4102444799) for x in parts[10:12]]
    require(start <= end)
    action, status = parts[12:]
    if status in ("SKIPDATA", "NODATA"):
        require(action == "-")
        return start, Counter(["skip" if status == "SKIPDATA" else "idle"])
    require(status == "OK" and action in ("ACCEPT", "REJECT"))
    for addr in parts[3:5]:
        require("%" not in addr)
        ip_address(addr)
    for port in parts[5:7]:
        if port != "-":
            number(port, 65535)
    number(parts[7], 255)
    for raw in parts[8:10]:
        number(raw, 2**64 - 1)
    return start, Counter([action.lower()])


def rows(stream):
    total = 0
    for n in range(MAX_ROWS + 1):
        raw = stream.readline(MAX_BYTES + 1)
        if not raw:
            return
        total += len(raw)
        require(n < MAX_ROWS and len(raw) <= MAX_BYTES and total <= MAX_TOTAL)
        yield raw.decode("utf-8")


def analyze(web, flow, web_min=5, flow_min=5):
    require(1 <= web_min <= MAX_ROWS and 1 <= flow_min <= MAX_ROWS)
    buckets = defaultdict(Counter)
    for source, stream in (("web", web), ("vpc", flow)):
        seen = False
        for n, line in enumerate(rows(stream)):
            if source == "web":
                ts, event = web_event(line)
            else:
                parts = line.split()
                if n == 0 and parts == HEADER:
                    continue
                ts, event = flow_event(parts)
            require(0 <= ts < 4102444800)
            buckets[ts // 300].update(event)
            require(len(buckets) <= MAX_WINDOWS)
            seen = True
        require(seen)
    require(max(buckets) - min(buckets) < MAX_WINDOWS)
    windows = []
    for key in range(min(buckets), max(buckets) + 1):
        counts = buckets[key]
        stamp = datetime.fromtimestamp(key * 300, timezone.utc)
        web_hit, net_hit = counts["auth"] >= web_min, counts["reject"] >= flow_min
        flag = ("both" if web_hit and net_hit else "web" if web_hit
                else "vpc" if net_hit else "none")
        windows.append(dict(utc=stamp.strftime("%Y-%m-%d %H:%M"), flag=flag,
                            **{k: counts[k] for k in FIELDS}))
    return dict(schema=1, minutes=5, web_min=web_min, flow_min=flow_min,
                totals={k: sum(w[k] for w in windows) for k in FIELDS},
                windows=windows)
