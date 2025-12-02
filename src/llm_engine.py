# src/llm_engine.py (Hybrid Mode - Fully Working)

import os
import json
import requests
from dotenv import load_dotenv

load_dotenv()

# =============================================================
# CONFIG
# =============================================================
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODEL = "llama-3.1-8b-instant"  # stable model

# =============================================================
# MODE 1 — ONLINE (GROQ)
# =============================================================
def ask_ai_online(prompt: str) -> str:
    if not GROQ_API_KEY:
        return "❌ ERROR: Missing Groq API Key. Add GROQ_API_KEY=... to .env"

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {GROQ_API_KEY}"
    }

    payload = {
        "model": GROQ_MODEL,
        "temperature": 0.25,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are a Sustainability & GRI Intelligence Assistant.\n"
                    "You analyze datasets, detect anomalies, compare YoY & MoM trends,"
                    " generate insights, and write GRI-aligned text."
                )
            },
            {"role": "user", "content": prompt}
        ]
    }

    try:
        r = requests.post(GROQ_URL, headers=headers, json=payload)
        if r.status_code != 200:
            return f"❌ Groq API Error: {r.text}"
        data = r.json()
        return data["choices"][0]["message"]["content"]
    except Exception as e:
        return f"❌ Local Error: {e}"


# =============================================================
# MODE 2 — OFFLINE (LOCAL MODEL PLACEHOLDER)
# =============================================================
def ask_ai_offline(prompt: str) -> str:
    return (
        "[OFFLINE RESPONSE]\n"
        "Local model not yet configured.\n"
        "This is a placeholder until LM Studio / Ollama integration is added."
    )


# =============================================================
# MODE 3 — HYBRID MODE
# =============================================================
def ask_ai_hybrid(prompt: str, context: str = "") -> str:
    """
    Hybrid = context-injected + Groq online.
    If Groq fails → fallback to offline.
    """

    final_prompt = (
        "You are a hybrid GRI sustainability assistant.\n"
        "Use the context below to answer accurately.\n"
        f"CONTEXT:\n{context}\n\n"
        f"USER QUESTION:\n{prompt}"
    )

    # Try Groq first
    online_answer = ask_ai_online(final_prompt)
    if online_answer.startswith("❌"):
        return ask_ai_offline(final_prompt)
    return online_answer


# =============================================================
# EXTRA HELPERS
# =============================================================
def describe_self():
    return (
        "I am your Sustainability AI Assistant (Hybrid Mode).\n"
        "I use GRI logic, KPI analytics, anomaly detection, forecasting, "
        "and ESG reasoning. I can operate with online Groq or fall back offline."
    )


def format_insights(text: str) -> str:
    if not text:
        return "No insights available."
    return text.strip()


def answer_about_indicator(indicator: str, question: str) -> str:
    prompt = (
        f"Indicator: {indicator}.\n"
        f"Question: {question}.\n"
        "Provide analysis using GRI standards + ESG best practice."
    )
    return ask_ai_online(prompt)
