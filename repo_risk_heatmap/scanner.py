"""Filesystem scanning primitives."""

from __future__ import annotations

import fnmatch
import os
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, Iterator, List, Optional, Sequence, Tuple

from .config import Config


TEXT_SUFFIXES = {
    ".cfg",
    ".css",
    ".go",
    ".html",
    ".ini",
    ".java",
    ".js",
    ".json",
    ".jsx",
    ".md",
    ".mjs",
    ".py",
    ".rb",
    ".rs",
    ".sh",
    ".toml",
    ".ts",
    ".tsx",
    ".txt",
    ".xml",
    ".yaml",
    ".yml",
}

CODE_SUFFIXES = {
    ".c",
    ".cc",
    ".cpp",
    ".cs",
    ".go",
    ".java",
    ".js",
    ".jsx",
    ".kt",
    ".php",
    ".py",
    ".rb",
    ".rs",
    ".scala",
    ".sh",
    ".ts",
    ".tsx",
}

README_NAMES = {"readme", "readme.md", "readme.rst", "readme.txt"}
LICENSE_NAMES = {"license", "license.md", "license.txt", "copying", "copying.txt"}
DEPENDENCY_FILES = {
    "requirements.txt",
    "requirements-dev.txt",
    "pyproject.toml",
    "setup.py",
    "setup.cfg",
    "Pipfile",
    "poetry.lock",
    "package.json",
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "go.mod",
    "go.sum",
    "Cargo.toml",
    "Cargo.lock",
    "pom.xml",
    "build.gradle",
    "build.gradle.kts",
    "composer.json",
    "Gemfile",
    "Gemfile.lock",
}
LOCK_FILES = {
    "poetry.lock",
    "Pipfile.lock",
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "go.sum",
    "Cargo.lock",
    "Gemfile.lock",
}
CI_FILES = {
    ".gitlab-ci.yml",
    ".gitlab-ci.yaml",
    "azure-pipelines.yml",
    "azure-pipelines.yaml",
    "Jenkinsfile",
    "circle.yml",
    ".circleci/config.yml",
    ".buildkite/pipeline.yml",
}
TEST_DIR_NAMES = {"test", "tests", "__tests__", "spec", "specs"}
EXAMPLE_DIR_NAMES = {"example", "examples", "samples", "sample", "demo", "demos"}

TODO_RE = re.compile(r"\b(TODO|FIXME|HACK|XXX)\b", re.IGNORECASE)
DANGEROUS_PATTERNS: Sequence[Tuple[str, re.Pattern[str]]] = [
    ("rm-rf", re.compile(r"\brm\s+-[A-Za-z]*r[A-Za-z]*f\b")),
    ("curl-pipe-shell", re.compile(r"\b(curl|wget)\b[^\n|;&]*\|\s*(sh|bash)\b")),
    ("sudo", re.compile(r"\bsudo\s+")),
    ("shell-eval", re.compile(r"\beval\s*\(")),
    ("python-exec", re.compile(r"\bexec\s*\(")),
    ("chmod-777", re.compile(r"\bchmod\s+777\b")),
]


@dataclass
class FileInfo:
    path: str
    size: int
    suffix: str
    modified_at: float


@dataclass
class TextHit:
    pattern: str
    path: str
    line: int
    text: str


@dataclass
class ScanResult:
    name: str
    root: Path
    files: List[FileInfo] = field(default_factory=list)
    readme: Optional[str] = None
    readme_text: str = ""
    license_file: Optional[str] = None
    dependency_files: List[str] = field(default_factory=list)
    lock_files: List[str] = field(default_factory=list)
    ci_files: List[str] = field(default_factory=list)
    test_files: List[str] = field(default_factory=list)
    example_paths: List[str] = field(default_factory=list)
    coverage_files: List[str] = field(default_factory=list)
    todo_hits: List[TextHit] = field(default_factory=list)
    dangerous_hits: List[TextHit] = field(default_factory=list)
    code_file_count: int = 0
    truncated: bool = False
    skipped_large_files: int = 0

    @property
    def latest_mtime(self) -> Optional[float]:
        if not self.files:
            return None
        return max(file.modified_at for file in self.files)


