S7VEN v0.3.0 — Module 02, Step 01: Provider Adapter Abstraction

This is an overlay archive. Extract it into the S7VEN repository root.
It contains only the changed/new source and test files.

Changes:
- Adds ProviderAdapterRegistry for provider-id -> adapter-factory mapping.
- Keeps ProviderRegistry unchanged for live provider instances managed by AIEngine.
- Routes initial API-provider construction and configuration reload through the same adapter registry.
- Preserves existing openai_provider and openai_compatible_provider DI entry points.
- Adds focused registry tests and exports the new public API.

Compatibility:
- OpenAI remains a native adapter.
- Unknown API provider IDs use the existing OpenAI-compatible adapter fallback.
- Local runtime creation remains unchanged and is handled separately in Module 03.

Validation performed in the archive workspace:
- Python compileall: PASS for all changed Python files.
- Targeted pytest: BLOCKED during collection because this audit environment does not have
  the project dependencies `openai` and `keyring` installed. This is an environment blocker,
  not a passing test result.

After extraction, run the targeted pytest command in the project's normal virtualenv.
