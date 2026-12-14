"""AI helpers using Google Gemini (free API key from https://aistudio.google.com/apikey).

The AI only reads and explains. It never places trades.
"""
import base64
import json
import os
import re
import time

import requests

from . import db

DEMO = os.getenv("FM_DEMO") == "1"
URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
DEFAULT_MODELS = ["gemini-flash-latest", "gemini-flash-lite-latest"]


class AIError(Exception):
    pass


def api_key():
    return os.getenv("GEMINI_API_KEY") or db.get_setting("gemini_api_key")


def models():
    custom = db.get_setting("gemini_model")
    return ([custom] if custom else []) + [m for m in DEFAULT_MODELS if m != custom]


def _call(contents, system=None, json_mode=False):
    key = api_key()
    if DEMO and not key:
        return "**Demo answer.** Add your Gemini API key in Settings to get real analysis."
    if not key:
        raise AIError("No Gemini API key yet. Add one on the Settings page (it's free).")
    body = {"contents": contents, "generationConfig": {"temperature": 0.4}}
    if system:
        body["systemInstruction"] = {"parts": [{"text": system}]}
    if json_mode:
        body["generationConfig"]["responseMimeType"] = "application/json"
    last_err = None
    for model in models():
        for attempt in range(2):
            try:
                r = requests.post(URL.format(model=model), params={"key": key}, json=body, timeout=90)
            except requests.RequestException as e:
                last_err = f"Network problem: {e}"
                break
            if r.status_code in (429, 500, 503):          # free tier is sometimes "busy"
                last_err = f"Gemini is busy ({r.status_code}). Try again in a minute."
                time.sleep(2 + attempt * 3)
                continue
            if r.status_code == 404:
                last_err = f"Model {model} not found."
                break
            if r.status_code >= 400:
                try:
                    msg = r.json().get("error", {}).get("message", r.text)
                except Exception:
                    msg = r.text
                raise AIError(f"Gemini error {r.status_code}: {msg[:300]}")
            j = r.json()
            try:
                parts = j["candidates"][0]["content"]["parts"]
                return "".join(p.get("text", "") for p in parts).strip()
            except (KeyError, IndexError):
                last_err = "Gemini returned an empty answer (it may have been blocked). Rephrase and try again."
                break
    raise AIError(last_err or "Gemini did not answer.")


def chat(messages, system):
    """messages: list of {"role": "user"|"assistant", "content": str}"""
    contents = [{"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]}
                for m in messages]
    return _call(contents, system=system)


def read_screenshot(image_bytes, mime, kind="stocks"):
    """Ask Gemini vision to read a portfolio / SIP screenshot. Returns list of dicts."""
    if kind == "stocks":
        instr = ("This is a screenshot of an Indian stock portfolio / holdings list from a broker app. "
                 "Extract every holding. Return ONLY a JSON array of objects with keys: "
                 "symbol (NSE trading symbol in capitals, e.g. TCS, HDFCBANK; guess from the company name if needed), "
                 "qty (number of shares), avg_price (average buy price per share in rupees). "
                 "Ignore totals. If a value is unreadable use null.")
    else:
        instr = ("This is a screenshot of Indian mutual fund SIPs / holdings. Extract every fund. Return ONLY a JSON "
                 "array of objects with keys: fund_name (full scheme name as shown), amount (monthly SIP amount in "
                 "rupees, or null), sip_day (day of month 1-28, or null), invested (total invested, or null).")
    if DEMO and not api_key():
        if kind == "stocks":
            return [{"symbol": "INFY", "qty": 10, "avg_price": 1450.0}, {"symbol": "ITC", "qty": 50, "avg_price": 410.5}]
        return [{"fund_name": "Parag Parikh Flexi Cap", "amount": 5000, "sip_day": 5, "invested": 60000}]
    contents = [{"role": "user", "parts": [
        {"inline_data": {"mime_type": mime, "data": base64.b64encode(image_bytes).decode()}},
        {"text": instr},
    ]}]
    text = _call(contents, json_mode=True)
    return parse_json_list(text)


def parse_json_list(text):
    text = text.strip()
    m = re.search(r"\[.*\]", text, re.S)
    if m:
        text = m.group(0)
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        raise AIError("Could not understand the AI's reply. Try a clearer screenshot.")
    if isinstance(data, dict):
        data = [data]
    return [d for d in data if isinstance(d, dict)]
