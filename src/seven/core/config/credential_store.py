"""Store provider credentials in the operating system keyring."""

import keyring


class CredentialStore:
    """Manage API keys for individual AI providers."""

    def __init__(self, service_name: str = "S7VEN") -> None:
        self._service_name = service_name

    @staticmethod
    def _normalize_provider(provider: str) -> str:
        if not isinstance(provider, str):
            raise TypeError("Provider must be a string.")
        normalized = provider.strip().casefold()
        if not normalized:
            raise ValueError("Provider cannot be empty.")
        return normalized

    @staticmethod
    def normalize_api_key(api_key: str) -> str:
        """Validate the syntax shared by supported HTTP credential headers."""
        if not isinstance(api_key, str):
            raise ValueError("API key must be a string.")
        normalized = api_key.strip(" ")
        if not normalized or any(not 33 <= ord(char) <= 126 for char in normalized):
            raise ValueError("API key must contain visible ASCII characters without spaces.")
        return normalized

    def get_api_key(self, provider: str) -> str | None:
        """Return the stored API key, if available."""
        account = self._normalize_provider(provider)
        try:
            return keyring.get_password(self._service_name, account)
        except Exception:
            raise RuntimeError("Could not read provider credentials from keyring.") from None

    def set_api_key(self, provider: str, api_key: str) -> None:
        """Save an API key without writing it to application config."""
        account = self._normalize_provider(provider)
        normalized_key = self.normalize_api_key(api_key)
        try:
            keyring.set_password(self._service_name, account, normalized_key)
        except Exception:
            raise RuntimeError("Could not save provider credentials to keyring.") from None

    def delete_api_key(self, provider: str) -> None:
        """Remove a stored API key if one exists."""
        account = self._normalize_provider(provider)
        if self.get_api_key(account) is not None:
            try:
                keyring.delete_password(self._service_name, account)
            except Exception:
                raise RuntimeError("Could not delete provider credentials from keyring.") from None

    def has_api_key(self, provider: str) -> bool:
        """Report whether a key exists without returning it to the UI."""
        return self.get_api_key(provider) is not None