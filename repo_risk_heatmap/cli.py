"""Command-line interface for repo-risk-heatmap."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Sequence

from . import __version__
from .api import analyze_manifest, scan_path
from .config import Config, load_config
from .models import RiskReport
from .renderers import render_html, render_json, render_markdown


EXIT_OK = 0
EXIT_ERROR = 1
EXIT_RISK_THRESHOLD = 2

RENDERERS: Dict[str, Callable[[RiskReport], str]] = {
    "json": render_json,
    "markdown": render_markdown,
    "md": render_markdown,
    "html": render_html,
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="repo-risk-heatmap",
        description="Scan repositories and generate risk heatmap reports.",
    )
    parser.add_argument("target", nargs="?", default=".", help="Directory to scan.")
    parser.add_argument(
        "--manifest",
        help="JSON or line-oriented manifest listing repository paths. Overrides target discovery.",
    )
    parser.add_argument(
        "--mode",
        choices=["auto", "single", "collection"],
        default="auto",
        help="Project discovery mode for directory targets.",
    )
    parser.add_argument(
        "--config",
        help="Path to JSON configuration file.",
    )
    parser.add_argument(
        "--format",
        choices=["json", "markdown", "md", "html"],
        default="markdown",
        help="Output format.",
    )
    parser.add_argument(
        "--output",
        "-o",
        help="Write report to this file instead of stdout.",
    )
    parser.add_argument(
        "--fail-above",
        type=float,
        help="Exit with code 2 if any project score is greater than or equal to this value.",
    )
    parser.add_argument(
        "--weight",
        action="append",
        default=[],
        metavar="DIMENSION=VALUE",
        help="Override a dimension weight. Can be repeated.",
    )
    parser.add_argument(
        "--ignore",
        action="append",
        default=[],
        metavar="GLOB",
        help="Add an ignore glob pattern.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        overrides = _parse_overrides(args)
        config = load_config(args.config, overrides=overrides)
        if args.fail_above is not None:
            config = _replace_fail_above(config, args.fail_above)
        if args.manifest:
            report = analyze_manifest(args.manifest, config=config)
        else:
            report = scan_path(args.target, config=config, mode=args.mode)
        content = RENDERERS[args.format](report)
        if args.output:
            output_path = Path(args.output)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(content, encoding="utf-8")
        else:
            sys.stdout.write(content)
        threshold = config.fail_above
        if threshold is not None and any(project.score >= threshold for project in report.projects):
            return EXIT_RISK_THRESHOLD
        return EXIT_OK
    except Exception as exc:
        sys.stderr.write(f"repo-risk-heatmap: error: {exc}\n")
        return EXIT_ERROR


def _parse_overrides(args: argparse.Namespace) -> Dict[str, object]:
    overrides: Dict[str, object] = {}
    if args.weight:
        weights: Dict[str, float] = {}
        for raw in args.weight:
            if "=" not in raw:
                raise ValueError("--weight must use DIMENSION=VALUE")
            name, raw_value = raw.split("=", 1)
            weights[name.strip()] = float(raw_value)
        overrides["weights"] = weights
    if args.ignore:
        base = list(Config().ignore)
        base.extend(args.ignore)
        overrides["ignore"] = base
    if args.fail_above is not None:
        overrides["fail_above"] = args.fail_above
    return overrides


def _replace_fail_above(config: Config, value: float) -> Config:
    data = config.to_dict()
    data["fail_above"] = value
    from .config import config_from_mapping

    return config_from_mapping(data)
