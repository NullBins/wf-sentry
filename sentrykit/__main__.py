"""Run with python3 -m sentrykit."""
import argparse
import json
from pathlib import Path
import sys

from .core import analyze
from .view import render


def main():
    parser = argparse.ArgumentParser(description="Offline Nginx + AWS VPC v2 analysis")
    parser.add_argument("--web", type=Path, required=True, help="minimal Nginx JSONL")
    parser.add_argument("--flow", type=Path, required=True, help="VPC v2 plain text")
    parser.add_argument("--web-min", type=int, default=5, help="401/403/429 per 5 min")
    parser.add_argument("--flow-min", type=int, default=5, help="REJECT records per 5 min")
    parser.add_argument("--format", choices=["html", "json"], default="html")
    args = parser.parse_args()
    try:
        for path in (args.web, args.flow):
            if not path.is_file():
                raise ValueError
        with args.web.open("rb") as web, args.flow.open("rb") as flow:
            result = analyze(web, flow, args.web_min, args.flow_min)
        output = render(result) if args.format == "html" else json.dumps(result, indent=2)
    except (OSError, ValueError, OverflowError, RecursionError):
        print("Input rejected. Check files, schema, time range and limits.", file=sys.stderr)
        return 2
    sys.stdout.buffer.write((output + "\n").encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
