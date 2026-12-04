import base64
import os
import re
import uuid
from config import (
    AI_PROVIDER,
    GEMINI_API_KEY,
    GEMINI_MODEL,
    QWEN_API_KEY,
    QWEN_BASE_URL,
    QWEN_MODEL,
)
from google import genai
from google.genai import types


def _clean_captcha_text(raw_text: str) -> str:
  cleaned = (
      (raw_text or "")
      .strip()
      .replace(" ", "")
      .replace("`", "")
      .replace("'", "")
      .replace('"', "")
  )
  if ":" in cleaned:
    cleaned = cleaned.split(":")[-1].strip()
  return re.sub(r"[^a-zA-Z0-9]", "", cleaned)


def _solve_gemini(screenshot_path: str, prompt_text: str) -> str:
  if not GEMINI_API_KEY:
    raise ValueError("GEMINI_API_KEY is missing in your .env file.")

  client = genai.Client(
      api_key=GEMINI_API_KEY,
      http_options=types.HttpOptions(timeout=25000),
  )
  with open(screenshot_path, "rb") as f:
    image_bytes = f.read()

  part = types.Part.from_bytes(data=image_bytes, mime_type="image/png")

  primary_model = GEMINI_MODEL or "gemini-3-flash-preview"
  candidate_models = [primary_model]
  for m in ["gemini-3-flash-preview", "gemini-3.8-flash", "gemini-3.1-flash-lite"]:
    if m not in candidate_models:
      candidate_models.append(m)

  last_error = None
  for model_name in candidate_models:
    try:
      print(f"[LOG] Sending CAPTCHA image to AI agent (Gemini - {model_name})...")
      response = client.models.generate_content(
          model=model_name,
          contents=[part, prompt_text],
      )
      solved = _clean_captcha_text(response.text or "")
      if solved:
        return solved
    except Exception as e:
      print(f"[LOG] Model '{model_name}' encountered latency/error ({e}), trying fallback...")
      last_error = e
      if "429" in str(e) or "RESOURCE_EXHAUSTED" in str(e) or "quota" in str(e).lower():
        break

  if last_error:
    raise last_error
  return ""


def _solve_qwen(screenshot_path: str, prompt_text: str) -> str:
  if not QWEN_API_KEY:
    raise ValueError("QWEN_API_KEY is missing in your .env file.")

  model_name = QWEN_MODEL or "qwen-vl-max"
  print(f"[LOG] Sending CAPTCHA image to AI agent (Qwen - {model_name})...")

  with open(screenshot_path, "rb") as f:
    base64_image = base64.b64encode(f.read()).decode("utf-8")

  import requests
  resp = requests.post(
      f"{QWEN_BASE_URL.rstrip('/')}/chat/completions",
      headers={
          "Authorization": f"Bearer {QWEN_API_KEY}",
          "Content-Type": "application/json",
      },
      json={
          "model": model_name,
          "messages": [
              {
                  "role": "user",
                  "content": [
                      {
                          "type": "image_url",
                          "image_url": {
                              "url": f"data:image/png;base64,{base64_image}"
                          },
                      },
                      {"type": "text", "text": prompt_text},
                  ],
              }
          ],
      },
      timeout=25,
  )
  resp.raise_for_status()
  raw_text = resp.json()["choices"][0]["message"]["content"] or ""
  return _clean_captcha_text(raw_text)


def solve_captcha_with_ai(
    page,
    captcha_img_selector="img#captchaImage, img[id*='captcha' i], img[src*='captcha']",
):
  """Takes a targeted screenshot of the CAPTCHA element and routes it

  to Gemini or Qwen with timeout and automatic failover.
  """
  print("[LOG] Capturing screenshot of CAPTCHA element...")

  captcha_element = page.locator(captcha_img_selector).first
  screenshot_path = f"temp_captcha_{uuid.uuid4().hex[:8]}.png"
  captcha_element.screenshot(path=screenshot_path, timeout=10000)
  print(f"[LOG] CAPTCHA screenshot captured successfully to '{screenshot_path}'.")

  solved_text = ""

  prompt_text = (
      "Read the alphanumeric text inside this CAPTCHA image accurately.\n"
      "IMPORTANT: This CAPTCHA is strictly CASE-SENSITIVE. Preserve the exact"
      " uppercase and lowercase casing for every character (do NOT change"
      " lowercase to uppercase or vice versa).\n"
      "Return ONLY the exact characters of the code with no spaces, quotes,"
      " punctuation, or conversational filler."
  )

  providers = ["qwen", "gemini"] if AI_PROVIDER == "qwen" else ["gemini", "qwen"]
  last_error = None

  try:
    for provider in providers:
      try:
        if provider == "gemini" and GEMINI_API_KEY:
          solved_text = _solve_gemini(screenshot_path, prompt_text)
        elif provider == "qwen" and QWEN_API_KEY:
          solved_text = _solve_qwen(screenshot_path, prompt_text)
        if solved_text:
          break
      except Exception as e:
        print(f"[LOG] Provider '{provider}' failed ({e}); trying fallback if configured...")
        last_error = e

    if not solved_text and last_error:
      raise last_error

  finally:
    if os.path.exists(screenshot_path):
      try:
        os.remove(screenshot_path)
      except Exception:
        pass

  print(
      f"[LOG] AI agent responded with CAPTCHA: '{solved_text}'"
      " (Case-Sensitive preserved)"
  )
  return solved_text
