"""Mixed Chinese/English tokenizer for BM25 retrieval.

Deterministic and pure: English/number runs are lowercased word tokens; CJK
runs become unigrams + bigrams ("检索增强" -> 检,索,增,强,检索,索增,增强).
Only a small English stopword list is filtered; CJK single chars are kept.
"""

import re

# CJK Unified Ideographs (O-9FFF), Extension A (㐀-䶿), Compat (豈-﫿).
_CJK_CLASS = "㐀-䶿一-鿿豈-﫿"
_SEGMENT_RE = re.compile(rf"[a-z0-9]+|[{_CJK_CLASS}]+")
_CJK_RE = re.compile(rf"^[{_CJK_CLASS}]")

_ENGLISH_STOPWORDS = frozenset(
    {
        "a", "an", "the", "and", "or", "of", "to", "in", "on", "for", "with",
        "is", "are", "was", "were", "be", "been", "by", "at", "as", "it",
        "this", "that", "these", "those", "we", "our", "their", "its",
    }
)


def tokenize(text: str) -> list[str]:
    """Tokenize mixed Chinese/English text into BM25 terms."""
    tokens: list[str] = []
    for segment in _SEGMENT_RE.findall(text.lower()):
        if _CJK_RE.match(segment):
            tokens.extend(segment)  # unigrams
            tokens.extend(
                segment[i] + segment[i + 1] for i in range(len(segment) - 1)
            )  # bigrams
        elif segment not in _ENGLISH_STOPWORDS:
            tokens.append(segment)
    return tokens
