"""Risk scoring rules."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .config import Config, DIMENSION_NAMES
from .models import DimensionScore, Finding, ProjectReport
from .scanner import ScanResult, TextHit


README_KEYWORDS = {
    "install": ["install", "installation", "安装", "依赖"],
    "usage": ["usage", "quick start", "getting started", "使用", "用法", "示例"],
    "test": ["test", "testing", "pytest", "unittest", "测试"],
    "config": ["config", "configuration", "配置", "权重"],
}


def score_project(scan: ScanResult, config: Config, now: Optional[datetime] = None) -> ProjectReport:
    """Convert raw scan signals into a project risk report."""

    now = now or datetime.now(timezone.utc)
    weights = config.normalized_weights()
    dimensions: Dict[str, DimensionScore] = {}
    dimensions["coverage"] = _score_coverage(scan, weights["coverage"])
    dimensions["ci"] = _score_ci(scan, weights["ci"])
    dimensions["recency"] = _score_recency(scan, config, weights["recency"], now)
    dimensions["dependencies"] = _score_dependencies(scan, weights["dependencies"])
    dimensions["readme"] = _score_readme(scan, config, weights["readme"])
    dimensions["license"] = _score_license(scan, weights["license"])
    dimensions["examples"] = _score_examples(scan, weights["examples"])
    dimensions["hygiene"] = _score_hygiene(scan, config, weights["hygiene"])

    total = sum(score.weighted for score in dimensions.values())
    findings: List[Finding] = []
    for name in DIMENSION_NAMES:
        findings.extend(dimensions[name].findings)
    metadata = {
        "file_count": len(scan.files),
        "code_file_count": scan.code_file_count,
        "truncated": scan.truncated,
        "skipped_large_files": scan.skipped_large_files,
    }
    return ProjectReport(
        name=scan.name,
        path=str(scan.root),
        score=round(total, 2),
        grade=grade_for_score(total),
        dimensions=dimensions,
        findings=findings,
        metadata=metadata,
    )


def grade_for_score(score: float) -> str:
    if score < 20:
        return "A"
    if score < 40:
        return "B"
    if score < 60:
        return "C"
    if score < 80:
        return "D"
    return "E"


def _dimension(
    name: str,
    risk: float,
    weight: float,
    summary: str,
    findings: Optional[List[Finding]] = None,
    evidence: Optional[Dict[str, Any]] = None,
) -> DimensionScore:
    risk = max(0, min(100, risk))
    return DimensionScore(
        name=name,
        score=round(risk, 2),
        weight=round(weight, 2),
        weighted=round(risk * weight / 100, 2),
        summary=summary,
        findings=findings or [],
        evidence=evidence or {},
    )


def _score_coverage(scan: ScanResult, weight: float) -> DimensionScore:
    findings: List[Finding] = []
    evidence: Dict[str, Any] = {
        "test_file_count": len(scan.test_files),
        "coverage_files": list(scan.coverage_files),
    }
    coverage_value = _read_coverage(scan)
    if coverage_value is not None:
        evidence["coverage_percent"] = round(coverage_value * 100, 2)
        if coverage_value >= 0.8:
            return _dimension(
                "coverage", 10, weight, "Coverage report is present and healthy.", evidence=evidence
            )
        if coverage_value >= 0.5:
            findings.append(
                Finding("coverage.low", "Coverage report is present but below 80%.", "medium")
            )
            return _dimension("coverage", 45, weight, "Coverage exists but leaves risk.", findings, evidence)
        findings.append(Finding("coverage.low", "Coverage is below 50%.", "high"))
        return _dimension("coverage", 75, weight, "Coverage report indicates low coverage.", findings, evidence)
    if scan.test_files:
        findings.append(Finding("coverage.missing-report", "Tests exist but no coverage report was found.", "medium"))
        return _dimension(
            "coverage", 55, weight, "Tests exist, coverage signal is missing.", findings, evidence
        )
    if scan.code_file_count:
        findings.append(Finding("coverage.no-tests", "No tests or coverage signal were found.", "high"))
        return _dimension("coverage", 95, weight, "No testing signal found.", findings, evidence)
    findings.append(Finding("coverage.no-code", "No source files were detected.", "low"))
    return _dimension("coverage", 60, weight, "No code or coverage signal found.", findings, evidence)


def _read_coverage(scan: ScanResult) -> Optional[float]:
    for rel in scan.coverage_files:
        path = scan.root / rel
        if path.name == "coverage.xml":
            try:
                root = ET.parse(str(path)).getroot()
            except (OSError, ET.ParseError):
                continue
            for attr in ("line-rate", "branch-rate"):
                value = root.attrib.get(attr)
                if value is None:
                    continue
                try:
                    parsed = float(value)
                except ValueError:
                    continue
                if 0 <= parsed <= 1:
                    return parsed
        if path.name == "lcov.info":
            value = _read_lcov(path)
            if value is not None:
                return value
        if path.name == ".coverage":
            return 0.65
    return None


def _read_lcov(path: Path) -> Optional[float]:
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return None
    found = hit = 0
    for line in text.splitlines():
        if line.startswith("LF:"):
            found += _safe_int(line[3:])
        elif line.startswith("LH:"):
            hit += _safe_int(line[3:])
    if found <= 0:
        return None
    return hit / found


def _score_ci(scan: ScanResult, weight: float) -> DimensionScore:
    evidence = {"ci_files": list(scan.ci_files)}
    if scan.ci_files:
        return _dimension("ci", 10, weight, "CI configuration detected.", evidence=evidence)
    finding = Finding("ci.missing", "No CI configuration was found.", "high")
    return _dimension("ci", 90, weight, "No CI signal found.", [finding], evidence)


def _score_recency(
    scan: ScanResult, config: Config, weight: float, now: datetime
) -> DimensionScore:
    evidence: Dict[str, Any] = {}
    latest = scan.latest_mtime
    if latest is None:
        finding = Finding("recency.no-files", "No files were scanned.", "medium")
        return _dimension("recency", 70, weight, "No file modification signal.", [finding], evidence)
    latest_dt = datetime.fromtimestamp(latest, timezone.utc)
    age_days = max(0, int((now - latest_dt).total_seconds() // 86400))
    evidence["latest_modified_at"] = latest_dt.isoformat()
    evidence["age_days"] = age_days
    if age_days > config.stale_days:
        finding = Finding(
            "recency.stale",
            f"Most recent scanned file is older than {config.stale_days} days.",
            "high",
        )
        return _dimension("recency", 80, weight, "Repository appears stale.", [finding], evidence)
    if age_days > config.quiet_days:
        finding = Finding(
            "recency.quiet",
            f"Most recent scanned file is older than {config.quiet_days} days.",
            "medium",
        )
        return _dimension("recency", 45, weight, "Repository has been quiet recently.", [finding], evidence)
    return _dimension("recency", 10, weight, "Recent modification signal found.", evidence=evidence)


def _score_dependencies(scan: ScanResult, weight: float) -> DimensionScore:
    evidence = {
        "dependency_files": list(scan.dependency_files),
        "lock_files": list(scan.lock_files),
        "code_file_count": scan.code_file_count,
    }
    findings: List[Finding] = []
    if not scan.dependency_files:
        if scan.code_file_count:
            findings.append(
                Finding("dependencies.missing", "No dependency declaration file was found.", "high")
            )
            return _dimension(
                "dependencies", 80, weight, "Dependency declarations are missing.", findings, evidence
            )
        return _dimension(
            "dependencies", 45, weight, "No dependency declarations or code files found.", evidence=evidence
        )
    if scan.dependency_files and not scan.lock_files and _expects_lock_file(scan):
        findings.append(
            Finding("dependencies.no-lock", "Dependency declarations exist without a lock file.", "medium")
        )
        return _dimension(
            "dependencies", 35, weight, "Dependencies are declared but not fully pinned.", findings, evidence
        )
    return _dimension("dependencies", 10, weight, "Dependency declaration signal found.", evidence=evidence)


def _expects_lock_file(scan: ScanResult) -> bool:
    names = {Path(path).name for path in scan.dependency_files}
    return bool(names & {"package.json", "Cargo.toml", "Gemfile", "Pipfile"})


def _score_readme(scan: ScanResult, config: Config, weight: float) -> DimensionScore:
    evidence: Dict[str, Any] = {"readme": scan.readme}
    findings: List[Finding] = []
    text = scan.readme_text or ""
    normalized = text.lower()
    if not scan.readme:
        findings.append(Finding("readme.missing", "README file is missing.", "high"))
        return _dimension("readme", 90, weight, "README is missing.", findings, evidence)
    evidence["characters"] = len(text)
    missing_sections = [
        section
        for section, keywords in README_KEYWORDS.items()
        if not any(keyword in normalized for keyword in keywords)
    ]
    evidence["missing_sections"] = missing_sections
    risk = 10
    if len(text) < config.readme_min_chars:
        risk += 35
        findings.append(
            Finding(
                "readme.short",
                f"README is shorter than {config.readme_min_chars} characters.",
                "medium",
                scan.readme,
            )
        )
    if missing_sections:
        risk += min(45, len(missing_sections) * 12)
        findings.append(
            Finding(
                "readme.incomplete",
                "README is missing expected sections: " + ", ".join(missing_sections),
                "medium",
                scan.readme,
            )
        )
    summary = "README is complete enough." if risk <= 25 else "README needs more operational detail."
    return _dimension("readme", risk, weight, summary, findings, evidence)


def _score_license(scan: ScanResult, weight: float) -> DimensionScore:
    evidence = {"license_file": scan.license_file}
    if scan.license_file:
        return _dimension("license", 5, weight, "License file detected.", evidence=evidence)
    finding = Finding("license.missing", "No LICENSE/COPYING file was found.", "medium")
    return _dimension("license", 75, weight, "License is missing.", [finding], evidence)


def _score_examples(scan: ScanResult, weight: float) -> DimensionScore:
    evidence = {"example_paths": list(scan.example_paths)}
    if scan.example_paths:
        return _dimension("examples", 10, weight, "Examples or samples detected.", evidence=evidence)
    finding = Finding("examples.missing", "No examples, samples, or demo assets were found.", "medium")
    return _dimension("examples", 65, weight, "No example usage signal found.", [finding], evidence)


def _score_hygiene(scan: ScanResult, config: Config, weight: float) -> DimensionScore:
    evidence = {
        "todo_count": len(scan.todo_hits),
        "dangerous_count": len(scan.dangerous_hits),
        "todo_examples": [_hit_to_dict(hit) for hit in scan.todo_hits[:5]],
        "dangerous_examples": [_hit_to_dict(hit) for hit in scan.dangerous_hits[:5]],
    }
    findings: List[Finding] = []
    risk = 5
    todo_count = len(scan.todo_hits)
    danger_count = len(scan.dangerous_hits)
    if todo_count >= config.todo_high_count:
        risk += 45
        findings.append(Finding("hygiene.todo-many", "Many TODO/FIXME/HACK markers were found.", "high"))
    elif todo_count >= config.todo_medium_count:
        risk += 25
        findings.append(Finding("hygiene.todo-some", "Several TODO/FIXME/HACK markers were found.", "medium"))
    elif todo_count:
        risk += 10
        findings.append(Finding("hygiene.todo-few", "A few TODO/FIXME/HACK markers were found.", "low"))
    if danger_count >= config.dangerous_high_count:
        risk += 55
        findings.append(
            Finding("hygiene.dangerous-many", "Multiple potentially dangerous command patterns were found.", "high")
        )
    elif danger_count >= config.dangerous_medium_count:
        risk += 35
        findings.append(
            Finding("hygiene.dangerous", "Potentially dangerous command pattern found.", "medium")
        )
    if scan.truncated:
        risk += 15
        findings.append(Finding("hygiene.truncated", "Scan hit max_files limit and was truncated.", "medium"))
    summary = "No major hygiene issues found." if risk <= 20 else "Hygiene markers increase project risk."
    return _dimension("hygiene", risk, weight, summary, findings, evidence)


def _hit_to_dict(hit: TextHit) -> Dict[str, Any]:
    return {"pattern": hit.pattern, "path": hit.path, "line": hit.line, "text": hit.text}


def _safe_int(value: str) -> int:
    try:
        return int(value)
    except ValueError:
        return 0
