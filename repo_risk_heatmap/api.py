"""Importable API for scanning repositories and rendering reports."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, List, Optional, Sequence, Union

from .config import Config, load_config
from .models import RiskReport
from .scanner import discover_projects, load_manifest, scan_project
from .scoring import score_project


PathLike = Union[str, Path]


def scan_path(
    target: PathLike,
    config: Optional[Config] = None,
    mode: str = "auto",
    now: Optional[datetime] = None,
) -> RiskReport:
    """Scan a directory target and return a structured risk report."""

    config = config or Config()
    root = Path(target).resolve()
    projects = discover_projects(root, config, mode=mode)
    return _build_report(root, projects, config, now=now)


def analyze(
    target: PathLike,
    config_path: Optional[PathLike] = None,
    mode: str = "auto",
    now: Optional[datetime] = None,
) -> RiskReport:
    """Convenience wrapper that loads optional JSON config before scanning."""

    config = load_config(str(config_path) if config_path else None)
    return scan_path(target, config=config, mode=mode, now=now)


def analyze_manifest(
    manifest: PathLike,
    config: Optional[Config] = None,
    now: Optional[datetime] = None,
) -> RiskReport:
    """Scan project paths listed in a manifest file."""

    config = config or Config()
    manifest_path = Path(manifest).resolve()
    projects = load_manifest(manifest_path)
    return _build_report(manifest_path.parent, projects, config, now=now)


def _build_report(
    root: Path,
    projects: Sequence[Path],
    config: Config,
    now: Optional[datetime] = None,
) -> RiskReport:
    now = now or datetime.now(timezone.utc)
    project_reports = [
        score_project(scan_project(project, config), config, now=now)
        for project in projects
        if project.exists() and project.is_dir()
    ]
    return RiskReport(
        generated_at=now.astimezone(timezone.utc).isoformat(),
        root=str(root),
        projects=project_reports,
        config=config.to_dict(),
    )
