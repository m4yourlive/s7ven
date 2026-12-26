<div align="center">

# S7VEN

### YOUR PRIVATE AI COMPANION

<img src="Assets/s7ven-banner.png" width="100%" alt="S7VEN - Your Private AI Companion">

*A private AI workspace for conversations, memory, voice, and intelligent tools.*
<br><br>

<a href="https://x.com/s7venai">
  <img src="https://img.shields.io/badge/X-Follow-141414?style=for-the-badge&logo=x&logoColor=white" alt="Follow on X">
</a>
<a href="https://s7ven-nine.vercel.app/index.html">
  <img src="https://img.shields.io/badge/Website-Visit-FF2D2D?style=for-the-badge&logo=googlechrome&logoColor=white" alt="Visit website">
</a>
<br><br>

<br>






<a href="https://github.com/m4yourlive/s7ven/stargazers"> <img src="https://img.shields.io/github/stars/m4yourlive/s7ven?style=flat-square&color=FF2D2D" alt="GitHub Stars"> </a> <a href="https://github.com/m4yourlive/s7ven/network/members"> <img src="https://img.shields.io/github/forks/m4yourlive/s7ven?style=flat-square&color=141414" alt="GitHub Forks"> </a> <a href="https://github.com/m4yourlive/s7ven/issues"> <img src="https://img.shields.io/github/issues/m4yourlive/s7ven?style=flat-square&color=141414" alt="GitHub Issues"> </a>

<br>

[Features](#features) · [Installation](#installation) · [Configuration](#ai-provider-setup) · [Roadmap](#roadmap)

</div>

---



S7VEN is a Windows desktop AI companion designed to bring conversations, memory, voice interaction, and AI-powered tools together in one private workspace.

## Overview

S7VEN combines cloud-based and local AI providers with a desktop interface, persistent conversation history, memory management, and optional voice capabilities.

The project is currently in its early development stage. This first public release introduces the core application and its initial capabilities.

## Features

- **AI Conversations** — Interact with AI through a dedicated desktop interface.
- **Multiple AI Providers** — Supports OpenAI and locally hosted models through Ollama.
- **Conversation History** — Keep and manage previous conversations.
- **Memory System** — Store and manage information used to provide conversational context.
- **Voice Interaction** — Optional local speech-to-text and text-to-speech support.
- **Desktop Integration** — Windows desktop application with system tray support.
- **AI-powered Tools** — Includes filesystem, scheduling, background task, and workflow capabilities.
- **Local Data Storage** — Uses SQLite for application data.

## Screenshots

Screenshots will be added in a future documentation update.

## System Requirements

- Windows 10 or Windows 11
- Internet connection for cloud-based AI providers
- Additional resources may be required for local AI models and voice processing

## Installation

1. Download the S7VEN installer from the project's GitHub Releases page.
2. Run `S7VEN-Setup.exe`.
3. Follow the installation instructions.
4. Launch S7VEN from the Start Menu.

Python is not required when using the packaged Windows installer.

## System Requirements

S7VEN v0.1.0 runs on Windows and uses Ollama to run its default local AI model, Qwen 3.5.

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

S7VEN v0.1.0 is preconfigured to use `qwen3.5:4b`, which requires approximately 3.3–4.0 GB of model storage.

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

S7VEN v0.1.0 is currently distributed without a commercial code-signing certificate.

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

S7VEN supports two initial provider options:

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

**Version:** 0.1.0  
**Release:** First Public Release  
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
