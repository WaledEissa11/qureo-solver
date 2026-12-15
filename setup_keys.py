from pathlib import Path

env_p = Path(".env")
lines = env_p.read_text(encoding="utf-8").splitlines() if env_p.exists() else []

# شيل أي أسطر قديمة للمفاتيح أو الترتيب
lines = [
    l for l in lines
    if not l.startswith("GROQ_API_KEY=")
    and not l.startswith("OPENROUTER_API_KEY=")
    and not l.startswith("AI_CHAIN_ORDER=")
]

print("=== ضع مفاتيح الـ AI (انسخ ولصق في التيرمكس) ===")
groq = input("🔑 GROQ_API_KEY (Enter لو مش هتستخدمه): ").strip()
openrouter = input("🔑 OPENROUTER_API_KEY (Enter لو مش هتستخدمه): ").strip()

lines.append("")
lines.append("# ===== Multi-AI Fallback Chain =====")
lines.append("AI_CHAIN_ORDER=gemini,groq,openrouter")
lines.append(f"GROQ_API_KEY={groq}")
lines.append(f"OPENROUTER_API_KEY={openrouter}")
lines.append("OPENROUTER_MODEL=google/gemini-2.0-flash-exp:free")

env_p.write_text("\n".join(lines) + "\n", encoding="utf-8")

def mask(s):
    return (s[:6] + "***" + s[-4:]) if len(s) > 12 else ("(فاضي)" if not s else "***")

print("\n✅ تم حفظ المفاتيح:")
print("   GROQ:", mask(groq))
print("   OPENROUTER:", mask(openrouter))
