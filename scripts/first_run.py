"""Create credentials locally once. Do not include this .env in published files."""
import secrets
from pathlib import Path

if __name__ == "__main__":
    file = Path(".env")
    with file.open("x", encoding="utf8") as out:
        out.write(f"P3_SECRET_KEY={secrets.token_urlsafe(32)}\nP3_ADMIN_EMAIL=admin@example.com\n"
                  f"P3_ADMIN_PASSWORD={secrets.token_urlsafe(18)}\nP3_WHISPER_MODEL=tiny\n"
                  "P3_DEMO_MODE=false\nP3_OLLAMA_MODEL=qwen2.5:3b\n")
    print("Find the administrator login in your private .env file. Keep it private.")
