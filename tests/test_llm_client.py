"""
Tests for LLM client using pytest mocks.

Run with: pytest tests/test_llm_client.py -v
"""
import sys
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from core import llm_client


@pytest.fixture
def mock_genai_client():
    """Fixture that provides a mocked Gemini client."""
    with patch("core.llm_client.genai") as mock_genai:
        # Mock the client
        mock_client = Mock()
        mock_genai.Client.return_value = mock_client

        # Mock the response
        mock_response = Mock()
        mock_response.text = "Раздел: План продаж\n\nОписание бизнес-плана для кофейни."
        mock_client.models.generate_content.return_value = mock_response

        # Mock model list
        mock_model = Mock()
        mock_model.name = "models/gemini-2.5-flash"
        mock_model.supported_generation_methods = ["generateContent"]
        mock_client.models.list.return_value = [mock_model]

        yield mock_genai


@pytest.fixture
def mock_api_key():
    """Fixture that mocks API key resolution."""
    with patch("core.llm_client.llm_config.resolve_api_key") as mock_resolve:
        mock_resolve.return_value = ("fake_api_key", "GEMINI_API_KEY", [])
        yield mock_resolve


@pytest.fixture
def mock_debug_off():
    """Fixture that disables debug logging."""
    with patch("core.llm_client.llm_config.should_debug", return_value=False):
        yield


def test_generate_text_success(mock_genai_client, mock_api_key, mock_debug_off, capsys):
    """Test successful text generation with mocked Gemini API."""
    system_prompt = "You are a business plan expert."
    user_prompt = "Write a sales plan section for a coffee shop."

    result = llm_client.generate_text(system_prompt, user_prompt)

    assert result == "Раздел: План продаж\n\nОписание бизнес-плана для кофейни."

    # Verify API was called correctly
    mock_genai_client.Client.assert_called_once_with(api_key="fake_api_key")

    # Check printed output
    captured = capsys.readouterr()
    assert "LLM mode: gemini" in captured.out
    assert "GEMINI_API_KEY" in captured.out


def test_generate_text_no_api_key(mock_genai_client, mock_debug_off):
    """Test that generate_text raises error when no API key is found."""
    with patch("core.llm_client.llm_config.resolve_api_key") as mock_resolve:
        mock_resolve.return_value = ("", None, [("GEMINI_API_KEY", False)])

        with pytest.raises(RuntimeError, match="No Gemini API key found"):
            llm_client.generate_text("system", "user")


def test_generate_text_genai_unavailable(mock_api_key, mock_debug_off):
    """Test that generate_text raises error when genai package is unavailable."""
    with patch("core.llm_client.genai", None):
        with pytest.raises(RuntimeError, match="Gemini client not available"):
            llm_client.generate_text("system", "user")


def test_format_chunk_citations():
    """Test formatting of RAG chunk citations."""
    chunks = [
        {
            "source_file": "business_planning_guide.pdf",
            "metadata": {"page_range": "10-12"},
            "text": "План продаж должен включать прогноз по месяцам..."
        },
        {
            "source_file": "marketing_handbook.pdf",
            "heading_path": "Глава 3. Страница 45",
            "text": "Маркетинговая стратегия определяет целевую аудиторию и каналы продвижения."
        }
    ]

    result = llm_client.format_chunk_citations(chunks)

    assert "business_planning_guide.pdf, стр. 10-12" in result
    assert "marketing_handbook.pdf, стр. 45-45" in result
    assert "План продаж" in result
    assert "Маркетинговая стратегия" in result


def test_format_chunk_citations_empty():
    """Test formatting with empty chunk list."""
    result = llm_client.format_chunk_citations([])
    assert result == ""


@pytest.mark.parametrize("retry_message,expected_delay", [
    ("retry in 5.5s", 5.5),
    ("retry in 10s", 10.0),
    ("no retry info", 0.0),
])
def test_retry_delay_extraction(retry_message, expected_delay):
    """Test extraction of retry delay from exception messages."""
    exc = Exception(retry_message)
    delay = llm_client._retry_delay_from_exc(exc)
    assert delay == expected_delay