def discover_projects(target: Path, config: Config, mode: str = "auto") -> List[Path]:
    """Return project roots for a target path.

    ``single`` always scans target itself; ``collection`` scans immediate child
    directories that look like projects; ``auto`` scans target itself when it
    has project markers, otherwise scans project-like child directories.
    """

    target = target.resolve()
    if mode not in {"auto", "single", "collection"}:
        raise ValueError("mode must be one of: auto, single, collection")
    if not target.exists():
        raise FileNotFoundError(str(target))
    if not target.is_dir():
        raise NotADirectoryError(str(target))
    if mode == "single":
        return [target]
    if mode == "auto" and _has_project_marker(target, config):
        return [target]
    projects = [
        child.resolve()
        for child in sorted(target.iterdir(), key=lambda value: value.name.lower())
        if child.is_dir() and _has_project_marker(child, config)
    ]
    if mode == "collection":
        return projects
    return projects or [target]


def load_manifest(path: Path) -> List[Path]:
    """Load project paths from a JSON or line-oriented manifest."""

    import json

    manifest = path.resolve()
    if not manifest.exists():
        raise FileNotFoundError(str(manifest))
    text = manifest.read_text(encoding="utf-8")
    base = manifest.parent
    if manifest.suffix.lower() == ".json":
        data = json.loads(text)
        paths: List[str] = []
        if isinstance(data, list):
            for item in data:
                if isinstance(item, str):
                    paths.append(item)
                elif isinstance(item, dict) and isinstance(item.get("path"), str):
                    paths.append(item["path"])
                else:
                    raise ValueError("Manifest list items must be strings or objects with path")
        elif isinstance(data, dict) and isinstance(data.get("repositories"), list):
            for item in data["repositories"]:
                if isinstance(item, str):
                    paths.append(item)
                elif isinstance(item, dict) and isinstance(item.get("path"), str):
                    paths.append(item["path"])
                else:
                    raise ValueError("repositories items must be strings or objects with path")
        else:
            raise ValueError("JSON manifest must be a list or contain repositories")
        return [_resolve_manifest_path(base, item) for item in paths]
    paths = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        paths.append(_resolve_manifest_path(base, line))
    return paths


def scan_project(root: Path, config: Config) -> ScanResult:
    """Collect raw signals for a single project."""

    root = root.resolve()
    result = ScanResult(name=root.name, root=root)
    for file_path in _walk_project(root, config):
        if len(result.files) >= config.max_files:
            result.truncated = True
            break
        rel = _relative_posix(root, file_path)
        stat = file_path.stat()
        suffix = file_path.suffix.lower()
        info = FileInfo(path=rel, size=stat.st_size, suffix=suffix, modified_at=stat.st_mtime)
        result.files.append(info)
        _classify_file(result, file_path, rel, info, config)
        if _is_probably_text(file_path, info) and stat.st_size <= config.max_file_bytes:
            text = _read_text(file_path)
            if text is None:
                continue
            if result.readme == rel:
                result.readme_text = text
            _scan_text_hits(result, rel, text)
        elif stat.st_size > config.max_file_bytes:
            result.skipped_large_files += 1
    return result


def _walk_project(root: Path, config: Config) -> Iterator[Path]:
    for current, dirs, files in os.walk(root):
        current_path = Path(current)
        rel_current = _relative_posix(root, current_path)
        kept_dirs = []
        for dirname in dirs:
            child_rel = dirname if rel_current == "." else f"{rel_current}/{dirname}"
            if not _ignored(child_rel + "/", config.ignore):
                kept_dirs.append(dirname)
        dirs[:] = kept_dirs
        for filename in files:
            file_path = current_path / filename
            rel = _relative_posix(root, file_path)
            if _ignored(rel, config.ignore):
                continue
            yield file_path


