"""Configuration loading and validation."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional


DIMENSION_NAMES = [
    "coverage",
    "ci",
    "recency",
    "dependencies",
    "readme",
    "license",
    "examples",
    "hygiene",
]


DEFAULT_WEIGHTS: Dict[str, float] = {
    "coverage": 15,
    "ci": 15,
    "recency": 10,
    "dependencies": 12,
    "readme": 12,
    "license": 10,
    "examples": 8,
    "hygiene": 18,
}


DEFAULT_IGNORES = [
    ".git/**",
    ".hg/**",
    ".svn/**",
    ".tox/**",
    ".venv/**",
    "venv/**",
    "env/**",
    "__pycache__/**",
    ".pytest_cache/**",
    ".mypy_cache/**",
    "node_modules/**",
    "dist/**",
    "build/**",
    "target/**",
    "coverage/**",
]


@dataclass(frozen=True)
class Config:
    """Analysis configuration.

    All dimension weights are normalized at scoring time, so the values do not
    need to add up to 100.
    """

    weights: Dict[str, float] = field(default_factory=lambda: dict(DEFAULT_WEIGHTS))
    ignore: List[str] = field(default_factory=lambda: list(DEFAULT_IGNORES))
    collection_markers: List[str] = field(
        default_factory=lambda: [
            ".git",
            "pyproject.toml",
            "setup.py",
            "setup.cfg",
            "package.json",
            "go.mod",
            "Cargo.toml",
            "pom.xml",
            "README.md",
        ]
    )
    stale_days: int = 180
    quiet_days: int = 90
    max_files: int = 5000
    max_file_bytes: int = 1_000_000
    fail_above: Optional[float] = None
    readme_min_chars: int = 600
    todo_medium_count: int = 3
    todo_high_count: int = 12
    dangerous_medium_count: int = 1
    dangerous_high_count: int = 3

    def normalized_weights(self) -> Dict[str, float]:
        total = sum(max(0, value) for value in self.weights.values())
        if total <= 0:
            return dict(DEFAULT_WEIGHTS)
        return {
            name: max(0, self.weights.get(name, 0)) / total * 100
            for name in DIMENSION_NAMES
        }

    def to_dict(self) -> Dict[str, Any]:
        return {
            "weights": dict(self.weights),
            "ignore": list(self.ignore),
            "collection_markers": list(self.collection_markers),
            "stale_days": self.stale_days,
            "quiet_days": self.quiet_days,
            "max_files": self.max_files,
            "max_file_bytes": self.max_file_bytes,
            "fail_above": self.fail_above,
            "readme_min_chars": self.readme_min_chars,
            "todo_medium_count": self.todo_medium_count,
            "todo_high_count": self.todo_high_count,
            "dangerous_medium_count": self.dangerous_medium_count,
            "dangerous_high_count": self.dangerous_high_count,
        }


def load_config(path: Optional[str] = None, overrides: Optional[Mapping[str, Any]] = None) -> Config:
    """Load JSON configuration from ``path`` and merge optional overrides."""

    data: Dict[str, Any] = {}
    if path:
        config_path = Path(path)
        try:
            data = json.loads(config_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON config {config_path}: {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError(f"Config {config_path} must be a JSON object")
    if overrides:
        data = _deep_merge(data, dict(overrides))
    return config_from_mapping(data)


def config_from_mapping(data: Mapping[str, Any]) -> Config:
    base = Config()
    weights = dict(base.weights)
    provided_weights = data.get("weights")
    if provided_weights is not None:
        if not isinstance(provided_weights, Mapping):
            raise ValueError("config.weights must be an object")
        for key, value in provided_weights.items():
            if key not in DIMENSION_NAMES:
                raise ValueError(f"Unknown weight dimension: {key}")
            weights[key] = _as_non_negative_float(value, f"weights.{key}")

    ignore = _string_list(data.get("ignore", base.ignore), "ignore")
    collection_markers = _string_list(
        data.get("collection_markers", base.collection_markers), "collection_markers"
    )

    fail_above = data.get("fail_above", base.fail_above)
    if fail_above is not None:
        fail_above = _as_score(fail_above, "fail_above")

    return Config(
        weights=weights,
        ignore=ignore,
        collection_markers=collection_markers,
        stale_days=_as_positive_int(data.get("stale_days", base.stale_days), "stale_days"),
        quiet_days=_as_positive_int(data.get("quiet_days", base.quiet_days), "quiet_days"),
        max_files=_as_positive_int(data.get("max_files", base.max_files), "max_files"),
        max_file_bytes=_as_positive_int(
            data.get("max_file_bytes", base.max_file_bytes), "max_file_bytes"
        ),
        fail_above=fail_above,
        readme_min_chars=_as_positive_int(
            data.get("readme_min_chars", base.readme_min_chars), "readme_min_chars"
        ),
        todo_medium_count=_as_positive_int(
            data.get("todo_medium_count", base.todo_medium_count), "todo_medium_count"
        ),
        todo_high_count=_as_positive_int(
            data.get("todo_high_count", base.todo_high_count), "todo_high_count"
        ),
        dangerous_medium_count=_as_positive_int(
            data.get("dangerous_medium_count", base.dangerous_medium_count),
            "dangerous_medium_count",
        ),
        dangerous_high_count=_as_positive_int(
            data.get("dangerous_high_count", base.dangerous_high_count),
            "dangerous_high_count",
        ),
    )


def _deep_merge(left: Dict[str, Any], right: Dict[str, Any]) -> Dict[str, Any]:
    merged = dict(left)
    for key, value in right.items():
        if isinstance(value, Mapping) and isinstance(merged.get(key), Mapping):
            merged[key] = _deep_merge(dict(merged[key]), dict(value))
        else:
            merged[key] = value
    return merged


def _string_list(value: Any, field_name: str) -> List[str]:
    if not isinstance(value, Iterable) or isinstance(value, (str, bytes)):
        raise ValueError(f"config.{field_name} must be a list of strings")
    result: List[str] = []
    for item in value:
        if not isinstance(item, str):
            raise ValueError(f"config.{field_name} must contain strings")
        result.append(item)
    return result


def _as_non_negative_float(value: Any, field_name: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"config.{field_name} must be a number") from exc
    if number < 0:
        raise ValueError(f"config.{field_name} must be non-negative")
    return number


def _as_positive_int(value: Any, field_name: str) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"config.{field_name} must be an integer") from exc
    if number <= 0:
        raise ValueError(f"config.{field_name} must be positive")
    return number


def _as_score(value: Any, field_name: str) -> float:
    number = _as_non_negative_float(value, field_name)
    if number > 100:
        raise ValueError(f"config.{field_name} must be between 0 and 100")
    return number
