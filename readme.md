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

Version 0.2.0 builds on the initial release with improvements to AI provider configuration, model discovery, personalization, and application integration.

## Features

- **AI Conversations** — Interact with AI through a dedicated desktop interface.
- **Multiple AI Providers** — Supports OpenAI and locally hosted models through Ollama.
- **Model Discovery** — Discover available local models through Ollama.
- **AI Configuration** — Configure AI providers and models within the application.
- **Conversation History** — Keep and manage previous conversations.
- **Memory System** — Store and manage information used to provide conversational context.
- **Personalization** — Customize the AI experience.
- **Voice Interaction** — Optional local speech-to-text and text-to-speech support.
- **Desktop Integration** — Windows desktop application with system tray support.
- **AI-powered Tools** — Includes filesystem, scheduling, background task, and workflow capabilities.
- **Local Data Storage** — Uses SQLite for application data.

## Screenshots

Screenshots will be added in a future documentation update.

# S7VEN v0.2.0 — Installation & Setup Guide

This guide explains how to install S7VEN v0.2.0 on Windows and configure its AI runtime using Ollama and compatible models.

No Python installation or Git installation is required. An OpenAI API key is only needed if you choose to use OpenAI.

## 1. Download S7VEN

1. Open the [S7VEN v0.2.0 GitHub Release](https://github.com/m4yourlive/s7ven/releases/tag/v0.2.0).
2. Download this file:
   - `S7VEN-Setup.exe`

Always download S7VEN from the official GitHub repository.

### Verify the installer

Before running the installer, open PowerShell in the download folder and execute:

```powershell
(Get-FileHash .\S7VEN-Setup.exe -Algorithm SHA256).Hash.ToLower()
```

Compare the result with the published SHA-256 value:

### Expected SHA-256 for v0.2.0:

```text
d2e7faff0ca56768edff1d989b80ca9fdcc101f1e8d622196d7dd1396b5da2cd
```

Do not install the file if the checksum does not match.

## 2. Install S7VEN

1. Double-click `S7VEN-Setup.exe`.
2. Follow the installation wizard.
3. Complete the installation.
4. Launch S7VEN.

### Windows SmartScreen Notice

S7VEN v0.2.0 is not digitally signed with a commercial code-signing certificate.

Windows may display a "Windows protected your PC" warning or identify the publisher as unknown.

This is an application publisher reputation warning, not confirmation of malware.

Only consider proceeding after verifying that:
- The installer came from the official S7VEN GitHub Release.
- The SHA-256 checksum matches the published value.

Never disable Windows Defender or ignore an actual malware detection.

## 3. Install Ollama

S7VEN v0.2.0 uses Ollama to run its local AI model.

1. Visit the official [Ollama for Windows download page](https://ollama.com/download/windows).
2. Download the Windows installer.
3. Run the installer and complete the setup.
4. Open Ollama from the Windows Start menu if it is not already running.

Ollama provides a local API at:

```text
http://localhost:11434
```

## 4. Download the Qwen AI Model

S7VEN v0.2.0 is preconfigured to use:

**Qwen 3.5 4B**

Open PowerShell and run:

```powershell
ollama pull qwen3.5:4b
```

Wait for the model download to finish. The model requires approximately 3.3–4.0 GB of storage.

Verify that the model is installed:

```powershell
ollama list
```

You should see:

```text
qwen3.5:4b
```

### Test the model

Run:

```powershell
ollama run qwen3.5:4b
```

Enter a simple prompt:

```text
Hello! Introduce yourself briefly.
```

If Qwen responds, the local AI model is working.

Press `Ctrl+C` to exit the interactive session.

**Note:** S7VEN v0.2.0 supports AI provider and model configuration. Qwen 3.5 4B is the recommended default local model, not the only supported model.

## 5. Launch S7VEN

After installing Ollama and downloading your preferred model:

1. Make sure Ollama is running.
2. Launch S7VEN.
3. Open the AI configuration or provider settings.
4. Select and configure your preferred provider and model.
5. Open the Conversations section.
6. Send a test message.

For the default Ollama setup, use the following connection details:

| Setting | Value |
|---|---|
| Provider | `ollama` |
| Model | `qwen3.5:4b` |
| API Base URL | `http://localhost:11434/v1` |
| Request Timeout | `60` seconds |

The selected provider and model determine the active AI configuration.

## 6. Troubleshooting

### Ollama command is not recognized

Close and reopen PowerShell after installing Ollama.

Then check:

```powershell
ollama --version
```

### S7VEN cannot connect to Ollama

Make sure Ollama is running.

Check its local API:

```powershell
Invoke-RestMethod -Uri "http://localhost:11434/v1/models"
```

The response should include the installed local model.

### Model not found

Download the required model again:

```powershell
ollama pull qwen3.5:4b
```

Check the exact model name:

```powershell
ollama list
```

### AI responses are slow

Local inference speed depends on your processor, available memory, GPU support, and model configuration.

The first response may take longer because Ollama needs to load the model into memory.

For the default Qwen 3.5 4B configuration, 16 GB RAM or more is recommended.

## 7. Privacy & Local AI

S7VEN supports locally running AI models through Ollama.

With the default local setup:
- AI inference runs on your own computer.
- Requests are sent to the local Ollama endpoint.
- No OpenAI API key is required.
- Downloading Ollama and the model requires an internet connection.

Cloud AI providers and other online integrations may process data through external services. Their use may require internet access and applicable credentials.

## Useful Links

- [S7VEN GitHub Repository](https://github.com/m4yourlive/s7ven)
- [S7VEN v0.2.0 Release](https://github.com/m4yourlive/s7ven/releases/tag/v0.2.0)
- [Ollama for Windows](https://ollama.com/download/windows)
- [Qwen 3.5 Model Library](https://ollama.com/library/qwen3.5)

## System Requirements

S7VEN v0.2.0 runs on Windows and supports cloud and local AI providers. Hardware requirements for local inference depend on the selected model.

### Operating System
- Windows 10 or later (64-bit).

### Hardware Requirements

| Component | Minimum | Recommended |
|---|---|---|
| Processor | Modern 64-bit CPU, 4 cores | 6 cores or more |
| Memory | 8 GB (with Qwen 3.5 2B and configuration change) |  16 GB or more (default 4B model) |
| Storage | 10 GB available space | SSD with 15 GB or more available |
| Graphics | Integrated graphics supported | Compatible dedicated GPU for acceleration |
| Internet | Required for initial downloads | Stable broadband connection |

**AI Model Requirements**

S7VEN v0.2.0 is preconfigured to use `qwen3.5:4b`, which requires approximately 3.3–4.0 GB of model storage.

- 16 GB RAM is recommended for the default Qwen 3.5 4B model.
- Systems with 8 GB RAM should use a smaller model, such as Qwen 3.5 2B, with a corresponding model configuration change.
- A dedicated GPU is optional. Ollama can run models using the CPU, although response generation may be slower.

Actual performance depends on CPU, available memory, GPU compatibility, and context length.

### AI Runtime

- [Ollama for Windows](https://ollama.com/download/windows)
- Default model: `qwen3.5:4b`
- Local API endpoint: `http://localhost:11434/v1`

See the [Installation Guide](docs/INSTALLATION.md) for the complete setup instructions.

## Security & Windows SmartScreen

S7VEN v0.2.0 is currently distributed without a commercial code-signing certificate.

Windows SmartScreen may display a "Windows protected your PC" warning because the application publisher has not been verified.

This warning does not automatically indicate that the application contains malware.

For your safety:

- Download S7VEN only from the [official GitHub Releases](https://github.com/m4yourlive/s7ven/releases) page.
- Verify the installer using the published SHA-256 checksum.
- Do not install files obtained from unofficial sources.
- Never disable Windows Defender or other antivirus protection to install S7VEN.

Only proceed if you have verified the download and trust its source.

**Official Release:** https://github.com/m4yourlive/s7ven/releases

## AI Provider Setup

S7VEN supports cloud and local AI providers.

### OpenAI

Requires an OpenAI API key and an internet connection. API usage may incur charges.

### Ollama

Allows S7VEN to connect to locally hosted AI models through Ollama.

Install Ollama separately, download a compatible model, and configure the provider in S7VEN.

## Voice Support

Voice capabilities are optional and use local speech processing components:

- **Speech-to-Text:** faster-whisper
- **Text-to-Speech:** Piper

Voice availability and performance depend on the installed components and system resources.

## Data & Privacy

S7VEN is designed to support local data storage and local AI workflows.

Application data is stored in the user's local application data directory. Cloud AI providers may process submitted prompts and conversation content according to their respective privacy policies.

Users should review their selected provider's data policies before sending sensitive information.

## Development Status

**Version:** 0.2.0
**Release:** v0.2.0
**Stability:** Early-stage

S7VEN is actively evolving. Some capabilities may have limitations, and interfaces or configurations may change in future releases.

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
