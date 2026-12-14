"""Gemini over plain HTTPS, standard library only (added 14 Dec 2026, for the Vercel version).

The Vercel functions install nothing (no requirements.txt there), so they cannot use the google-genai
package that worker/llm_tasks.GeminiJSON uses. This class sends the same request to Google's REST
endpoint with urllib and has the same interface: complete_json(system, user, schema), run(task, payload),
.usage, .model, .provider. Key: GEMINI_API_KEY (or GOOGLE_API_KEY), read from the environment; it is sent
only in the x-goog-api-key header to generativelanguage.googleapis.com and never logged or returned.
"""
import json
import os
import time
import urllib.error
import urllib.request

from .llm_tasks import DEFAULT_MODELS, call_with_retries, gemini_key, task_prompt

URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


class GeminiHTTPError(RuntimeError):
    """Carries .code and .details like the SDK's errors, so call_with_retries treats it the same way."""

    def __init__(self, code, details):
        super().__init__(f"Gemini HTTP {code}: {details[:300]}")
        self.code, self.details = code, details


class GeminiREST:
    provider = "gemini"

    def __init__(self, model=None, api_key=None, timeout=25.0, tries=3, max_wait=8.0, sleep=time.sleep, opener=None):
        self.model = model or os.environ.get("GEMINI_MODEL", "").strip() or DEFAULT_MODELS["gemini"]
        self._key = (api_key or gemini_key()).strip()
        if not self._key:
            raise RuntimeError("no Gemini API key: set GEMINI_API_KEY (free key from aistudio.google.com/apikey)")
        self.timeout, self.tries, self.max_wait, self.sleep = timeout, tries, max_wait, sleep
        self.opener = opener or urllib.request.urlopen          # tests pass a fake
        self.usage = {"calls": 0, "input_tokens": 0, "output_tokens": 0, "seconds": 0.0}

    def _post(self, body):
        req = urllib.request.Request(URL.format(model=self.model), data=json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json", "x-goog-api-key": self._key},
                                     method="POST")
        try:
            with self.opener(req, timeout=self.timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            raise GeminiHTTPError(e.code, e.read().decode("utf-8", "replace")) from None
        except urllib.error.URLError as e:
            raise RuntimeError(f"Gemini could not be reached ({str(e.reason)[:120]})") from None

    def complete_json(self, system, user, schema, max_tokens=8192):
        body = {"systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": user}]}],
                "generationConfig": {"responseMimeType": "application/json", "responseJsonSchema": schema,
                                     "maxOutputTokens": max_tokens}}
        t0 = time.time()
        # A serverless call has a time limit, so waits are short and few (the laptop version waits up to 60 s).
        resp = call_with_retries(lambda: self._post(body), tries=self.tries, cap=self.max_wait, sleep=self.sleep,
                                 log=lambda msg: None)
        self.usage["seconds"] += time.time() - t0
        self.usage["calls"] += 1
        um = resp.get("usageMetadata") or {}
        self.usage["input_tokens"] += int(um.get("promptTokenCount") or 0)
        self.usage["output_tokens"] += int(um.get("candidatesTokenCount") or 0) + int(um.get("thoughtsTokenCount") or 0)
        cands = resp.get("candidates") or []
        reason = (cands[0].get("finishReason") or "") if cands else ""
        if not cands or reason not in ("STOP", "FINISH_REASON_UNSPECIFIED", ""):
            block = (resp.get("promptFeedback") or {}).get("blockReason", "")
            raise RuntimeError(f"Gemini stopped early ({reason or block or 'no answer'})")
        text = "".join(p.get("text", "") for p in (cands[0].get("content") or {}).get("parts", [])
                       if not p.get("thought"))
        if not text.strip():
            raise RuntimeError("Gemini returned no text")
        return json.loads(text)

    def run(self, task, payload):
        return self.complete_json(*task_prompt(task, payload))

    def cost_usd(self):
        return 0.0          # free tier
