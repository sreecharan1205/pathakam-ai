"""
llm.py - ONE interface to the large language models (LLMs), using FREE APIs only.

HOW TO TEST YOUR KEYS (from the project folder, with (.venv) active):
    python -m src.generate.llm
    -> sends a tiny Telugu test question to every provider that has a key in .env,
       and prints the reply, the tokens used and the time taken.

SETUP:
    Keys are read ONLY from environment variables / the .env file (API-4), never from code.
    Copy .env.example to .env and fill in:
        GROQ_API_KEY     from console.groq.com      (free tier, no card; primary)
        SARVAM_API_KEY   from dashboard.sarvam.ai   (free credits; Indian-language models; fallback)
    Model names can be changed in .env (GROQ_MODEL, SARVAM_MODEL) without touching code, and
    LLM_PROVIDER_ORDER sets which provider is tried first (experiment E6 compares them).

HOW IT WORKS:
    Both providers offer an "OpenAI-compatible" API, so one client library (openai) talks to
    both; only the address, key and model name differ. generate() tries the providers in the
    order of LLM_PROVIDER_ORDER:
      - "rate limit reached" (HTTP 429, common on free tiers): wait and try the SAME provider
        again, up to RATE_LIMIT_WAITS times - free limits reset within a minute
      - any other failure: retry once, then fall back to the next provider (API-3)
    If every provider fails, LLMUnavailable is raised so the app can show a friendly error
    instead of crashing (API-2, NFR-5).

Requirements covered: GEN-7 (LLM behind one interface, providers swappable without code
changes elsewhere), API-3 (retry once, then fall back), API-4 (keys only from environment),
NFR-2 (free tiers only).
"""
import os
import re
import time
from dataclasses import dataclass

from dotenv import load_dotenv
from openai import OpenAI, RateLimitError

load_dotenv()   # reads the .env file in the project folder (if present) into the environment

PROVIDERS = {
    "groq": {
        "base_url": os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1"),
        "key_env": "GROQ_API_KEY",
        "model": os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"),
        "min_tokens": 2000,   # this model "thinks" before answering; thinking uses output tokens
    },
    "sarvam": {
        "base_url": os.getenv("SARVAM_BASE_URL", "https://api.sarvam.ai/v1"),
        "key_env": "SARVAM_API_KEY",
        "model": os.getenv("SARVAM_MODEL", "sarvam-m"),
        "min_tokens": 2000,
        # sarvam-105b "thinks" by default and the thinking counts toward max_tokens. In stress
        # test run 3 it used all 2000 tokens on thinking and returned an empty answer twice, so
        # the fallback failed exactly when Groq ran out. The passages do the work here, so
        # thinking is switched off (null), as Sarvam's documentation suggests.
        "extra_body": {"reasoning_effort": None},
    },
}
PROVIDER_ORDER = [p.strip() for p in os.getenv("LLM_PROVIDER_ORDER", "groq,sarvam").split(",") if p.strip()]
TIMEOUT_SECONDS = 90          # generous: answer quality matters more than speed
RETRIES_PER_PROVIDER = 1      # API-3: retry a failed call once before falling back
RATE_LIMIT_WAITS = 3          # on HTTP 429, wait and retry the same provider this many times
RATE_LIMIT_SLEEP = 20         # seconds to wait when the provider does not say how long
THINKING = re.compile(r"<think>.*?</think>", re.DOTALL)   # some models print their reasoning
# A smaller, faster model for small helper jobs (rewriting a follow-up question). On Groq every
# model has its own free daily allowance, so this does not use up the answer model's tokens.
QUICK_PROVIDER = os.getenv("QUICK_PROVIDER", "groq")
QUICK_MODEL = os.getenv("QUICK_MODEL", "openai/gpt-oss-20b")


class LLMUnavailable(Exception):
    """Raised when no provider could answer (all failed or no keys configured)."""


@dataclass
class LLMResult:
    text: str
    provider: str
    model: str
    input_tokens: int
    output_tokens: int
    latency_ms: int


def wait_seconds(error: RateLimitError) -> float:
    """How long to wait after a rate-limit error (use the provider's 'retry-after' if given)."""
    try:
        return min(60.0, float(error.response.headers.get("retry-after", RATE_LIMIT_SLEEP)))
    except (AttributeError, TypeError, ValueError):
        return RATE_LIMIT_SLEEP


