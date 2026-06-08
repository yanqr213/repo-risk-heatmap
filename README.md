# repo-risk-heatmap

`repo-risk-heatmap` 是一个 DevTools / 运维质量工具，用来扫描单个源码目录、多仓库集合或仓库清单，并生成项目风险评分与 Markdown / JSON / HTML 热力图报告。它特别适合维护多项目、多仓库、agent 生成项目集合的开发者：你可以快速看出哪些仓库缺测试、没 CI、文档薄弱、许可证缺失、依赖声明不完整，或者藏着 TODO 与危险命令模式。

项目优先使用 Python 标准库实现，没有运行时外部依赖；提供 CLI，也提供可导入 API；兼容 Python 3.9+。

## 适用场景

- 扫描一个 monorepo、项目归档目录或 agent 批量生成的项目集合。
- 在 CI 中为新仓库或 PR 做质量门禁。
- 为运维接手、项目收编、技术债盘点生成可读报告。
- 在发布前检查 README、LICENSE、示例、依赖声明和 CI 是否齐全。
- 用 JSON 输出接入自有仪表盘或自动化流程。

## 安装

从源码安装：

```bash
python -m pip install -e .
```

直接运行模块：

```bash
python -m repo_risk_heatmap --help
```

安装后运行命令：

```bash
repo-risk-heatmap --help
```

## CLI

扫描当前目录，输出 Markdown：

```bash
repo-risk-heatmap .
```

扫描一个仓库集合目录，每个直接子目录作为一个项目：

```bash
repo-risk-heatmap ./repos --mode collection --format markdown
```

输出 JSON：

```bash
repo-risk-heatmap ./repos --mode collection --format json -o risk-report.json
```

输出 HTML：

```bash
repo-risk-heatmap ./repos --mode collection --format html -o risk-report.html
```

使用仓库清单：

```bash
repo-risk-heatmap --manifest examples/manifest.json --format html -o report.html
```

风险门禁：任一项目评分大于等于阈值时退出码为 `2`：

```bash
repo-risk-heatmap ./repos --mode collection --fail-above 70
```

临时覆盖权重或忽略规则：

```bash
repo-risk-heatmap ./repos --weight hygiene=30 --ignore "tmp/**"
```

### 退出码

| 退出码 | 含义 |
| ---: | --- |
| 0 | 扫描成功，未触发风险阈值 |
| 1 | 参数、配置、文件系统或渲染错误 |
| 2 | 扫描成功，但至少一个项目达到 `fail_above` 阈值 |

## 可导入 API

```python
from repo_risk_heatmap import Config, scan_path, render_markdown

config = Config(fail_above=70)
report = scan_path("./repos", config=config, mode="collection")
print(render_markdown(report))
```

清单扫描：

```python
from repo_risk_heatmap import analyze_manifest, render_json

report = analyze_manifest("examples/manifest.json")
json_text = render_json(report)
```

核心对象：

- `Config`: 权重、忽略规则、阈值和扫描上限。
- `RiskReport`: 完整报告，包含 `summary` 和多个 `ProjectReport`。
- `ProjectReport`: 单项目总分、等级、维度分和发现项。
- `DimensionScore`: 单维度 0-100 风险分、权重、证据和发现。

## 评分维度

分数范围是 `0-100`，越高表示风险越高。总分是各维度按权重计算的加权平均。

| 维度 | 默认权重 | 信号 |
| --- | ---: | --- |
| coverage | 15 | 测试文件、`coverage.xml`、`lcov.info`、`.coverage` |
| ci | 15 | GitHub Actions、GitLab CI、Jenkins、CircleCI 等配置 |
| recency | 10 | 最近扫描文件修改时间，判断项目是否长期沉寂 |
| dependencies | 12 | `pyproject.toml`、`package.json`、`go.mod` 等依赖声明和 lock 文件 |
| readme | 12 | README 是否存在、长度是否足够、安装/使用/测试/配置信息是否完整 |
| license | 10 | `LICENSE` / `COPYING` 是否存在 |
| examples | 8 | `examples`、`samples`、`demo` 等示例目录或文件 |
| hygiene | 18 | TODO/FIXME/HACK/XXX、`rm -rf`、`curl | sh`、`sudo`、`chmod 777`、`exec()` 等风险模式 |

等级：

| 等级 | 分数 |
| --- | --- |
| A | `< 20` |
| B | `20-39.99` |
| C | `40-59.99` |
| D | `60-79.99` |
| E | `>= 80` |

## 配置

运行时配置使用 JSON。示例见 `repo-risk-heatmap.example.json`：

```json
{
  "weights": {
    "coverage": 15,
    "ci": 15,
    "recency": 10,
    "dependencies": 12,
    "readme": 12,
    "license": 10,
    "examples": 8,
    "hygiene": 18
  },
  "ignore": [
    ".git/**",
    "__pycache__/**",
    "node_modules/**",
    "dist/**",
    "build/**"
  ],
  "stale_days": 180,
  "quiet_days": 90,
  "readme_min_chars": 600,
  "fail_above": 70
}
```

使用配置文件：

```bash
repo-risk-heatmap ./repos --mode collection --config repo-risk-heatmap.example.json
```

常用字段：

