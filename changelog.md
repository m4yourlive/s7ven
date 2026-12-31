# Changelog

All notable changes to S7VEN will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.3.0]

### Added
- Native Gemini and xAI Grok, custom OpenAI-compatible endpoints, and local llama.cpp support.
- Model discovery, connection tests, and capability indicators in AI Configuration.
- Personality presets, assistant aliases, response style, and custom instructions.
- Credential replacement and removal through the system keyring.

### Changed
- Standardized AI Configuration control typography and spacing.
- Added Windows build checks for the Piper asset and installer SHA-256.

## [0.1.0]

### Added
- Windows desktop application with a unified AI workspace.
- Conversation management and persistent memory.
- AI provider integration with OpenAI and local Ollama support.
- Voice input and speech output.
- Agent tools, execution policies, and user confirmation workflows.
- System tray integration and desktop application lifecycle management.
- Windows installer with update and uninstall support.
- Preservation of user data during application updates and removal.

[Unreleased]: https://github.com/m4yourlive/s7ven/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/m4yourlive/s7ven/releases/tag/v0.1.0