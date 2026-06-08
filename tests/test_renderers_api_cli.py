import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from repo_risk_heatmap.api import analyze, analyze_manifest, scan_path
from repo_risk_heatmap.cli import main
from repo_risk_heatmap.config import Config
from repo_risk_heatmap.renderers import render_html, render_json, render_markdown


ROOT = Path(__file__).parent / "fixtures"
PROJECT_ROOT = Path(__file__).resolve().parents[1]


class RendererApiCliTests(unittest.TestCase):
    def test_scan_path_returns_report(self):
        report = scan_path(ROOT / "healthy_project", Config(), mode="single")
        self.assertEqual(len(report.projects), 1)

    def test_analyze_loads_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            config_path = Path(tmp) / "config.json"
            config_path.write_text(json.dumps({"readme_min_chars": 10}), encoding="utf-8")
            report = analyze(ROOT / "healthy_project", config_path=config_path, mode="single")
        self.assertEqual(len(report.projects), 1)

    def test_analyze_manifest_reads_repositories(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = Path(tmp) / "manifest.json"
            manifest.write_text(
                json.dumps({"repositories": [str(ROOT / "healthy_project"), str(ROOT / "risky_project")]}),
                encoding="utf-8",
            )
            report = analyze_manifest(manifest, Config())
        self.assertEqual(len(report.projects), 2)

    def test_render_json_is_parseable(self):
        report = scan_path(ROOT / "healthy_project", Config(), mode="single")
        data = json.loads(render_json(report))
        self.assertEqual(data["summary"]["project_count"], 1)

    def test_render_markdown_contains_heatmap(self):
        report = scan_path(ROOT / "healthy_project", Config(), mode="single")
        markdown = render_markdown(report)
        self.assertIn("## Heatmap", markdown)
        self.assertIn("healthy_project", markdown)

    def test_render_html_contains_table(self):
        report = scan_path(ROOT / "healthy_project", Config(), mode="single")
        html = render_html(report)
        self.assertIn("<table>", html)
        self.assertIn("Repo Risk Heatmap", html)

    def test_report_summary_highest_risk(self):
        report = scan_path(ROOT, Config(), mode="collection")
        self.assertIsNotNone(report.summary["highest_risk"])

    def test_cli_main_writes_output_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "report.json"
            code = main([str(ROOT / "healthy_project"), "--mode", "single", "--format", "json", "-o", str(out)])
            data = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(code, 0)
        self.assertEqual(data["summary"]["project_count"], 1)

    def test_cli_fail_above_returns_threshold_exit_code(self):
        code = main([str(ROOT / "risky_project"), "--mode", "single", "--fail-above", "10"])
        self.assertEqual(code, 2)

    def test_cli_weight_override_accepts_dimension(self):
        code = main([str(ROOT / "healthy_project"), "--mode", "single", "--weight", "ci=30", "--format", "json"])
        self.assertEqual(code, 0)

    def test_cli_invalid_weight_returns_error(self):
        code = main([str(ROOT / "healthy_project"), "--weight", "broken"])
        self.assertEqual(code, 1)

    def test_cli_module_invocation_outputs_json(self):
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "repo_risk_heatmap",
                str(ROOT / "healthy_project"),
                "--mode",
                "single",
                "--format",
                "json",
            ],
            cwd=str(PROJECT_ROOT),
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('"projects"', result.stdout)

    def test_cli_manifest_option(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = Path(tmp) / "manifest.txt"
            manifest.write_text(str(ROOT / "healthy_project") + "\n", encoding="utf-8")
            code = main(["--manifest", str(manifest), "--format", "markdown"])
        self.assertEqual(code, 0)

    def test_html_escapes_project_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "a&b"
            root.mkdir()
            (root / "README.md").write_text("Install usage test config " * 40, encoding="utf-8")
            report = scan_path(root, Config(), mode="single")
            html = render_html(report)
        self.assertIn("a&amp;b", html)


if __name__ == "__main__":
    unittest.main()
