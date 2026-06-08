"""Shared data models for scan and report results."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class Finding:
    """A single actionable finding produced by a rule."""

    rule: str
    message: str
    severity: str = "info"
    path: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        data: Dict[str, Any] = {
            "rule": self.rule,
            "message": self.message,
            "severity": self.severity,
        }
        if self.path:
            data["path"] = self.path
        return data


@dataclass(frozen=True)
class DimensionScore:
    """Risk score for one dimension.

    ``score`` is always in the range 0-100 where 100 means highest risk.
    ``weighted`` is the dimension's contribution to the project total.
    """

    name: str
    score: float
    weight: float
    weighted: float
    summary: str
    findings: List[Finding] = field(default_factory=list)
    evidence: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "score": round(self.score, 2),
            "weight": round(self.weight, 2),
            "weighted": round(self.weighted, 2),
            "summary": self.summary,
            "findings": [finding.to_dict() for finding in self.findings],
            "evidence": self.evidence,
        }


@dataclass(frozen=True)
class ProjectReport:
    """Risk report for a single project or repository."""

    name: str
    path: str
    score: float
    grade: str
    dimensions: Dict[str, DimensionScore]
    findings: List[Finding] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "path": self.path,
            "score": round(self.score, 2),
            "grade": self.grade,
            "dimensions": {
                name: score.to_dict() for name, score in self.dimensions.items()
            },
            "findings": [finding.to_dict() for finding in self.findings],
            "metadata": self.metadata,
        }


@dataclass(frozen=True)
class RiskReport:
    """Complete report containing one or more projects."""

    generated_at: str
    root: str
    projects: List[ProjectReport]
    config: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "generated_at": self.generated_at,
            "root": self.root,
            "summary": self.summary,
            "projects": [project.to_dict() for project in self.projects],
            "config": self.config,
        }

    @property
    def summary(self) -> Dict[str, Any]:
        if not self.projects:
            return {
                "project_count": 0,
                "average_score": 0,
                "max_score": 0,
                "highest_risk": None,
                "grade_counts": {},
            }
        scores = [project.score for project in self.projects]
        grade_counts: Dict[str, int] = {}
        for project in self.projects:
            grade_counts[project.grade] = grade_counts.get(project.grade, 0) + 1
        highest = max(self.projects, key=lambda project: project.score)
        return {
            "project_count": len(self.projects),
            "average_score": round(sum(scores) / len(scores), 2),
            "max_score": round(max(scores), 2),
            "highest_risk": highest.name,
            "grade_counts": grade_counts,
        }
