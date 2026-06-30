"""Thin command-line surface.

Usage:
    python -m candidate_transformer.cli --inputs a.csv b.json ... \
        [--config config.json] [--region US] [--out out.json] [--pretty] [--quiet]

Points the engine at input files + an optional config, prints/writes the
schema-valid JSON profiles. The engine, not this CLI, does the real work.
"""

from __future__ import annotations

import argparse
import glob
import json
import sys
from typing import List

from .config import OutputConfig, default_config
from .pipeline import run


def _expand(patterns: List[str]) -> List[str]:
    paths: List[str] = []
    for p in patterns:
        matches = sorted(glob.glob(p))
        paths.extend(matches if matches else [p])
    # de-dupe while preserving order
    seen, out = set(), []
    for p in paths:
        if p not in seen:
            seen.add(p)
            out.append(p)
    return out


def main(argv: List[str] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="candidate-transformer",
        description="Merge multi-source candidate data into one canonical profile.",
    )
    parser.add_argument("--inputs", "-i", nargs="+", required=True,
                        help="input files (csv/json/txt/pdf/docx); globs allowed")
    parser.add_argument("--config", "-c", default=None,
                        help="output config JSON (default: full canonical schema)")
    parser.add_argument("--region", "-r", default="US",
                        help="default region for phone normalization (ISO alpha-2)")
    parser.add_argument("--out", "-o", default=None, help="write JSON here instead of stdout")
    parser.add_argument("--pretty", action="store_true", help="pretty-print JSON")
    parser.add_argument("--quiet", "-q", action="store_true", help="suppress the stderr summary")
    args = parser.parse_args(argv)

    try:
        config = OutputConfig.load(args.config) if args.config else default_config()
    except (ValueError, OSError) as exc:
        parser.error(f"invalid config {args.config!r}: {exc}")
    except json.JSONDecodeError as exc:
        parser.error(f"config {args.config!r} is not valid JSON: {exc}")
    inputs = _expand(args.inputs)

    result = run(inputs, config=config, default_region=args.region)

    if not args.quiet:
        for s in result.source_log:
            status = "ok" if s.get("ok") else "FAILED"
            print(f"[detect] {s['path']} -> {s['type']} ({s['records']} records, {status})",
                  file=sys.stderr)
        print(f"[merge]  {len(result.profiles)} candidate profile(s)", file=sys.stderr)
        for v in result.validation:
            if not v["valid"]:
                print(f"[validate] {v['candidate_id']}: INVALID -> {v['errors']}",
                      file=sys.stderr)

    payload = result.projected if len(result.projected) != 1 else result.projected[0]
    text = json.dumps(payload, indent=2 if args.pretty else None, ensure_ascii=False)

    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
        if not args.quiet:
            print(f"[write]  {args.out}", file=sys.stderr)
    else:
        print(text)

    return 0 if result.all_valid else 1


if __name__ == "__main__":
    raise SystemExit(main())
