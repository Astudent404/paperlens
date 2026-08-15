"""Prompt loading and {{var}} rendering."""

import pytest

from paperlens.core.exceptions import ConfigError
from paperlens.services.analysis.prompt_loader import load_prompt, render


def test_load_existing_prompts() -> None:
    for name in (
        "system", "metadata", "problem", "method", "experiments",
        "limitations", "classification", "synthesis", "json_repair",
    ):
        content = load_prompt(name)
        assert content.strip()


def test_load_missing_prompt_raises() -> None:
    with pytest.raises(ConfigError):
        load_prompt("nonexistent_prompt")


def test_render_substitutes_variables() -> None:
    assert render("Hello {{name}}!", name="world") == "Hello world!"
    assert render("{{a}} {{ b }}", a="1", b="2") == "1 2"


def test_render_missing_variable_raises() -> None:
    with pytest.raises(ConfigError):
        render(" chunks: {{document_chunks}}")


def test_render_ignores_extra_variables() -> None:
    assert render("{{a}}", a="1", b="2") == "1"


def test_stage_prompts_use_document_chunks_variable() -> None:
    for name in ("metadata", "problem", "method", "experiments", "limitations"):
        assert "{{document_chunks}}" in load_prompt(name)
