import json
import tempfile
import unittest
from pathlib import Path

from repo_risk_heatmap.config import Config
from repo_risk_heatmap.scanner import discover_projects, load_manifest, scan_project


ROOT = Path(__file__).parent / "fixtures"


class ScannerTests(unittest.TestCase):
    def test_scan_detects_readme_license_ci_dependencies(self):
        scan = scan_project(ROOT / "healthy_project", Config())
        self.assertEqual(scan.readme, "README.md")
        self.assertEqual(scan.license_file, "LICENSE")
        self.assertIn("pyproject.toml", scan.dependency_files)
        self.assertIn(".github/workflows/ci.yml", scan.ci_files)

    def test_scan_detects_tests_examples_and_coverage(self):
        scan = scan_project(ROOT / "healthy_project", Config())
        self.assertTrue(scan.test_files)
        self.assertTrue(scan.example_paths)
        self.assertIn("coverage.xml", scan.coverage_files)

    def test_scan_detects_todo_and_dangerous_patterns(self):
        scan = scan_project(ROOT / "risky_project", Config())
        self.assertGreaterEqual(len(scan.todo_hits), 2)
        self.assertGreaterEqual(len(scan.dangerous_hits), 3)

    def test_scan_reads_readme_text(self):
        scan = scan_project(ROOT / "healthy_project", Config())
        self.assertIn("Installation", scan.readme_text)

    def test_ignore_pattern_skips_files(self):
        config = Config(ignore=Config().ignore + ["scripts/**"])
        scan = scan_project(ROOT / "risky_project", config)
        self.assertFalse(any(path.startswith("scripts/") for path in [hit.path for hit in scan.dangerous_hits]))

    def test_max_files_truncates_scan(self):
        config = Config(max_files=1)
        scan = scan_project(ROOT / "healthy_project", config)
        self.assertTrue(scan.truncated)
        self.assertEqual(len(scan.files), 1)

    def test_large_text_file_is_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text("Install usage test config " * 50, encoding="utf-8")
            (root / "big.py").write_text("TODO\n" * 100, encoding="utf-8")
            scan = scan_project(root, Config(max_file_bytes=10))
        self.assertEqual(scan.skipped_large_files, 2)
        self.assertEqual(scan.todo_hits, [])

    def test_discover_single_returns_target(self):
        projects = discover_projects(ROOT / "collection", Config(), mode="single")
        self.assertEqual(projects, [(ROOT / "collection").resolve()])

    def test_discover_collection_returns_project_children(self):
        projects = discover_projects(ROOT / "collection", Config(), mode="collection")
        names = [path.name for path in projects]
        self.assertEqual(names, ["service_a", "service_b"])

    def test_discover_auto_prefers_marker_on_target(self):
        projects = discover_projects(ROOT / "healthy_project", Config(), mode="auto")
        self.assertEqual(projects, [(ROOT / "healthy_project").resolve()])

    def test_load_manifest_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "manifest.txt"
            path.write_text("# comment\nrepo\n", encoding="utf-8")
            projects = load_manifest(path)
        self.assertEqual(projects[0].name, "repo")

    def test_load_manifest_json_list(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "manifest.json"
            path.write_text(json.dumps(["repo-a", {"path": "repo-b"}]), encoding="utf-8")
            projects = load_manifest(path)
        self.assertEqual([item.name for item in projects], ["repo-a", "repo-b"])

    def test_missing_target_raises(self):
        with self.assertRaises(FileNotFoundError):
            discover_projects(ROOT / "missing", Config())


if __name__ == "__main__":
    unittest.main()
