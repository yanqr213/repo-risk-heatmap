# Healthy Project

Healthy Project is a small fixture used by repo-risk-heatmap tests. It has enough
project metadata to look like a maintained library without relying on external
services.

## Installation

Install the package in editable mode during local development:

```bash
python -m pip install -e .
```

## Usage

Run the module from Python and call the exported function:

```python
from healthy import add
print(add(1, 2))
```

## Configuration

The fixture has no runtime configuration. In a real repository this section
would document environment variables, feature flags, and deployment settings.

## Testing

Use the standard library test runner:

```bash
python -m unittest discover -s tests
```

## Operations

Continuous integration runs on each pull request. A coverage XML file is
committed here only so scanner tests can exercise coverage parsing.
