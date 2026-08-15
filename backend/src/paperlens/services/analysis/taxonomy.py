"""Taxonomy loading (config/taxonomy.yaml): closed category set + tag aliases."""

from pathlib import Path

import yaml
from pydantic import BaseModel, Field

from paperlens.core.config import REPO_ROOT
from paperlens.core.constants import TAXONOMY_FILENAME


class TaxonomyCategory(BaseModel):
    name: str
    description: str = ""


class Taxonomy(BaseModel):
    categories: list[TaxonomyCategory] = Field(default_factory=list)
    tag_aliases: dict[str, str] = Field(default_factory=dict)

    @property
    def category_names(self) -> set[str]:
        return {category.name for category in self.categories}

    def alias_for(self, tag: str) -> str | None:
        """Canonical form for a tag, looked up case-insensitively."""
        return self.tag_aliases.get(tag.strip().lower())

    def format_for_prompt(self) -> str:
        return "\n".join(f"- {c.name}: {c.description}" for c in self.categories)


def load_taxonomy(path: Path | None = None) -> Taxonomy:
    """Load the taxonomy YAML (defaults to the repo's config/taxonomy.yaml)."""
    path = path or (REPO_ROOT / TAXONOMY_FILENAME)
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return Taxonomy.model_validate(data)
