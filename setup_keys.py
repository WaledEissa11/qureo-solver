"""Safely update the local AI provider keys in .env."""
import os
import re
from pathlib import Path


_KEY_PATTERN = re.compile(r"[A-Za-z0-9._-]{8,512}")


def validate_provider_key(value, label):
    """Accept empty optional keys or a single-line token safe for .env and shell sourcing."""
    value = str(value or "").strip()
    if value and not _KEY_PATTERN.fullmatch(value):
        raise ValueError(
            f"{label} غير صالح: استخدم مفتاحًا من 8 إلى 512 حرفًا "
            "من دون مسافات أو علامات اقتباس أو أوامر."
        )
    return value


def write_keys(env_path, groq, openrouter):
    """Replace provider entries and restrict the resulting secrets file to its owner."""
    env_path = Path(env_path)
    lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.exists() else []
    lines = [
        line for line in lines
        if not line.startswith("GROQ_API_KEY=")
        and not line.startswith("OPENROUTER_API_KEY=")
        and not line.startswith("AI_CHAIN_ORDER=")
        and not line.startswith("OPENROUTER_MODEL=")
    ]
    lines.extend([
        "",
        "# ===== Multi-AI Fallback Chain =====",
        "AI_CHAIN_ORDER=gemini,groq,openrouter",
        f"GROQ_API_KEY={groq}",
        f"OPENROUTER_API_KEY={openrouter}",
        "OPENROUTER_MODEL=google/gemini-2.0-flash-exp:free",
    ])
    env_path.parent.mkdir(parents=True, exist_ok=True)
    env_path.write_text("\\n".join(lines) + "\\n", encoding="utf-8")
    # .env may have existed with permissive default permissions.
    os.chmod(env_path, 0o600)


def main():
    env_path = Path(".env")
    print("=== ضع مفاتيح مزودي الذكاء الاصطناعي ===")
    try:
        groq = validate_provider_key(
            input("GROQ_API_KEY (Enter لو مش هتستخدمه): "), "GROQ_API_KEY"
        )
        openrouter = validate_provider_key(
            input("OPENROUTER_API_KEY (Enter لو مش هتستخدمه): "), "OPENROUTER_API_KEY"
        )
        write_keys(env_path, groq, openrouter)
    except ValueError as exc:
        raise SystemExit(str(exc)) from None

    print("\\nتم حفظ الإعدادات بصلاحيات خاصة بمالك الملف فقط.")
    print("GROQ:", "مضبوط" if groq else "غير مستخدم")
    print("OpenRouter:", "مضبوط" if openrouter else "غير مستخدم")


if __name__ == "__main__":
    main()