class LLMClient:
    def __init__(self, order: list[str] | None = None):
        self.clients = {}
        for name in order or PROVIDER_ORDER:
            cfg = PROVIDERS.get(name)
            key = os.getenv(cfg["key_env"]) if cfg else None
            if key:   # providers without a key are simply skipped
                self.clients[name] = OpenAI(
                    api_key=key,
                    base_url=cfg["base_url"],
                    default_headers={"api-subscription-key": key},   # Sarvam's own header name
                    timeout=TIMEOUT_SECONDS,
                    max_retries=0,   # retries are handled below, so they are counted and logged
                )
        if not self.clients:
            raise LLMUnavailable("No LLM API key found. Copy .env.example to .env and add a key.")

    def _call(self, name: str, messages: list[dict], max_tokens: int, temperature: float,
              model: str | None = None) -> LLMResult:
        cfg = PROVIDERS[name]
        model = model or cfg["model"]
        extra = dict(cfg.get("extra_body") or {})
        if model.startswith("openai/gpt-oss") and model != cfg["model"]:
            extra["reasoning_effort"] = "low"        # the quick model: little thinking needed
        start = time.time()
        response = self.clients[name].chat.completions.create(
            model=model,
            messages=messages,
            max_tokens=max(max_tokens, cfg.get("min_tokens", 0)),
            temperature=temperature,
            extra_body=extra or None,
        )
        text = THINKING.sub("", response.choices[0].message.content or "").strip()
        if not text:
            raise ValueError("empty answer (the model may have used all tokens for thinking)")
        usage = response.usage
        return LLMResult(
            text=text,
            provider=name,
            model=model,
            input_tokens=getattr(usage, "prompt_tokens", 0) or 0,
            output_tokens=getattr(usage, "completion_tokens", 0) or 0,
            latency_ms=int((time.time() - start) * 1000),
        )

    def generate(self, messages: list[dict], max_tokens: int = 700,
                 temperature: float = 0.0) -> LLMResult:
        """Send chat messages; return the first successful reply (with usage and timing)."""
        errors = []
        for name in self.clients:
            failures, waits = 0, 0
            while failures <= RETRIES_PER_PROVIDER:
                try:
                    return self._call(name, messages, max_tokens, temperature)
                except RateLimitError as error:          # free-tier limit: wait, then same provider
                    if waits >= RATE_LIMIT_WAITS:
                        errors.append(f"{name}: still rate-limited after {waits} waits")
                        break
                    seconds = wait_seconds(error)
                    print(f"  [{name}] free-tier rate limit reached, waiting {seconds:.0f} s ...")
                    time.sleep(seconds)
                    waits += 1
                except Exception as error:               # network error, timeout, bad key, ...
                    failures += 1
                    errors.append(f"{name} attempt {failures}: {type(error).__name__}: {error}")
        raise LLMUnavailable("All LLM providers failed:\n  " + "\n  ".join(errors))

    def quick(self, messages: list[dict], max_tokens: int = 500) -> LLMResult:
        """One fast attempt with the small helper model (no waiting, no fallback): the caller has
        a simple backup of its own if this fails, so the user is never kept waiting for it."""
        if QUICK_PROVIDER not in self.clients:
            raise LLMUnavailable(f"{QUICK_PROVIDER} is not configured")
        try:
            return self._call(QUICK_PROVIDER, messages, max_tokens, 0.0, model=QUICK_MODEL)
        except Exception as error:
            raise LLMUnavailable(f"quick model failed: {type(error).__name__}: {error}") from error


def main() -> None:
    question = [{"role": "user", "content": "Reply in one short Telugu sentence: what is PM-KISAN?"}]
    for name in PROVIDER_ORDER:
        print(f"--- {name} ({PROVIDERS[name]['model']}) ---")
        try:
            result = LLMClient(order=[name]).generate(question, max_tokens=200)
            print(result.text)
            print(f"[{result.input_tokens} in / {result.output_tokens} out tokens, {result.latency_ms} ms]")
        except LLMUnavailable as error:
            print(f"NOT WORKING: {error}")


if __name__ == "__main__":
    main()