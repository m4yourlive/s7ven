"""Ensure versioned release surfaces agree with the package metadata."""

import re
import tomllib
from pathlib import Path

import yaml

from seven.core.config.config_schema import AppIdentityConfig
from seven.gui.bridge import FrontendBridge

ROOT = Path(__file__).resolve().parents[1]


def test_release_version_is_consistent():
    package = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    version = package["project"]["version"]
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    locked_version = next(item["version"] for item in lock["package"] if item["name"] == "seven")
    config = yaml.safe_load((ROOT / "configs/app.yaml").read_text(encoding="utf-8"))
    installer = (ROOT / "S7VEN.iss").read_text(encoding="utf-8")
    workflow = (ROOT / ".github/workflows/build-windows.yml").read_text(encoding="utf-8")
    html = (ROOT / "src/seven/gui/frontend/index.html").read_text(encoding="utf-8")
    metadata = (ROOT / "src/seven.egg-info/PKG-INFO").read_text(encoding="utf-8")

    assert version == locked_version == AppIdentityConfig().version
    assert config["app"]["version"] == FrontendBridge().get_app_info()["version"] == version
    assert f'#define MyAppVersion "{version}"' in installer
    assert f"name: S7VEN-Windows-x64-v{version}" in workflow
    assert f"Version: {version}\n" in metadata
    stamps = re.findall(
        r"(?:S7VEN v|SYSTEM / |BUILD |MEMORY / |S7VEN / )(\d+\.\d+\.\d+)", html
    )
    assert stamps == [version] * 5
