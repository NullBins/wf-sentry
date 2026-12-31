from io import BytesIO
from pathlib import Path
from unittest.mock import patch
import json
import subprocess
import sys
import unittest

from sentrykit import core
from sentrykit.view import render

ROOT = Path(__file__).resolve().parents[1]
WEB = (ROOT / "examples/web.jsonl").read_bytes()
FLOW = (ROOT / "examples/vpc.log").read_bytes()
W = WEB.splitlines()[0]
F = FLOW.splitlines()[0]


def run(w=W, f=F, **opts):
    return core.analyze(BytesIO(w), BytesIO(f), **opts)


def cli(*args):
    return subprocess.run([sys.executable, "-B", "-m", "sentrykit", "--web",
                           "examples/web.jsonl", "--flow", "examples/vpc.log", *args],
                          cwd=ROOT, capture_output=True, timeout=10)


class TestReport(unittest.TestCase):
    def test_totals(self):
        result = run(WEB, FLOW)
        self.assertEqual(result["totals"], dict(requests=501, auth=74, server_errors=6,
                                               accept=268, reject=66, skip=1, idle=0))
        self.assertEqual(len(result["windows"]), 24)
        self.assertEqual([w["utc"][-5:] for w in result["windows"] if w["flag"] == "both"],
                         ["09:55", "10:00", "10:05"])

    def test_thresholds(self):
        for web, net, both in [(5, 5, 3), (10, 10, 1), (100, 100, 0)]:
            self.assertEqual(sum(w["flag"] == "both" for w in
                                 run(WEB, FLOW, web_min=web, flow_min=net)["windows"]), both)

    def test_timezone(self):
        kst = W.replace(b"09:00:00+00:00", b"18:00:00+09:00")
        self.assertEqual(run(kst), run())

    def test_window_edge(self):
        before = W.replace(b"09:00:00", b"09:04:59")
        after = W.replace(b"09:00:00", b"09:05:00")
        result = run(after + b"\n" + before)
        self.assertEqual([x["requests"] for x in result["windows"]], [1, 1])

    def test_gap(self):
        result = run(W.replace(b"09:00:00", b"09:10:00"))
        self.assertEqual(len(result["windows"]), 3)
        self.assertIn("웹 행 없음", render(result))
        self.assertIn("VPC 행 없음", render(result))

    def test_time_limit(self):
        with self.assertRaises(ValueError):
            run(W.replace(b"05-01", b"05-02"))

    def test_header(self):
        header = " ".join(core.HEADER).encode() + b"\n"
        self.assertEqual(run(f=header+F), run())
        with self.assertRaises(ValueError):
            run(f=header)

    def test_quality(self):
        parts = F.split()
        parts[3:10] = [b"-"] * 7
        parts[-2:] = [b"-", b"NODATA"]
        result = run(f=b" ".join(parts))
        self.assertEqual(result["totals"]["idle"], 1)
        self.assertEqual(result["totals"]["reject"], 0)
        self.assertIn("유휴 1", render(result))

    def test_ipv6(self):
        self.assertEqual(run(f=F.replace(b"192.0.2.2", b"2001:db8::1")), run())

    def test_no_raw(self):
        result = run(WEB, FLOW)
        for content in [json.dumps(result), render(result)]:
            for marker in ("192.0.2.2", "198.51.100.7", "eni-000", "000000000000", "44000"):
                self.assertNotIn(marker, content)

    def test_bad_web(self):
        for raw in [b"", b"[]", b"\xff", b"\n", W.replace(b"401", b"true"),
                    W.replace(b"401", b"401.0"), W.replace(b"401", b"600"),
                    W.replace(b"+00:00", b""), W.replace(b"+00:00", b"+00:70"),
                    W[:-1]+b',"status":200}', W[:-1]+b',"user":"private"}']:
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                run(w=raw)

    def test_bad_flow(self):
        for raw in [b"", F[2:], F.replace(b"ACCEPT", b"DROP"), F.replace(b"443", b"65536"),
                    F.replace(b"192.0.2.2", b"bad"), F.replace(b"OK", b"SKIPDATA")]:
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                run(f=raw)

    def test_size(self):
        self.assertEqual(run(W.ljust(core.MAX_BYTES)), run())
        with self.assertRaises(ValueError):
            run(W.ljust(core.MAX_BYTES + 1))
        with patch.object(core, "MAX_ROWS", 1), self.assertRaises(ValueError):
            run(WEB)
        with patch.object(core, "MAX_TOTAL", 25), self.assertRaises(ValueError):
            run(WEB)

    def test_cli(self):
        good = cli("--format", "json")
        self.assertEqual(good.returncode, 0)
        self.assertEqual(json.loads(good.stdout), run(WEB, FLOW))
        self.assertIn(b"Content-Security-Policy", cli().stdout)

    def test_cli_failure(self):
        for args in [("--flow-min", "0"), ("--web", "examples/vpc.log"),
                     ("--flow", "missing-private.log")]:
            bad = cli(*args)
            self.assertEqual((bad.returncode, bad.stdout), (2, b""))
            self.assertEqual(bad.stderr.strip(),
                             b"Input rejected. Check files, schema, time range and limits.")
