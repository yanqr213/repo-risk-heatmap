"""JSON, Markdown, and HTML renderers."""

from __future__ import annotations

import html
import json
from typing import Iterable, List

from .config import DIMENSION_NAMES
from .models import ProjectReport, RiskReport


def render_json(report: RiskReport, pretty: bool = True) -> str:
    if pretty:
        return json.dumps(report.to_dict(), ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    return json.dumps(report.to_dict(), ensure_ascii=False, separators=(",", ":")) + "\n"


def render_markdown(report: RiskReport) -> str:
    lines: List[str] = []
    summary = report.summary
    lines.append("# Repo Risk Heatmap")
    lines.append("")
    lines.append(f"- Generated at: `{report.generated_at}`")
    lines.append(f"- Root: `{report.root}`")
    lines.append(f"- Projects: `{summary['project_count']}`")
    lines.append(f"- Average score: `{summary['average_score']}`")
    lines.append(f"- Highest risk: `{summary['highest_risk'] or 'n/a'}`")
    lines.append("")
    lines.append("## Heatmap")
    lines.append("")
    header = ["Project", "Score", "Grade"] + [name.title() for name in DIMENSION_NAMES]
    lines.append("| " + " | ".join(header) + " |")
    lines.append("| " + " | ".join(["---"] * len(header)) + " |")
    for project in sorted(report.projects, key=lambda item: item.score, reverse=True):
        row = [
            _escape_md(project.name),
            f"{project.score:.2f}",
            project.grade,
        ]
        for name in DIMENSION_NAMES:
            score = project.dimensions[name]
            row.append(f"{score.score:.0f} {_risk_symbol(score.score)}")
        lines.append("| " + " | ".join(row) + " |")
    lines.append("")
    lines.append("## Findings")
    lines.append("")
    if not report.projects:
        lines.append("No projects were scanned.")
    for project in sorted(report.projects, key=lambda item: item.score, reverse=True):
        lines.append(f"### {project.name} ({project.score:.2f}, {project.grade})")
        project_findings = project.findings[:12]
        if not project_findings:
            lines.append("")
            lines.append("No findings.")
            lines.append("")
            continue
        lines.append("")
        for finding in project_findings:
            location = f" `{finding.path}`" if finding.path else ""
            lines.append(
                f"- **{finding.severity}** `{finding.rule}`{location}: {_escape_md(finding.message)}"
            )
        if len(project.findings) > len(project_findings):
            lines.append(f"- ... {len(project.findings) - len(project_findings)} more findings")
        lines.append("")
    lines.append("## Scoring")
    lines.append("")
    lines.append("Scores are 0-100 where higher means higher risk. The total score is a weighted average.")
    lines.append("")
    lines.append("| Dimension | Weight | Meaning |")
    lines.append("| --- | ---: | --- |")
    meanings = {
        "coverage": "Test and coverage signal",
        "ci": "Continuous integration configuration",
        "recency": "Recent file modification signal",
        "dependencies": "Dependency declaration and lock signal",
        "readme": "README completeness",
        "license": "License presence",
        "examples": "Examples, samples, or demos",
        "hygiene": "TODO/FIXME/HACK and dangerous command patterns",
    }
    normalized = report.config.get("weights", {})
    for name in DIMENSION_NAMES:
        lines.append(f"| {name} | {normalized.get(name, '')} | {meanings[name]} |")
    return "\n".join(lines).rstrip() + "\n"


def render_html(report: RiskReport) -> str:
    rows = "\n".join(_project_row(project) for project in sorted(report.projects, key=lambda item: item.score, reverse=True))
    cards = "\n".join(_finding_card(project) for project in sorted(report.projects, key=lambda item: item.score, reverse=True))
    summary = report.summary
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Repo Risk Heatmap</title>
  <style>
    :root {{
      color-scheme: light;
      --bg: #f7f8fa;
      --panel: #ffffff;
      --text: #17202a;
      --muted: #5d6673;
      --line: #d7dce2;
      --low: #3a9d62;
      --mid: #d09a27;
      --high: #d7514d;
      --critical: #9b2f56;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
    }}
    header {{
      padding: 28px 24px 18px;
      border-bottom: 1px solid var(--line);
      background: var(--panel);
    }}
    main {{ max-width: 1180px; margin: 0 auto; padding: 24px; }}
    h1 {{ margin: 0 0 8px; font-size: 30px; letter-spacing: 0; }}
    h2 {{ margin: 28px 0 12px; font-size: 20px; letter-spacing: 0; }}
    .meta {{ color: var(--muted); display: flex; flex-wrap: wrap; gap: 14px; }}
    .stats {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 12px; margin: 18px 0; }}
    .stat {{ background: var(--panel); border: 1px solid var(--line); border-radius: 8px; padding: 14px; }}
    .stat strong {{ display: block; font-size: 24px; }}
    .table-wrap {{ overflow-x: auto; background: var(--panel); border: 1px solid var(--line); border-radius: 8px; }}
    table {{ border-collapse: collapse; min-width: 980px; width: 100%; }}
    th, td {{ padding: 10px 12px; text-align: left; border-bottom: 1px solid var(--line); font-size: 14px; }}
    th {{ background: #eef1f4; color: #26313d; position: sticky; top: 0; }}
    .cell {{ color: white; font-weight: 700; border-radius: 4px; padding: 4px 7px; display: inline-block; min-width: 44px; text-align: center; }}
    .low {{ background: var(--low); }}
    .mid {{ background: var(--mid); }}
    .high {{ background: var(--high); }}
    .critical {{ background: var(--critical); }}
    .finding {{ background: var(--panel); border: 1px solid var(--line); border-radius: 8px; padding: 14px; margin: 12px 0; }}
    .finding h3 {{ margin: 0 0 8px; font-size: 16px; }}
    .finding ul {{ margin: 8px 0 0 18px; padding: 0; }}
    code {{ background: #eef1f4; border-radius: 4px; padding: 2px 4px; }}
    footer {{ color: var(--muted); font-size: 13px; padding: 28px 24px; text-align: center; }}
  </style>
</head>
<body>
  <header>
    <h1>Repo Risk Heatmap</h1>
    <div class="meta">
      <span>生成时间: <code>{html.escape(report.generated_at)}</code></span>
      <span>根目录: <code>{html.escape(report.root)}</code></span>
    </div>
  </header>
  <main>
    <section class="stats" aria-label="summary">
      <div class="stat"><span>项目数</span><strong>{summary["project_count"]}</strong></div>
      <div class="stat"><span>平均风险</span><strong>{summary["average_score"]}</strong></div>
      <div class="stat"><span>最高风险</span><strong>{summary["max_score"]}</strong></div>
      <div class="stat"><span>最高风险项目</span><strong>{html.escape(str(summary["highest_risk"] or "n/a"))}</strong></div>
    </section>
    <h2>热力图</h2>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Project</th><th>Score</th><th>Grade</th>
            {''.join(f'<th>{html.escape(name.title())}</th>' for name in DIMENSION_NAMES)}
          </tr>
        </thead>
        <tbody>
          {rows}
        </tbody>
      </table>
    </div>
    <h2>关键发现</h2>
    {cards or '<p>No projects were scanned.</p>'}
  </main>
  <footer>Scores are 0-100 where higher means higher risk.</footer>
</body>
</html>
"""


def _project_row(project: ProjectReport) -> str:
    cells = []
    for name in DIMENSION_NAMES:
        score = project.dimensions[name].score
        cells.append(
            f'<td><span class="cell {_risk_class(score)}">{score:.0f}</span></td>'
        )
    return (
        "<tr>"
        f"<td>{html.escape(project.name)}</td>"
        f"<td>{project.score:.2f}</td>"
        f"<td>{html.escape(project.grade)}</td>"
        + "".join(cells)
        + "</tr>"
    )


def _finding_card(project: ProjectReport) -> str:
    findings = project.findings[:10]
    if not findings:
        items = "<li>No findings.</li>"
    else:
        rendered = []
        for finding in findings:
            path = f" <code>{html.escape(finding.path)}</code>" if finding.path else ""
            rendered.append(
                "<li>"
                f"<strong>{html.escape(finding.severity)}</strong> "
                f"<code>{html.escape(finding.rule)}</code>{path}: "
                f"{html.escape(finding.message)}"
                "</li>"
            )
        if len(project.findings) > len(findings):
            rendered.append(f"<li>{len(project.findings) - len(findings)} more findings...</li>")
        items = "\n".join(rendered)
    return (
        '<section class="finding">'
        f"<h3>{html.escape(project.name)} ({project.score:.2f}, {html.escape(project.grade)})</h3>"
        f"<ul>{items}</ul>"
        "</section>"
    )


def _risk_symbol(score: float) -> str:
    if score < 30:
        return "low"
    if score < 60:
        return "mid"
    if score < 80:
        return "high"
    return "critical"


def _risk_class(score: float) -> str:
    return _risk_symbol(score)


def _escape_md(value: str) -> str:
    return value.replace("\\", "\\\\").replace("|", "\\|")
