# Apno

<p align="center">
  <img src="apno/assets/images/logo.svg" alt="Apno Logo" width="200">
</p>

A cross-platform apnea and breath-holding training app built with Python and Kivy.

[![uv](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/uv/main/assets/badge/v0.json)](https://github.com/astral-sh/uv)
[![Python Kivy](https://img.shields.io/badge/Python-Kivy-555555?logo=python&logoColor=white&labelColor=555555&color=8b5cf6)](https://kivy.org/)

## Features

- **CO2 Tables** - Fixed hold time with decreasing rest periods to build CO2 tolerance
- **O2 Tables** - Increasing hold time with fixed rest periods (safely capped at 80% PB) to build hypoxia tolerance
- **Free Hold** - Static timer with contraction logging, Blind-Hold mode, optional prep countdown, milestones, and recovery breathing
- **Contraction Tables** - Wonka and No-Contraction (NC) tables driven directly by your body's first contraction
- **Guided Breathe-Up Pacer** - Animated breathing orb (4:8 Relax, 4-4-4-4 Box, 5:5 Coherent, Tidal)
- **Custom Tables & Presets** - Warm-Up, Box, Pyramid, One-Breath presets plus a custom table builder
- **Progress & Phase Analytics** - All-mode Personal Bests, interactive heatmap, hold progression chart, and Easy vs. Struggle phase analysis
- **Night Dive Dark Mode & Haptics** - Eyes-closed, low-glare training experience with JSON/CSV export & backup restore

## Development

### Setup

```bash
# Install development dependencies
uv sync --group dev

# Install pre-commit hooks
uv run pre-commit install
```

### Running in Development Mode

Development mode stores the database in the project directory instead of the system data directory:

```bash
uv run --env-file .env.development apno
```

Or set the environment variable manually:

```bash
APNO_DEV=1 uv run apno
```

### Code quality

```bash
uv run ruff check .
```

```bash
uv run ruff format .
```

### Tests

```bash
uv run --group test pytest
```

### Versioning

The single source of truth for the app version is `apno/__init__.py`:

```python
__version__ = "0.3.1"
```

The version script updates all files that reference it (`apno/__init__.py`,
`pyproject.toml`, `buildozer.spec`):

```bash
# Get current version
python scripts/version.py get

# Set a specific version
python scripts/version.py set 0.3.0

# Bump patch/minor/major
python scripts/version.py bump patch
python scripts/version.py bump minor
python scripts/version.py bump major
```

After bumping, run `uv lock` to sync the lockfile.

