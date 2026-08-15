"""Tokenizer: English words, CJK unigram+bigram, mixed text, stopwords."""

from paperlens.services.retrieval.tokenizer import tokenize


def test_english_lowercase_and_stopwords() -> None:
    tokens = tokenize("Attention Is All You Need")
    assert "attention" in tokens
    assert "need" in tokens
    assert "is" not in tokens  # 停用词
    assert all(token == token.lower() for token in tokens)


def test_cjk_unigram_and_bigram() -> None:
    tokens = tokenize("检索增强")
    assert tokens == ["检", "索", "增", "强", "检索", "索增", "增强"]


def test_single_cjk_char() -> None:
    assert tokenize("法") == ["法"]


def test_mixed_text() -> None:
    tokens = tokenize("RAG检索增强 Generation")
    assert "rag" in tokens
    assert "generation" in tokens
    assert "检索" in tokens
    assert "增强" in tokens


def test_numbers_and_punctuation() -> None:
    tokens = tokenize("GPT-4o, BLEU=28.4!")
    assert "gpt" in tokens
    assert "4o" in tokens
    assert "bleu" in tokens
    assert "28" in tokens
    assert "4" in tokens


def test_empty_and_symbols() -> None:
    assert tokenize("") == []
    assert tokenize("！！！---") == []


def test_deterministic() -> None:
    assert tokenize("混合 Mixed 文本 Text") == tokenize("混合 Mixed 文本 Text")
