import json
import re

_FENCE = re.compile(r"^```[^\n]*\n(.*?)^```", re.DOTALL | re.MULTILINE)
_OPENERS = "{["
_CLOSERS = "}]"


class ModelResponseError(ValueError):
    pass


def parse_model_json(raw: str | None) -> dict:
    text = (raw or "").strip()
    if not text:
        raise ModelResponseError("empty model response")

    for candidate in _candidates(text):
        try:
            value = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            return value

    raise ModelResponseError(f"no JSON object in model response: {text[:200]!r}")


def _candidates(text: str):
    yield text
    for match in _FENCE.finditer(text):
        yield match.group(1)
    start = min((i for i in map(text.find, _OPENERS) if i != -1), default=-1)
    end = max(map(text.rfind, _CLOSERS))
    if start != -1 and end > start:
        yield text[start : end + 1]
