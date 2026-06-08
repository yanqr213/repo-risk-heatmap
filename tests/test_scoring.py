import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from repo_risk_heatmap.config import Config
from repo_risk_heatmap.scanner import scan_project
from repo_risk_heatmap.scoring import grade_for_score, score_project


ROOT = Path(__file__).parent / "fixtures"


class ScoringTests(unittest.TestCase):
    def test_healthy_project_scores_lower_than_risky_project(self):
        config = Config()
        healthy = score_project(scan_project(ROOT / "healthy_project", config), config)
        risky = score_project(scan_project(ROOT / "risky_project", config), config)
        self.assertLess(healthy.score, risky.score)

    def test_coverage_xml_lowers_coverage_risk(self):
        config = Config()
        report = score_project(scan_project(ROOT / "healthy_project", config), config)
        self.assertLess(report.dimensions["coverage"].score, 20)

    def test_missing_tests_raise_coverage_risk(self):
        config = Config()
        report = score_project(scan_project(ROOT / "risky_project", config), config)
        self.assertGreater(report.dimensions["coverage"].score, 80)

    def test_missing_ci_raise_ci_risk(self):
        config = Config()
        report = score_project(scan_project(ROOT / "risky_project", config), config)
        self.assertEqual(report.dimensions["ci"].score, 90)

    def test_stale_recency_rule(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            file_path = root / "README.md"
            file_path.write_text("Install usage test config " * 40, encoding="utf-8")
            old = datetime.now(timezone.utc) - timedelta(days=400)
            timestamp = old.timestamp()
            import os

            os.utime(file_path, (timestamp, timestamp))
            config = Config(stale_days=180)
            report = score_project(scan_project(root, config), config)
        self.assertGreaterEqual(report.dimensions["recency"].score, 80)

    def test_quiet_recency_rule(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            file_path = root / "README.md"
            file_path.write_text("Install usage test config " * 40, encoding="utf-8")
            now = datetime(2026, 6, 8, tzinfo=timezone.utc)
            old = now - timedelta(days=100)
            import os

            os.utime(file_path, (old.timestamp(), old.timestamp()))
            config = Config(stale_days=180, quiet_days=90)
            report = score_project(scan_project(root, config), config, now=now)
        self.assertEqual(report.dimensions["recency"].score, 45)

    def test_missing_license_is_medium_finding(self):
        config = Config()
        report = score_project(scan_project(ROOT / "risky_project", config), config)
        rules = [finding.rule for finding in report.findings]
        self.assertIn("license.missing", rules)

    def test_readme_short_and_incomplete(self):
        config = Config()
        report = score_project(scan_project(ROOT / "risky_project", config), config)
        self.assertGreater(report.dimensions["readme"].score, 70)

    def test_examples_missing(self):
        config = Config()
        report = score_project(scan_project(ROOT / "risky_project", config), config)
        self.assertEqual(report.dimensions["examples"].score, 65)

    def test_hygiene_detects_danger(self):
        config = Config()
        report = score_project(scan_project(ROOT / "risky_project", config), config)
        self.assertGreaterEqual(report.dimensions["hygiene"].score, 70)

    def test_dependency_lock_missing_for_package_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text("Install usage test config " * 40, encoding="utf-8")
            (root / "package.json").write_text('{"dependencies":{"x":"1.0.0"}}', encoding="utf-8")
            (root / "index.js").write_text("console.log('ok')", encoding="utf-8")
            config = Config()
            report = score_project(scan_project(root, config), config)
        self.assertEqual(report.dimensions["dependencies"].score, 35)

    def test_grade_boundaries(self):
        self.assertEqual(grade_for_score(0), "A")
        self.assertEqual(grade_for_score(20), "B")
        self.assertEqual(grade_for_score(40), "C")
        self.assertEqual(grade_for_score(60), "D")
        self.assertEqual(grade_for_score(80), "E")

    def test_project_metadata_contains_counts(self):
        config = Config()
        report = score_project(scan_project(ROOT / "healthy_project", config), config)
        self.assertGreater(report.metadata["file_count"], 0)
        self.assertGreater(report.metadata["code_file_count"], 0)


if __name__ == "__main__":
    unittest.main()