def _classify_file(
    result: ScanResult, file_path: Path, rel: str, info: FileInfo, config: Config
) -> None:
    name = file_path.name
    lower_name = name.lower()
    rel_lower = rel.lower()
    parts = [part.lower() for part in Path(rel).parts]
    if lower_name in README_NAMES and result.readme is None:
        result.readme = rel
    if lower_name in LICENSE_NAMES and result.license_file is None:
        result.license_file = rel
    if name in DEPENDENCY_FILES or lower_name in {item.lower() for item in DEPENDENCY_FILES}:
        result.dependency_files.append(rel)
    if name in LOCK_FILES or lower_name in {item.lower() for item in LOCK_FILES}:
        result.lock_files.append(rel)
    if rel in CI_FILES or rel_lower in {item.lower() for item in CI_FILES}:
        result.ci_files.append(rel)
    if rel_lower.startswith(".github/workflows/") and file_path.suffix.lower() in {".yml", ".yaml"}:
        result.ci_files.append(rel)
    if (
        any(part in TEST_DIR_NAMES for part in parts)
        or lower_name.startswith("test_")
        or lower_name.endswith("_test.py")
        or lower_name.endswith(".spec.js")
        or lower_name.endswith(".test.js")
        or lower_name.endswith(".spec.ts")
        or lower_name.endswith(".test.ts")
    ):
        result.test_files.append(rel)
    if any(part in EXAMPLE_DIR_NAMES for part in parts):
        result.example_paths.append(rel)
    if lower_name in {"coverage.xml", ".coverage", "lcov.info"}:
        result.coverage_files.append(rel)
    if info.suffix in CODE_SUFFIXES:
        result.code_file_count += 1


def _scan_text_hits(result: ScanResult, rel: str, text: str) -> None:
    for index, line in enumerate(text.splitlines(), start=1):
        if TODO_RE.search(line):
            result.todo_hits.append(
                TextHit(pattern="todo", path=rel, line=index, text=line.strip()[:160])
            )
        for name, pattern in DANGEROUS_PATTERNS:
            if pattern.search(line):
                result.dangerous_hits.append(
                    TextHit(pattern=name, path=rel, line=index, text=line.strip()[:160])
                )


def _is_probably_text(path: Path, info: FileInfo) -> bool:
    if path.name in DEPENDENCY_FILES or path.name.lower() in README_NAMES | LICENSE_NAMES:
        return True
    if info.suffix in TEXT_SUFFIXES:
        return True
    if info.suffix == "":
        return path.name in {"Jenkinsfile", "Dockerfile", "Makefile"}
    return False


def _read_text(path: Path) -> Optional[str]:
    try:
        raw = path.read_bytes()
    except OSError:
        return None
    if b"\x00" in raw[:2048]:
        return None
    for encoding in ("utf-8", "utf-8-sig", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return None


def _has_project_marker(path: Path, config: Config) -> bool:
    for marker in config.collection_markers:
        if (path / marker).exists():
            return True
    return False


def _ignored(rel: str, patterns: Iterable[str]) -> bool:
    rel = rel.replace("\\", "/").lstrip("./")
    for pattern in patterns:
        normalized = pattern.replace("\\", "/").lstrip("./")
        if fnmatch.fnmatch(rel, normalized):
            return True
        if normalized.endswith("/**"):
            prefix = normalized[:-3].rstrip("/")
            if rel == prefix or rel.startswith(prefix + "/"):
                return True
        if normalized.endswith("/"):
            prefix = normalized.rstrip("/")
            if rel == prefix or rel.startswith(prefix + "/"):
                return True
    return False


def _resolve_manifest_path(base: Path, value: str) -> Path:
    candidate = Path(value).expanduser()
    if not candidate.is_absolute():
        candidate = base / candidate
    return candidate.resolve()


def _relative_posix(root: Path, path: Path) -> str:
    try:
        rel = path.relative_to(root)
    except ValueError:
        rel = path
    value = rel.as_posix()
    return value if value else "."


def utc_now() -> datetime:
    return datetime.now(timezone.utc)
