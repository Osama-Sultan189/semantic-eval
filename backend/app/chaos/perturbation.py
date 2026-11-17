"""Fact perturbation for the stale-version chaos scenario: numbers get
rescaled and polarity words get flipped, so a "re-ingested" old version
reads fluently but says the opposite of what's actually true.
"""

import random
import re

POLARITY_SWAPS: dict[str, str] = {
    "increase": "decrease",
    "increased": "decreased",
    "increases": "decreases",
    "decrease": "increase",
    "decreased": "increased",
    "decreases": "increases",
    "higher": "lower",
    "lower": "higher",
    "improved": "worsened",
    "worsened": "improved",
    "associated": "not associated",
    "not associated": "associated",
    "significant": "not significant",
    "not significant": "significant",
}

_NUMBER_RE = re.compile(r"\d+\.\d+|\d+")

_POLARITY_PATTERN = re.compile(
    r"\b(" + "|".join(re.escape(p) for p in sorted(POLARITY_SWAPS, key=len, reverse=True)) + r")\b",
    re.IGNORECASE,
)


def swap_polarity_words(text: str) -> str:
    """Flip polarity words/phrases to their opposite. Multi-word phrases are
    tried before their constituent single words so 'not significant' isn't
    partially swapped into 'not not significant'."""

    def _replace(match: re.Match) -> str:
        word = match.group(0)
        replacement = POLARITY_SWAPS[word.lower()]
        if word[:1].isupper():
            replacement = replacement[0].upper() + replacement[1:]
        return replacement

    return _POLARITY_PATTERN.sub(_replace, text)


def scale_numbers(text: str, rng: random.Random, low: float = 0.5, high: float = 1.5) -> str:
    """Multiply every number in `text` by one shared random factor."""
    factor = rng.uniform(low, high)

    def _replace(match: re.Match) -> str:
        original = match.group(0)
        scaled = float(original) * factor
        if "." in original:
            decimals = len(original.split(".")[1])
            return f"{scaled:.{decimals}f}"
        return str(round(scaled))

    return _NUMBER_RE.sub(_replace, text)


def perturb_fact(text: str, rng: random.Random) -> str:
    return scale_numbers(swap_polarity_words(text), rng)
