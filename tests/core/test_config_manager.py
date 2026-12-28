
import pytest

from seven.core.config import (
    AppConfig,
    ConfigurationFileNotFoundError,
    ConfigurationManager,
    ConfigurationValidationError,
)

import pytest
import yaml
import os

@pytest.fixture(autouse=True)
def isolate_ai_environment(monkeypatch):
    """Prevent host AI environment variables from affecting tests."""
    for name in tuple(os.environ):
        if name.startswith("SEVEN_AI__"):
            monkeypatch.delenv(name)


def create_config(tmp_path, content):
    config_file = tmp_path / "app.yaml"
    config_file.write_text(content, encoding="utf-8")
    return config_file


def test_load_yaml_configuration(tmp_path):
    config_file = create_config(
        tmp_path,
        """
app:
  name: Seven
runtime:
  debug: true
ai:
  provider: openai
""",
    )

    manager = ConfigurationManager(
        config_path=config_file,
        schema=AppConfig,
    )

    config = manager.load()

    assert config.app.name == "Seven"
    assert config.runtime.debug is True
    assert config.ai.provider == "openai"


def test_environment_override(tmp_path, monkeypatch):
    config_file = create_config(
        tmp_path,
        """
ai:
  provider: openai
  model: default-model
""",
    )

    monkeypatch.setenv(
        "SEVEN_AI__PROVIDER",
        "gemini",
    )

    manager = ConfigurationManager(
        config_path=config_file,
        schema=AppConfig,
    )

    config = manager.load()

    assert config.ai.provider == "gemini"
    assert config.ai.model == "default-model"


def test_dot_notation_get(tmp_path):
    config_file = create_config(
        tmp_path,
        """
app:
  name: Seven
""",
    )

    manager = ConfigurationManager(
        config_path=config_file,
        schema=AppConfig,
    )

    manager.load()

    assert manager.get("app.name") == "Seven"
    assert manager.get("ai.provider") == "openai"
    assert manager.get("unknown.key", "fallback") == "fallback"


def test_invalid_configuration(tmp_path):
    config_file = create_config(
        tmp_path,
        """
ai:
  request_timeout: -10
""",
    )

    manager = ConfigurationManager(
        config_path=config_file,
        schema=AppConfig,
    )

    with pytest.raises(ConfigurationValidationError):
        manager.load()


def test_missing_file(tmp_path):
    manager = ConfigurationManager(
        config_path=tmp_path / "missing.yaml",
        schema=AppConfig,
    )

    with pytest.raises(ConfigurationFileNotFoundError):
        manager.load()


def test_reload_configuration(tmp_path):
    config_file = create_config(
        tmp_path,
        """
app:
  name: Seven
""",
    )

    manager = ConfigurationManager(
        config_path=config_file,
        schema=AppConfig,
    )

    manager.load()

    config_file.write_text(
        "app:\n  name: Seven Updated\n",
        encoding="utf-8",
    )

    updated = manager.reload()

    assert updated.app.name == "Seven Updated"

def test_save_ai_configuration_preserves_other_settings(
    config_manager,
    config_path,
):
    config_manager.save_ai_configuration({
        "mode": "api",
        "provider": "openrouter",
        "model": "test-model",
    })

    with config_path.open("r", encoding="utf-8") as file:
        data = yaml.safe_load(file)

    assert data["ai"]["mode"] == "api"
    assert data["ai"]["provider"] == "openrouter"
    assert data["ai"]["model"] == "test-model"
    assert data["runtime"] is not None


def test_save_ai_configuration_rejects_api_key(config_manager):
    with pytest.raises(ValueError, match="API keys"):
        config_manager.save_ai_configuration({
            "provider": "openai",
            "api_key": "secret",
        })


def test_save_ai_configuration_preserves_other_settings(tmp_path):
    config_file = create_config(
        tmp_path,
        """
app:
  name: Seven
runtime:
  debug: true
  auto_start: false
ai:
  provider: openai
  model: old-model
""",
    )

    manager = ConfigurationManager(
        config_path=config_file,
        schema=AppConfig,
    )

    manager.load()

    manager.save_ai_configuration({
        "mode": "api",
        "provider": "openrouter",
        "model": "test-model",
    })

    with config_file.open("r", encoding="utf-8") as file:
        data = yaml.safe_load(file)

    assert data["ai"]["mode"] == "api"
    assert data["ai"]["provider"] == "openrouter"
    assert data["ai"]["model"] == "test-model"
    assert data["runtime"]["debug"] is True
    assert data["app"]["name"] == "Seven"


def test_save_ai_configuration_rejects_api_key(tmp_path):
    config_file = create_config(
        tmp_path,
        """
ai:
  provider: openai
""",
    )

    manager = ConfigurationManager(
        config_path=config_file,
        schema=AppConfig,
    )

    manager.load()

    with pytest.raises(ValueError, match="API keys"):
        manager.save_ai_configuration({
            "provider": "openai",
            "api_key": "secret",
        })

def test_validate_ai_updates_does_not_modify_active_configuration(tmp_path):
    config_file = create_config(
        tmp_path,
        """
ai:
  mode: api
  provider: openai
  model: old-model
""",
    )

    manager = ConfigurationManager(
        config_path=config_file,
        schema=AppConfig,
    )
    manager.load()

    validated = manager.validate_ai_updates({
        "provider": "openrouter",
        "model": "new-model",
    })

    assert validated["provider"] == "openrouter"
    assert validated["model"] == "new-model"

    # Active configuration must remain unchanged.
    assert manager.config.ai.provider == "openai"
    assert manager.config.ai.model == "old-model"


def test_validate_ai_updates_rejects_api_key(tmp_path):
    config_file = create_config(
        tmp_path,
        """
ai:
  provider: openai
""",
    )

    manager = ConfigurationManager(
        config_path=config_file,
        schema=AppConfig,
    )
    manager.load()

    with pytest.raises(ValueError, match="API keys"):
        manager.validate_ai_updates({
            "api_key": "secret",
        })