- `weights`: 八个评分维度的权重，不要求总和为 100，工具会自动归一化。
- `ignore`: glob 忽略规则，支持类似 `node_modules/**` 的目录模式。
- `collection_markers`: 用于识别项目根目录的标记文件或目录。
- `stale_days`: 超过该天数视为明显陈旧。
- `quiet_days`: 超过该天数视为近期沉寂。
- `max_files`: 每个项目最多扫描文件数，防止超大目录拖垮流程。
- `max_file_bytes`: 单个文本文件读取上限。
- `fail_above`: 任一项目达到该分数时 CLI 返回退出码 `2`。

## 仓库清单

JSON 清单：

```json
{
  "repositories": [
    { "path": "../tests/fixtures/healthy_project" },
    { "path": "../tests/fixtures/risky_project" }
  ]
}
```

文本清单：

```text
# comments are ignored
../tests/fixtures/healthy_project
../tests/fixtures/risky_project
```

相对路径会基于清单文件所在目录解析。

## 样例报告

Markdown 热力图示例：

```markdown
| Project | Score | Grade | Coverage | CI | Readme | Hygiene |
| --- | ---: | --- | --- | --- | --- | --- |
| risky_project | 77.15 | D | 95 critical | 90 critical | 90 critical | 85 critical |
| healthy_project | 8.60 | A | 10 low | 10 low | 10 low | 5 low |
```

JSON 输出包含 `summary`、`projects`、每个维度的 `evidence` 和 `findings`，适合接入仪表盘。

HTML 输出是单文件报告，可直接作为 CI artifact 下载查看。

## CI 集成

GitHub Actions 示例：

```yaml
name: Repo Risk

on:
  pull_request:
  push:

jobs:
  risk:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: python -m pip install -e .
      - run: repo-risk-heatmap . --mode single --format markdown --fail-above 70
```

生成 artifact：

```yaml
      - run: repo-risk-heatmap . --mode single --format html -o repo-risk-report.html
      - uses: actions/upload-artifact@v4
        with:
          name: repo-risk-report
          path: repo-risk-report.html
```

## 开发指南

运行测试：

```bash
python -m unittest discover -s tests
```

CLI smoke test：

```bash
python -m repo_risk_heatmap tests/fixtures --mode collection --format json --fail-above 100
```

项目结构：

```text
repo_risk_heatmap/
  api.py        # 可导入 API
  cli.py        # 命令行入口
  config.py     # 配置加载与校验
  scanner.py    # 文件系统扫描与信号提取
  scoring.py    # 风险规则与加权评分
  renderers.py  # JSON / Markdown / HTML 输出
tests/
  fixtures/     # 健康/风险项目夹具
  test_*.py     # 标准库 unittest 测试
```

设计原则：

- 不读取真实 token，不发送网络请求，不依赖外部服务。
- 评分规则保持可解释，每个维度都输出证据和发现项。
- 标准库优先，方便在受限 CI 和运维环境中运行。
- CLI 和 API 共享同一套扫描与评分逻辑，避免报告口径分裂。

## English

`repo-risk-heatmap` is a DevTools and operations quality utility for scanning one repository, a directory of many repositories, or a manifest of repository paths. It produces Markdown, JSON, and HTML heatmap reports that highlight project risk across testing, coverage, CI, recency, dependency declarations, README completeness, license presence, examples, TODO markers, and potentially dangerous command patterns.

The project is implemented with the Python standard library first, has no runtime third-party dependencies, exposes both a CLI and importable API, and supports Python 3.9+.

### Installation

```bash
python -m pip install -e .
repo-risk-heatmap --help
```

### CLI

Scan one project:

```bash
repo-risk-heatmap . --mode single
```

Scan a collection of repositories:

```bash
repo-risk-heatmap ./repos --mode collection --format html -o report.html
```

Scan a manifest:

```bash
repo-risk-heatmap --manifest examples/manifest.json --format json -o report.json
```

Use a risk gate:

```bash
repo-risk-heatmap ./repos --mode collection --fail-above 70
```

Exit codes are `0` for success, `1` for runtime/configuration errors, and `2` when at least one project reaches the configured risk threshold.

### API

```python
from repo_risk_heatmap import Config, scan_path, render_html

report = scan_path("./repos", config=Config(fail_above=70), mode="collection")
html = render_html(report)
```

### Scoring

Scores are `0-100`; higher means higher risk. The total project score is a weighted average of these dimensions:

- `coverage`: tests and coverage files.
- `ci`: CI configuration.
- `recency`: latest scanned file modification time.
- `dependencies`: dependency declarations and lock files.
- `readme`: README presence and completeness.
- `license`: license file presence.
- `examples`: examples, samples, or demos.
- `hygiene`: TODO/FIXME/HACK markers and dangerous command patterns.

### Configuration

Runtime configuration is JSON. Use `repo-risk-heatmap.example.json` as a starting point:

```bash
repo-risk-heatmap ./repos --mode collection --config repo-risk-heatmap.example.json
```

Weights are normalized automatically, ignore rules are glob patterns, and `fail_above` controls the CLI risk gate.

### CI

```yaml
- uses: actions/checkout@v4
- uses: actions/setup-python@v5
  with:
    python-version: "3.12"
- run: python -m pip install -e .
- run: repo-risk-heatmap . --mode single --fail-above 70
```

### Development

```bash
python -m unittest discover -s tests
python -m repo_risk_heatmap tests/fixtures --mode collection --format json --fail-above 100
```

The test suite uses `unittest` and fixture repositories under `tests/fixtures`.
