"""Tests for the operating system credential store."""

from unittest.mock import patch

import pytest

from seven.core.config import CredentialStore


@pytest.fixture
def store():
    return CredentialStore()


@pytest.fixture
def keyring_mock():
    with patch("seven.core.config.credential_store.keyring") as mock:
        yield mock


def test_get_api_key(store, keyring_mock):
    keyring_mock.get_password.return_value = "test-key"

    assert store.get_api_key(" OpenAI ") == "test-key"
    keyring_mock.get_password.assert_called_once_with("S7VEN", "openai")


def test_get_missing_api_key(store, keyring_mock):
    keyring_mock.get_password.return_value = None

    assert store.get_api_key("openai") is None


def test_set_api_key(store, keyring_mock):
    store.set_api_key(" OpenAI ", " test-key ")

    keyring_mock.set_password.assert_called_once_with(
        "S7VEN", "openai", "test-key"
    )


def test_reject_empty_api_key(store, keyring_mock):
    with pytest.raises(ValueError, match="API key"):
        store.set_api_key("openai", "   ")

    keyring_mock.set_password.assert_not_called()


def test_reject_empty_provider(store, keyring_mock):
    with pytest.raises(ValueError, match="Provider"):
        store.get_api_key("   ")

    keyring_mock.get_password.assert_not_called()


def test_delete_existing_api_key(store, keyring_mock):
    keyring_mock.get_password.return_value = "test-key"

    store.delete_api_key("openai")

    keyring_mock.delete_password.assert_called_once_with("S7VEN", "openai")


def test_delete_missing_api_key(store, keyring_mock):
    keyring_mock.get_password.return_value = None

    store.delete_api_key("openai")

    keyring_mock.delete_password.assert_not_called()


@pytest.mark.parametrize("key, expected", [("test-key", True), (None, False)])
def test_has_api_key(store, keyring_mock, key, expected):
    keyring_mock.get_password.return_value = key

    assert store.has_api_key("openai") is expected


def test_custom_service_name(keyring_mock):
    store = CredentialStore(service_name="S7VEN Test")
    store.set_api_key("openai", "test-key")

    keyring_mock.set_password.assert_called_once_with(
        "S7VEN Test", "openai", "test-key"
    )