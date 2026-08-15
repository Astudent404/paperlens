"""ArxivResolver and SourceResolverChain behavior."""

import pytest

from paperlens.core.exceptions import SourceResolveError
from paperlens.domain.enums import SourceType
from paperlens.providers.source.arxiv import ArxivResolver
from paperlens.providers.source.direct_pdf import DirectPdfResolver
from paperlens.services.ingestion.source_resolver import SourceResolverChain


@pytest.fixture
def resolver() -> ArxivResolver:
    return ArxivResolver()


@pytest.fixture
def chain() -> SourceResolverChain:
    return SourceResolverChain([ArxivResolver(), DirectPdfResolver()])


class TestArxivResolver:
    @pytest.mark.parametrize(
        "url",
        [
            "https://arxiv.org/abs/2101.12345",
            "https://arxiv.org/pdf/2101.12345",
            "https://arxiv.org/pdf/2101.12345.pdf",
            "https://arxiv.org/abs/2101.12345v2",
        ],
    )
    def test_can_handle(self, resolver: ArxivResolver, url: str) -> None:
        assert resolver.can_handle(url)
        assert not resolver.can_handle("https://example.com/paper.pdf")

    async def test_abs_url(self, resolver: ArxivResolver) -> None:
        source = await resolver.resolve("https://arxiv.org/abs/2101.12345")
        assert source.source_type is SourceType.ARXIV
        assert source.arxiv_id == "2101.12345"
        assert source.canonical_url == "https://arxiv.org/abs/2101.12345"
        assert source.pdf_url == "https://arxiv.org/pdf/2101.12345"
        assert source.original_url == "https://arxiv.org/abs/2101.12345"

    async def test_pdf_url_with_suffix(self, resolver: ArxivResolver) -> None:
        source = await resolver.resolve("https://arxiv.org/pdf/2101.12345.pdf")
        assert source.arxiv_id == "2101.12345"
        assert source.pdf_url == "https://arxiv.org/pdf/2101.12345"

    async def test_versioned_id(self, resolver: ArxivResolver) -> None:
        source = await resolver.resolve("https://arxiv.org/abs/2101.12345v2")
        assert source.arxiv_id == "2101.12345v2"
        assert source.pdf_url == "https://arxiv.org/pdf/2101.12345v2"

    async def test_old_style_id(self, resolver: ArxivResolver) -> None:
        source = await resolver.resolve("https://arxiv.org/abs/cs/0501001")
        assert source.arxiv_id == "cs/0501001"
        assert source.pdf_url == "https://arxiv.org/pdf/cs/0501001"

    async def test_old_style_with_subject_class(self, resolver: ArxivResolver) -> None:
        source = await resolver.resolve("https://arxiv.org/abs/math.GT/0309136")
        assert source.arxiv_id == "math.GT/0309136"

    @pytest.mark.parametrize(
        "url",
        [
            "https://arxiv.org/abs/xyz",
            "https://arxiv.org/abs/",
            "https://arxiv.org/abs/2101.123456789",
            "https://arxiv.org/list/cs.AI/recent",
        ],
    )
    async def test_invalid_id_rejected(self, resolver: ArxivResolver, url: str) -> None:
        with pytest.raises(SourceResolveError) as exc_info:
            await resolver.resolve(url)
        assert exc_info.value.code == "SOURCE_INVALID"
        assert exc_info.value.retryable is False


class TestResolverChain:
    async def test_arxiv_matched_first(self, chain: SourceResolverChain) -> None:
        source = await chain.resolve("https://arxiv.org/abs/2101.12345")
        assert source.source_type is SourceType.ARXIV

    async def test_direct_pdf_fallback(self, chain: SourceResolverChain) -> None:
        source = await chain.resolve("https://example.com/some/paper.pdf")
        assert source.source_type is SourceType.DIRECT_PDF
        assert source.pdf_url == "https://example.com/some/paper.pdf"
        assert source.canonical_url is None
        assert source.arxiv_id is None

    @pytest.mark.parametrize(
        "url",
        [
            "file:///etc/passwd",
            "ftp://example.com/paper.pdf",
            "",
            "   ",
            "not-a-url",
            "http://",
        ],
    )
    async def test_bad_urls_rejected(self, chain: SourceResolverChain, url: str) -> None:
        with pytest.raises(SourceResolveError) as exc_info:
            await chain.resolve(url)
        assert exc_info.value.retryable is False
        assert exc_info.value.message  # 中文可读
