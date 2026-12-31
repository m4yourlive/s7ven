<div align="center">

# S7VEN

### YOUR PRIVATE AI COMPANION

<img src="Assets/s7ven-banner.png" width="100%" alt="S7VEN - Your Private AI Companion">

*A private AI workspace for conversations, memory, voice, and intelligent tools.*
<br><br>

<a href="https://x.com/s7venai">
  <img src="https://img.shields.io/badge/X-Follow-141414?style=for-the-badge&logo=x&logoColor=white" alt="Follow on X">
</a>
<a href="https://github.com/m4yourlive/s7ven/releases/latest">
  <img src="https://img.shields.io/badge/Version-v0.2.0-FF2D2D?style=for-the-badge" alt="S7VEN v0.2.0">
</a>
<a href="https://s7ven-nine.vercel.app/index.html">
  <img src="https://img.shields.io/badge/Website-Visit-FF2D2D?style=for-the-badge&logo=googlechrome&logoColor=white" alt="Visit website">
</a>

<br><br>

<br>

<a href="https://github.com/m4yourlive/s7ven/stargazers"> <img src="https://img.shields.io/github/stars/m4yourlive/s7ven?style=flat-square&color=FF2D2D" alt="GitHub Stars"> </a> <a href="https://github.com/m4yourlive/s7ven/network/members"> <img src="https://img.shields.io/github/forks/m4yourlive/s7ven?style=flat-square&color=141414" alt="GitHub Forks"> </a> <a href="https://github.com/m4yourlive/s7ven/issues"> <img src="https://img.shields.io/github/issues/m4yourlive/s7ven?style=flat-square&color=141414" alt="GitHub Issues"> </a>

<br>
CA:
<code>5YDtUQtLoZjq1WJ9K8j5s7DKJ2sfacaE3aFjuTryNv1D</code>

[Features](#features) · [Installation](#installation) · [Configuration](#ai-provider-setup) · [Roadmap](#roadmap)

</div>

---



S7VEN is a Windows desktop AI companion designed to bring conversations, memory, voice interaction, and AI-powered tools together in one private workspace.

## Overview

S7VEN combines cloud-based and local AI providers with a desktop interface, persistent conversation history, memory management, and optional voice capabilities.

The project is currently in its early development stage. Version 0.3.0 expands provider selection, model configuration, and assistant preferences.

## Features

- **AI Conversations** — Interact with AI through a dedicated desktop interface.
- **Multiple AI Providers** — Supports OpenAI, Gemini, xAI Grok, compatible cloud endpoints, Ollama, and llama.cpp.
- **Conversation History** — Keep and manage previous conversations.
- **Memory System** — Store and manage information used to provide conversational context.
- **Personalization** — Customize the AI experience.
- **Voice Interaction** — Optional local speech-to-text and text-to-speech support.
- **Desktop Integration** — Windows desktop application with system tray support.
- **AI-powered Tools** — Includes filesystem, scheduling, background task, and workflow capabilities.
- **Local Data Storage** — Uses SQLite for application data.

## Installation

S7VEN v0.3.0 is in release preparation. The Windows x64 build workflow produces
`S7VEN-Setup.exe` and a matching `.sha256` file. Use the checksum supplied with
the exact installer you plan to run.

```powershell
Get-FileHash .\S7VEN-Setup.exe -Algorithm SHA256
Get-Content .\S7VEN-Setup.exe.sha256
```

The installer is unsigned and Windows SmartScreen may warn before execution.
Keep the installer and checksum together and verify the source before running it.

## AI Provider Setup

Open **Settings → AI Configuration**. Select Cloud AI or Local AI, choose a
provider or runtime, enter the model identifier, test the connection, then save.

- **OpenAI, Gemini, and xAI Grok** use their default service URLs when the API
  base URL is empty. For a custom OpenAI-compatible service, enter its base URL.
- **Ollama** accepts the local server URL, typically `http://localhost:11434`.
  Start Ollama and install a model, then use **Discover Models**.
- **llama.cpp** uses a running `llama-server`, typically at `http://localhost:8080`.
  Enter the model alias served by that instance.

Cloud keys are stored in the system credential store. Removing a saved key
clears it from this device. Use the provider's account console to revoke it at
the source. Conversations and memory use local SQLite storage. The selected
provider receives the prompt and context needed to answer a request.

## Development and Windows Build

Use Python 3.12, uv, and Git LFS. Hydrate the Piper ONNX model before packaging.

```powershell
git lfs pull --include="data/voice/models/en_US-lessac-medium.onnx"
uv sync --frozen --no-install-project
$env:PYTHONPATH = "src"
uv run --no-sync python __main__.py
```

On a Windows x64 build machine, install Inno Setup 6 and run the commands from
`.github/workflows/build-windows.yml` in PowerShell. Verify app startup, Settings,
keyring access, and the bundled Piper voice on Windows before distribution.
Save the installer and its generated checksum from the same build.

## Roadmap

Future development may include:

- Improved autonomous agent capabilities
- Expanded integrations and tools
- Enhanced memory and personalization
- Additional voice capabilities
- Hardware integrations

## License

See [LICENSE](LICENSE) for licensing information.

## Acknowledgements

S7VEN builds on open-source projects and technologies. See the project dependencies and their respective licenses for details.

---

**S7VEN — Your Private AI Companion.**
