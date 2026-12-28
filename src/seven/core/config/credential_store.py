"""Store provider credentials in the operating system keyring."""

import keyring


class CredentialStore:
    """Manage API keys for individual AI providers."""

    def __init__(self, service_name: str = "S7VEN") -> None:
        self._service_name = service_name

    @staticmethod
    def _normalize_provider(provider: str) -> str:
        normalized = provider.strip().lower()
        if not normalized:
            raise ValueError("Provider cannot be empty.")
        return normalized

    def get_api_key(self, provider: str) -> str | None:
        """Return the stored API key, if available."""
        account = self._normalize_provider(provider)
        return keyring.get_password(self._service_name, account)

    def set_api_key(self, provider: str, api_key: str) -> None:
        """Save an API key without writing it to application config."""
        account = self._normalize_provider(provider)
        normalized_key = api_key.strip()
        if not normalized_key:
            raise ValueError("API key cannot be empty.")
        keyring.set_password(self._service_name, account, normalized_key)

    def delete_api_key(self, provider: str) -> None:
        """Remove a stored API key if one exists."""
        account = self._normalize_provider(provider)
        if keyring.get_password(self._service_name, account) is not None:
            keyring.delete_password(self._service_name, account)

    def has_api_key(self, provider: str) -> bool:
        """Report whether a key exists without returning it to the UI."""
        return self.get_api_key(provider) is not None