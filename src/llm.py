from __future__ import annotations

import logging
import time

from langchain_openai import ChatOpenAI

from src.config import (
    GENERATION_MODEL,
    LM_STUDIO_BASE_URL,
    MAX_RETRIES,
    TEMPERATURE,
)

_llm: ChatOpenAI | None = None


def _get_llm() -> ChatOpenAI:
    global _llm
    if _llm is None:
        _llm = ChatOpenAI(
            base_url=LM_STUDIO_BASE_URL,
            model=GENERATION_MODEL,
            temperature=TEMPERATURE,
            max_retries=MAX_RETRIES,
            api_key="lm-studio",
        )
        logging.info("[llm] LM Studio client initialised — model=%s", GENERATION_MODEL)
    return _llm


def call_llm(prompt: str, temperature: float = TEMPERATURE, model: str = "") -> str:
    llm = _get_llm()

    if temperature != TEMPERATURE or model:
        llm = ChatOpenAI(
            base_url=LM_STUDIO_BASE_URL,
            model=model or GENERATION_MODEL,
            temperature=temperature,
            max_retries=MAX_RETRIES,
            api_key="lm-studio",
        )

    last_exc: Exception | None = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = llm.invoke(prompt)
            text = response.content if hasattr(response, "content") else response
            if isinstance(text, list):
                text = "".join(str(item) for item in text)
            elif not isinstance(text, str):
                text = str(text)
            if text and text.strip():
                return text.strip()
            logging.warning("[call_llm] attempt=%d empty response", attempt)
        except Exception as exc:
            last_exc = exc
            logging.warning("[call_llm] attempt=%d error: %s", attempt, exc)
        if attempt < MAX_RETRIES:
            time.sleep(2 ** (attempt - 1))

    raise RuntimeError(
        f"LLM call failed after {MAX_RETRIES} attempts. "
        f"Last error: {last_exc or 'empty response'}"
    )
