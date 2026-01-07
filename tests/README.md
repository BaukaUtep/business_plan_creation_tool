# Tests

This directory contains pytest-based tests for the Business Plan Generator.

## Setup

Install test dependencies:

```bash
pip install pytest pytest-mock
```

## Running Tests

Run all tests:

```bash
pytest
```

Run specific test file:

```bash
pytest tests/test_llm_client.py -v
pytest tests/test_rag_retrieve.py -v
```

Run tests with coverage:

```bash
pip install pytest-cov
pytest --cov=src --cov-report=html
```

## Test Structure

- `test_llm_client.py` - Tests for LLM client with mocked Gemini API
- `test_rag_retrieve.py` - Tests for RAG retrieval system
- `test_generate.py` - Legacy test file (can be removed)

## Writing Tests

All tests use pytest fixtures and mocks instead of runtime mock mode:

```python
from unittest.mock import Mock, patch
import pytest

@pytest.fixture
def mock_api():
    with patch("module.api_call") as mock:
        mock.return_value = "mocked response"
        yield mock

def test_something(mock_api):
    result = my_function()
    assert result == "expected"
    mock_api.assert_called_once()
```

## Best Practices

1. Use `@pytest.fixture` for reusable test setup
2. Use `unittest.mock.patch` to mock external dependencies
3. Mock the Gemini API in all tests (no real API calls)
4. Keep tests fast and isolated
5. Use descriptive test names: `test_<feature>_<scenario>`
