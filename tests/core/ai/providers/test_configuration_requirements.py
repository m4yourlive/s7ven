"""Tests for provider configuration requirements."""

import pytest

from seven.core.ai.providers.adapter_registry import (
    create_default_provider_adapter_registry,
)
from seven.core.ai.providers.configuration_requirements import (
    ProviderConfigurationRequirements,
)
from seven.core.config.config_schema import AIConfig


def test_default_requirements() -> None:
    requirements = ProviderConfigurationRequirements()

    assert requirements.requires_api_key is True
    assert requirements.requires_base_url is False


@pytest.mark.parametrize("api_key", ["", " ", "   "])
def test_required_api_key_rejects_empty_value(
    api_key: str,
) -> None:
    requirements = ProviderConfigurationRequirements()

    with pytest.raises(ValueError, match="API key cannot be empty"):
        requirements.validate(AIConfig(), api_key)


def test_optional_api_key() -> None:
    requirements = ProviderConfigurationRequirements(
        requires_api_key=False,
    )

    requirements.validate(AIConfig(), "")


def test_required_base_url() -> None:
    requirements = ProviderConfigurationRequirements(
        requires_base_url=True,
    )

    with pytest.raises(ValueError, match="API base URL is missing"):
        requirements.validate(AIConfig(), "test-key")


def test_valid_custom_configuration() -> None:
    requirements = ProviderConfigurationRequirements(
        requires_api_key=True,
        requires_base_url=True,
    )

    config = AIConfig(
        provider="custom",
        model="custom-model",
        api_base_url="https://example.com/v1",
    )

    requirements.validate(config, "test-key")


def test_openai_requirements() -> None:
    registry = create_default_provider_adapter_registry()

    requirements = registry.get_requirements("openai")

    assert requirements.requires_api_key is True
    assert requirements.requires_base_url is False


def test_custom_provider_requirements() -> None:
    registry = create_default_provider_adapter_registry()

    requirements = registry.get_requirements("custom")

    assert requirements.requires_api_key is True
    assert requirements.requires_base_url is True


def test_registry_validates_without_building_adapter() -> None:
    registry = create_default_provider_adapter_registry()

    config = AIConfig(
        provider="custom",
        model="custom-model",
        api_base_url="https://example.com/v1",
    )

    registry.validate_configuration(config, "test-key")


def test_registry_rejects_missing_custom_endpoint() -> None:
    registry = create_default_provider_adapter_registry()

    config = AIConfig(provider="custom")

    with pytest.raises(ValueError, match="API base URL is missing"):
        registry.validate_configuration(config, "test-key")


def test_requirements_reject_invalid_api_key_type() -> None:
    requirements = ProviderConfigurationRequirements()

    with pytest.raises(TypeError, match="API key must be a string"):
        requirements.validate(AIConfig(), None)