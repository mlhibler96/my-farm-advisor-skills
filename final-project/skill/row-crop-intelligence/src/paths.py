"""Path resolution shared by the dashboard preparation scripts.

All generated data lives outside the skill checkout. Override the defaults with
environment variables when reusing the workflow on another workspace or farm:

  ROW_CROP_DASHBOARD_DATA       Dashboard data directory (input summaries +
                                compact outputs). Defaults to <skill>/data for
                                local reference runs; never commit its contents.
  DATA_PIPELINE_DATA_ROOT       External My Farm Advisor runtime root (the
                                parent of the data-pipeline directory).
                                Default: /home/coder/my-farm-advisor-runtime.
  ROW_CROP_DASHBOARD_FARM_DIR   Full path to the farm runtime directory. When
                                unset, builds it from the grower/farm slugs.
  ROW_CROP_GROWER_SLUG          Grower slug (default: mo-grower).
  ROW_CROP_FARM_SLUG            Farm slug (default: hibler-farms).
  ROW_CROP_DASHBOARD_OPS_SOURCE Directory of AgFiniti operation .zip exports.
                                Default: <skill>/raw_data/2026_agfiniti.
  ROW_CROP_DASHBOARD_OPS_WORK   Scratch directory used while unpacking zips.
                                Default: /tmp/opencode/ops_work.

The reference implementation targets the 40-field Hibler Farms portfolio and
its 2021-2026 schemas. See GUIDE.md before adapting the file names for another
farm's runtime tables.
"""
from __future__ import annotations

import os
from pathlib import Path

# Skill root: final-project/skill/row-crop-intelligence/
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Dashboard data directory (compact dashboard-ready files).
DATA_DIR = Path(
    os.environ.get("ROW_CROP_DASHBOARD_DATA", str(PROJECT_ROOT / "data"))
).expanduser().resolve()

# My Farm Advisor external runtime tree.
_DATA_ROOT = Path(
    os.environ.get("DATA_PIPELINE_DATA_ROOT", "/home/coder/my-farm-advisor-runtime")
).expanduser()
RUNTIME_ROOT = _DATA_ROOT / "data-pipeline" if _DATA_ROOT.name != "data-pipeline" else _DATA_ROOT

_GROWER_SLUG = os.environ.get("ROW_CROP_GROWER_SLUG", "mo-grower")
_FARM_SLUG = os.environ.get("ROW_CROP_FARM_SLUG", "hibler-farms")
FARM_DIR = Path(
    os.environ.get(
        "ROW_CROP_DASHBOARD_FARM_DIR",
        str(RUNTIME_ROOT / "growers" / _GROWER_SLUG / "farms" / _FARM_SLUG),
    )
).expanduser()

# Raw AgFiniti operation exports (runtime uploads, never committed).
OPS_SOURCE_DIR = Path(
    os.environ.get(
        "ROW_CROP_DASHBOARD_OPS_SOURCE",
        str(PROJECT_ROOT / "raw_data" / "2026_agfiniti"),
    )
).expanduser()

# Scratch directory for unzipping operation shapefiles during preparation.
OPS_WORK_DIR = Path(
    os.environ.get("ROW_CROP_DASHBOARD_OPS_WORK", "/tmp/opencode/ops_work")
).expanduser()
