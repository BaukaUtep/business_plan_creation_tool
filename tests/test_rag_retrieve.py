"""
Tests for RAG retrieval system using pytest mocks.

Run with: pytest tests/test_rag_retrieve.py -v
"""
import sys
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock

import pytest

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from rag import retrieve as rag_retrieve


@pytest.fixture
def mock_chunks():
    """Fixture providing sample document chunks."""
    return [
        {
            "text": "План продаж должен включать прогноз выручки по месяцам.",
            "source_file": "guide.pdf",
            "heading_path": "Раздел 3. План продаж",
            "content_type": "method",
            "metadata": {"page_range": "10-12"}
        },
        {
            "text": "Финансовый план включает баланс, отчет о прибылях и убытках.",
            "source_file": "guide.pdf",
            "heading_path": "Раздел 5. Финансовый план",
            "content_type": "definition",
            "metadata": {"page_range": "20-22"}
        },
        {
            "text": "Маркетинговый анализ определяет целевую аудиторию.",
            "source_file": "marketing.pdf",
            "heading_path": "Глава 2. Анализ рынка",
            "content_type": "other",
            "metadata": {"page_range": "5-7"}
        }
    ]


@pytest.fixture
def mock_bm25_index(mock_chunks):
    """Fixture that mocks BM25 index."""
    with patch("rag.retrieve.load_jsonl") as mock_load:
        mock_load.return_value = mock_chunks

        with patch("rag.retrieve.load_bm25") as mock_load_bm25:
            # Mock BM25 object
            mock_bm25_obj = Mock()
            mock_bm25_obj.get_scores.return_value = [0.8, 0.6, 0.4]  # Scores for 3 chunks

            # Return BM25 and corpus
            mock_load_bm25.return_value = (mock_bm25_obj, [[], [], []])

            yield mock_load


def test_retrieve_basic(mock_bm25_index):
    """Test basic retrieval with BM25."""
    results = rag_retrieve.retrieve("План продаж", k=2)

    assert len(results) <= 2
    assert all("score" in r for r in results)
    assert all("text" in r for r in results)


def test_retrieve_with_business_type(mock_bm25_index):
    """Test retrieval with business type filtering."""
    results = rag_retrieve.retrieve(
        "План продаж",
        k=3,
        business_type="services"
    )

    assert len(results) <= 3
    assert all("score" in r for r in results)


def test_tokenize():
    """Test text tokenization."""
    text = "План продаж для кофейни в Алматы"
    tokens = rag_retrieve.tokenize(text)

    assert "план" in tokens
    assert "продаж" in tokens
    assert "для" in tokens
    assert "кофейни" in tokens
    assert "в" in tokens
    assert "алматы" in tokens


def test_cyrillic_ratio():
    """Test Cyrillic character ratio calculation."""
    # Pure Russian text
    assert rag_retrieve.cyrillic_ratio("Бизнес план") > 0.9

    # Mixed text
    ratio = rag_retrieve.cyrillic_ratio("Business план")
    assert 0.3 < ratio < 0.7

    # Pure English text
    assert rag_retrieve.cyrillic_ratio("Business plan") < 0.1

    # Empty text
    assert rag_retrieve.cyrillic_ratio("") == 0.0


def test_expand_query():
    """Test query expansion."""
    # Query with known expansion
    expanded = rag_retrieve.expand_query("грузовые машины")
    assert "грузовые машины" in expanded
    assert "логистика" in expanded or "транспорт" in expanded

    # Query without expansion
    normal = rag_retrieve.expand_query("обычный запрос")
    assert normal == "обычный запрос"


def test_business_keywords():
    """Test business type keyword extraction."""
    # Transportation
    keywords = rag_retrieve.business_keywords("transportation")
    assert any("перевозк" in kw or "транспорт" in kw for kw in keywords)

    # Services
    keywords = rag_retrieve.business_keywords("services")
    assert any("услуг" in kw or "клиент" in kw for kw in keywords)

    # Unknown type
    keywords = rag_retrieve.business_keywords("unknown_type")
    assert keywords == []


def test_apply_relevance_weights(mock_chunks):
    """Test relevance weighting."""
    scores = [1.0, 1.0, 1.0]

    weighted = rag_retrieve.apply_relevance_weights(scores, mock_chunks)

    # method content_type should be boosted
    assert weighted[0] > scores[0]

    # definition content_type should be boosted
    assert weighted[1] > scores[1]

    # other content_type should be reduced
    assert weighted[2] < scores[2]


def test_filter_by_keywords(mock_chunks):
    """Test keyword-based filtering."""
    # Filter by keywords
    keywords = ["продаж", "финанс"]
    matches = rag_retrieve.filter_by_keywords(mock_chunks, keywords)

    # Should match first two chunks (sales and financial)
    assert 0 in matches
    assert 1 in matches

    # No keywords = return all indices
    all_matches = rag_retrieve.filter_by_keywords(mock_chunks, [])
    assert len(all_matches) == len(mock_chunks)


def test_boost_first200(mock_chunks):
    """Test boosting based on keywords in first 200 chars."""
    scores = [1.0, 1.0, 1.0]
    keywords = ["продаж"]

    boosted = rag_retrieve.boost_first200(scores, mock_chunks, keywords)

    # First chunk has "продаж" in first 200 chars
    assert boosted[0] > scores[0]

    # Others don't
    assert boosted[1] == scores[1]
    assert boosted[2] == scores[2]
