"""Build deterministic, synthetic examples from scratch."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

ROOT = Path(__file__).parent
start = datetime(2026, 5, 1, 9, tzinfo=timezone.utc)
web, flow = [], []
http = [1, 2, 0, 3, 6, 2, 1, 4, 2, 1, 4, 8, 14, 11, 3, 1, 2, 0, 2, 3, 1, 0, 1, 2]
denied = [0, 1, 2, 1, 1, 2, 0, 2, 3, 1, 3, 6, 12, 9, 4, 2, 0, 3, 1, 7, 2, 3, 0, 1]
for i, (a, b) in enumerate(zip(http, denied)):
    now = start + timedelta(minutes=5 * i)
    ts = int(now.timestamp())
    for j in range(16 + (i * 7) % 11):
        code = (401, 403, 429)[j % 3] if j < a else 503 if j == 15 and i % 4 == 0 else 200
        web.append(json.dumps(dict(time=(now + timedelta(seconds=j)).isoformat(), status=code)))
    prefix = "2 000000000000 eni-00000000000000000"
    if i == 7:
        flow.append(f"{prefix} - - - - - - - {ts} {ts+59} - SKIPDATA")
    for j in range(12 + i % 5):
        action = "REJECT" if j < b else "ACCEPT"
        flow.append(f"{prefix} 192.0.2.2 198.51.100.7 {44000+j} 443 6 3 150 {ts} {ts+59} {action} OK")
for filename, data in (("web.jsonl", web), ("vpc.log", flow)):
    (ROOT / filename).write_text("\n".join(data) + "\n", encoding="utf-8")
