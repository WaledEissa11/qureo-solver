"""ai_engine.py — Code exercise solver using the multi-AI chain."""
from dotenv import load_dotenv
from ai_providers import AIChain

load_dotenv()


class AIEngine:
    def __init__(self):
        self.chain = AIChain()

    def analyze_and_solve(self, instructions, current_code="", language_hint="auto"):
        prompt = f"""
You are the BahthLab Autonomous Agent. Analyze the following educational exercise and provide a solution.
Instructions: {instructions}
Current Code: {current_code}
Language Hint: {language_hint}

Return a JSON response strictly matching this format:
{{
    "language": "javascript" | "python" | "financial_culture" | "unknown",
    "exercise_type": "multiple_choice" | "write_code" | "modify_code" | "fix_error" | "theory",
    "problem_understanding": "Brief explanation of what is required.",
    "proposed_solution": "The exact code or text needed to solve it.",
    "explanation": "Explanation of how the solution works.",
    "confidence": 0-100 (integer representing confidence level)
}}
Only return the raw JSON object, no markdown formatting or extra text.
"""
        try:
            return self.chain.call_json(
                prompt,
                max_tokens=4096,
                required_keys=["language", "proposed_solution"],
            )
        except Exception as e:
            return {"error": str(e), "status": "failed"}
