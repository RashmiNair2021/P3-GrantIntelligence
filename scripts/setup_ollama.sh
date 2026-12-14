#!/usr/bin/env bash
# Install Ollama and pull the default model (Linux VM). On Windows/macOS use the installer from ollama.com.
set -e
command -v ollama >/dev/null || curl -fsSL https://ollama.com/install.sh | sh
ollama pull "${P3_OLLAMA_MODEL:-qwen2.5:3b}"
echo "Ollama ready at http://localhost:11434"
