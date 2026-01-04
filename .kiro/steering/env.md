---
inclusion: always
---

# Development Environment

## Setup

```bash
# Create virtual environment and install
uv venv
uv pip install -e ".[dev]"

# Install with causal analysis support
uv pip install -e ".[dev,causal]"

# Install with GUI support
uv pip install -e ".[dev,gui]"

# Install all optional dependencies
uv pip install -e ".[dev,causal,gui,gateway,automation]"

# Run tests
uv run pytest tests/
uv run pytest tests/ --cov=src/vbt_backtest --cov=src/factor_management --cov=src/llm_gateway --cov=src/playwright_mcp

# Run GUI
uv run marimo edit src/gui/app.py  # Development mode
uv run marimo run src/gui/app.py   # Production mode

# Run LLM Gateway (指定配置文件)
uv run python -m llm_gateway --config src/llm_gateway/config.yaml
uv run uvicorn llm_gateway:app --reload --host 0.0.0.0 --port 8000  # Development mode

# Run Playwright MCP Server
uv run python -m playwright_mcp
```

## Python Version

- Requires Python 3.9+
- Use type hints from `typing` module for compatibility

## Code Conventions

### Data Structures
- Use `@dataclass` for mutable config/result classes with defaults
- Use `NamedTuple` for immutable data (e.g., `SignalOutput`)
- Use `Protocol` for interface definitions (e.g., `SignalFunction`, `IFactorManager`)
- Use `Enum` for status types (e.g., `FactorStatus`, `AggregationPeriod`, `CausalMethod`)

### VectorBT Integration
- Signal format: boolean `np.ndarray` for `entries`/`exits`
- Use `vbt.Portfolio.from_signals()` for backtest execution
- Factor values as `Optional[np.ndarray]` for RankIC calculation

### Factor Management Integration
- Use `@record_backtest` decorator for automatic backtest recording
- `BacktestRecord.from_backtest_result()` for converting results
- SQLite with FTS5 for document full-text search
- JSON serialization for complex entity fields

### AI API Integration
- OpenAI-compatible format for DeepSeek OCR and LLM
- Configure via `OCRConfig` and `LLMConfig` dataclasses
- Mock API calls in tests

### Causal Analysis Integration
- Use tigramite for PCMCI algorithm
- Use statsmodels for ADF, Johansen tests, and Granger causality test
- Use networkx for causal network construction
- Config dataclasses for all components
- Facade pattern via `FuturesCausalAnalyzer`
- Four analysis methods via `CausalMethod` enum:
  - `PCMCI` - Accurate but slow
  - `GRANGER` - Fast but simple
  - `HYBRID` - Granger prefilter + PCMCI refinement
  - `DYNOTEARS` - Nonlinear causal discovery

### GUI Integration
- Use Marimo for interactive web interface
- Service layer pattern for business logic
- Component-based UI design
- Plotly for interactive charts
- Support data import/export

### LLM Gateway Integration
- Use FastAPI for high-performance API gateway
- YAML configuration with environment variable substitution
- Multi-backend routing with load balancing
- API key authentication and rate limiting (支持 master_api_key)
- Usage tracking with SQLite
- SOCKS5/HTTP proxy support for backend calls
- OpenAI, Anthropic, and Gemini compatible endpoints
- Gemini native API support (provider: "gemini")

### Playwright Automation Integration
- Use FastMCP for MCP server implementation
- Playwright + Camoufox for anti-detection browser automation
- Protocol/ABC for extensible interfaces (ICaptchaSolver, IOutputTransformer)
- SQLite for task, session, fingerprint, and selector cache persistence
- Async/await for all browser operations
- Bezier curves for human-like mouse movement
- LLM gateway integration for NLP selector conversion
- Multiple output formats (JSON, OpenAI, Markdown, CSV, Webhook)

### Parallelism
- Use `ProcessPoolExecutor` for CPU-bound parallel tasks
- Isolate errors per task, don't fail entire batch

### Testing
- Property tests with `hypothesis` (min 100 iterations)
- Fixtures in `tests/conftest.py`, `tests/test_factor_management/conftest.py`, `tests/test_causal/conftest.py`, `tests/test_llm_gateway/conftest.py`, `tests/test_playwright_mcp/conftest.py`
- Test file naming: `test_<module>.py`
- Mock external APIs in factor management, llm_gateway, and playwright_mcp tests

## Comments

- Use Chinese (中文) for business logic comments
- Use English for docstrings and API documentation
