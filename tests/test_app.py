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


class TestIntervals(unittest.TestCase):
    def test_default_matches_explicit_five(self):
        default = cli("--format", "json")
        explicit = cli("--minutes", "5", "--format", "json")
        self.assertEqual(default.returncode, 0)
        self.assertEqual(default.stdout, explicit.stdout)
        self.assertEqual(json.loads(default.stdout)["minutes"], 5)

    def test_ten_minute_cli(self):
        output = cli("--minutes", "10", "--format", "json")
        self.assertEqual(output.returncode, 0)
        report = json.loads(output.stdout)
        self.assertEqual(report["minutes"], 10)
        self.assertEqual(report["schema"], 1)
        self.assertEqual(len(report["windows"]), 12)
        self.assertEqual(report["totals"], run(WEB, FLOW)["totals"])
        self.assertEqual([w["utc"][-5:] for w in report["windows"] if w["flag"] == "both"],
                         ["09:50", "10:00", "10:30"])
        self.assertEqual(report["windows"][3]["skip"], 1)

    def test_aggregate_then_apply_threshold(self):
        web = W + b"\n" + W.replace(b"09:00:00", b"09:05:00")
        flow = F.replace(b"ACCEPT", b"REJECT")
        opts = dict(web_min=2, flow_min=1)
        self.assertEqual([w["flag"] for w in run(web, flow, **opts)["windows"]],
                         ["vpc", "none"])
        merged = run(web, flow, minutes=10, **opts)["windows"]
        self.assertEqual([w["flag"] for w in merged], ["both"])

    def test_utc_midnight(self):
        web = W.replace(b"09:00:00+00:00", b"08:59:59+09:00")
        flow = F.replace(b"1777626000", b"1777593600").replace(b"1777626059", b"1777593659")
        windows = run(web, flow, minutes=10)["windows"]
        self.assertEqual([w["utc"] for w in windows], ["2026-04-30 23:50", "2026-05-01 00:00"])
        self.assertEqual([w["accept"] for w in windows], [0, 1])

    def test_ten_minute_boundary_and_gap(self):
        early = W.replace(b"09:00:00", b"09:09:59")
        edge = W.replace(b"09:00:00", b"09:10:00")
        late = W.replace(b"09:00:00", b"09:30:00")
        windows = run(b"\n".join([late, edge, early]), minutes=10)["windows"]
        self.assertEqual([w["requests"] for w in windows], [1, 1, 0, 1])

    def test_full_day(self):
        last = W.replace(b"01T09:00:00", b"02T08:59:59")
        beyond = last.replace(b"08:59:59", b"09:00:00")
        for minutes in (5, 10):
            with self.subTest(minutes=minutes):
                self.assertEqual(len(run(last, minutes=minutes)["windows"]), 1440 // minutes)
                with self.assertRaises(ValueError):
                    run(beyond, minutes=minutes)

    def test_aligned_limit_for_comparison(self):
        # 288 five-minute slots cross 145 ten-minute slots when starting at :05.
        web = W.replace(b"01T09:00:00", b"02T09:00:00")
        flow = F.replace(b"1777626000", b"1777626300").replace(b"1777626059", b"1777626359")
        reports = core.analyze_views(BytesIO(web), BytesIO(flow))
        self.assertEqual([r["minutes"] for r in reports], [5])
        with self.assertRaises(ValueError):
            run(web, flow, minutes=10)

    def test_bad_minutes(self):
        for invalid in (0, 1, 15, 5.0, "10", None, True):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                run(minutes=invalid)
        bad = cli("--minutes", "15")
        self.assertEqual((bad.returncode, bad.stdout), (2, b""))
        self.assertIn(b"--minutes", bad.stderr)

    def test_html_selection(self):
        for m in (5, 10):
            page = cli("--minutes", str(m)).stdout.decode()
            self.assertIn(f'id="m{m}" checked', page)
            for view in (5, 10):
                self.assertIn(f"{view}분별 활동 추이", page)
                self.assertIn(f'id="dual-{view}"', page)
            self.assertNotIn("<script", page)
            self.assertNotIn("192.0.2.2", page)

    def test_per_view_thresholds(self):
        reports = core.analyze_views(BytesIO(WEB), BytesIO(FLOW), 10, 10, 10)
        self.assertEqual([r["minutes"] for r in reports], [10, 5])
        for report in reports:
            self.assertEqual((report["web_min"], report["flow_min"]), (10, 10))
            self.assertEqual(sum(w["flag"] == "both" for w in report["windows"]), 1)
