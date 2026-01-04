---
inclusion: always
---

# Tech Stack & Conventions

## Language & Runtime

- Python 3.9+ required
- Use type hints for all function signatures and class attributes
- Prefer `from __future__ import annotations` for forward references

## Core Dependencies

| Package | Purpose |
|---------|---------|
| `vectorbt>=0.26.0` | Backtest engine via `vbt.Portfolio.from_signals()` |
| `pandas>=1.5.0` | Price series, result DataFrames |
| `numpy>=1.23.0` | Signal arrays, numerical operations |
| `scipy>=1.9.0` | `scipy.stats.spearmanr` for RankIC calculation |
| `tqdm>=4.64.0` | Progress bars |
| `openai>=1.0.0` | LLM API calls (OpenAI-compatible) |
| `httpx>=0.25.0` | HTTP client for API requests |

### Causal Analysis Dependencies (optional)

| Package | Purpose |
|---------|---------|
| `tigramite>=5.2.0` | PCMCI causal discovery algorithm |
| `statsmodels>=0.14.0` | ADF test, Johansen cointegration test, Granger causality test |
| `networkx>=3.0` | Causal network graph construction |
| `matplotlib>=3.7.0` | Visualization |

### GUI Dependencies (optional)

| Package | Purpose |
|---------|---------|
| `marimo>=0.1.0` | Interactive notebook/app framework |
| `plotly>=5.0.0` | Interactive charts |

### LLM Gateway Dependencies (optional)

| Package | Purpose |
|---------|---------|
| `fastapi>=0.100.0` | Web framework for API gateway |
| `uvicorn>=0.23.0` | ASGI server |
| `httpx>=0.25.0` | HTTP client for backend calls |
| `httpx-socks>=0.7.0` | SOCKS5 proxy support |
| `pyyaml>=6.0` | YAML configuration parsing |

### Playwright Automation Dependencies (optional)

| Package | Purpose |
|---------|---------|
| `mcp>=1.0.0` | Model Context Protocol server framework |
| `playwright>=1.40.0` | Browser automation |
| `camoufox>=0.3.0` | Anti-detection Firefox browser |
| `httpx>=0.25.0` | HTTP client for LLM gateway calls |
| `jinja2>=3.0.0` | Template rendering for output transformation |

## Build & Package Management

- Package manager: `uv`
- Source locations: `src/vbt_backtest/`, `src/factor_management/`, `src/gui/`, `src/llm_gateway/`, `src/playwright_mcp/`
- Virtual environment: `.venv/`
- Config: `pyproject.toml`

## Code Patterns (MUST follow)

### Data Structures
- Use `@dataclass` for mutable config/result classes (e.g., `BacktestConfig`, `BacktestResult`, `Factor`, `Category`)
- Use `NamedTuple` for immutable data (e.g., `SignalOutput`)
- Use `@runtime_checkable` `Protocol` for interfaces (e.g., `SignalFunction`, `IFactorManager`)
- Use `Enum` for status types (e.g., `FactorStatus`, `AggregationPeriod`, `CausalMethod`)

### Type Annotations
```python
from typing import Dict, Any, Optional, Protocol, Union, List
from dataclasses import dataclass, field
from enum import Enum
```

### Signal Format (vectorbt compatibility)
- Entry/exit signals MUST be `np.ndarray` with `dtype=bool`
- Always convert with `np.asarray(signal, dtype=bool)`
- Handle NaN values: `entries.fillna(False).values`

### Database Patterns (factor_management)
- Use SQLite with FTS5 for full-text search
- JSON serialization for complex fields (parameters, metadata)
- Foreign key cascades for deletion integrity
- Repository pattern for data access

### AI Integration Patterns
- OpenAI-compatible API format for DeepSeek
- Configurable endpoints via `OCRConfig`, `LLMConfig`
- JSON Schema validation for LLM extraction results
- Conversation history for iterative refinement

### GUI文档提取Patterns (gui)
- 使用 `@dataclass` 定义状态管理数据类 (ExtractionPageState, ExtractionComponents)
- 状态机模式: uploaded → ocr_extracted → llm_parsed → created
- Marimo reactive cell模型: 组件创建和值访问分离
- API密钥验证: 检查非空且长度>10字符 (validate_api_key)
- 文件大小限制: 10MB (extract_from_document)
- 错误处理: 所有API调用包含异常捕获和友好错误消息
- 工作流状态验证: verify_step_transition(), can_perform_*() 方法

### Causal Analysis Patterns (vbt_backtest.causal)
- Use tigramite for PCMCI algorithm
- Use statsmodels for Granger causality test
- Config dataclasses for all components (e.g., `PCMCIConfig`, `StabilityConfig`, `GrangerConfig`, `NonlinearConfig`)
- Result dataclasses for all outputs (e.g., `CausalEdge`, `StableCausalEdge`, `GrangerResult`)
- Facade pattern via `FuturesCausalAnalyzer`
- Four analysis methods: PCMCI (accurate), Granger (fast), Hybrid (balanced), DYNOTEARS (nonlinear)
- `CausalMethod` enum for method selection

### LLM Gateway Patterns (llm_gateway)
- Use dataclasses for all models (e.g., `GatewayConfig`, `BackendConfig`, `APIKeyInfo`)
- Use Enum for types (e.g., `ProxyType`, `LoadBalanceStrategy`)
- FastAPI with async/await for high concurrency
- Middleware pattern for auth, logging, rate limiting
- YAML config with environment variable substitution
- SQLite for API keys and usage tracking
- httpx for async HTTP client with proxy support
- Master API key support for authentication (`master_api_key` in config)
- Multi-provider support: OpenAI, Anthropic, Gemini (native API)

### Playwright Automation Patterns (playwright_mcp)
- Use dataclasses for all models (e.g., `Task`, `TaskStep`, `Session`, `Fingerprint`)
- Use Enum for types (e.g., `StepType`, `TaskStatus`, `CaptchaType`, `ErrorCode`)
- FastMCP framework for MCP server implementation
- Protocol/ABC for extensible interfaces (e.g., `ICaptchaSolver`, `IOutputTransformer`)
- SQLite for task, session, fingerprint, and selector cache persistence
- Async/await for browser operations
- Bezier curves for human-like mouse movement
- LLM gateway integration for NLP selector conversion

### Parallelization
- Use `concurrent.futures.ProcessPoolExecutor` for CPU-bound tasks
- Isolate errors per task; never crash the entire batch

### Docstrings
- Use Chinese for business logic explanations
- Use English for technical API descriptions
- Include Args, Returns, Raises sections

## Testing

- Framework: `pytest` + `hypothesis`
- Property tests: minimum 100 iterations via `@settings(max_examples=100)`
- Test files: `tests/test_*.py`
- Fixtures in: `tests/conftest.py`, `tests/test_factor_management/conftest.py`, `tests/test_causal/conftest.py`, `tests/test_llm_gateway/conftest.py`, `tests/test_playwright_mcp/conftest.py`
- Mock external APIs (DeepSeek, OpenAI, browser) in tests

## Common Commands

```bash
# Setup
uv venv && uv pip install -e ".[dev]"

# Install with causal analysis support
uv pip install -e ".[dev,causal]"

# Run all tests
uv run pytest tests/

# Run with coverage
uv run pytest tests/ --cov=src/vbt_backtest --cov=src/factor_management

# Run property tests only
uv run pytest tests/ -k "property"

# Run factor management tests
uv run pytest tests/test_factor_management/

# Run causal analysis tests
uv run pytest tests/test_causal/

# Run GUI (development mode)
uv run marimo edit src/gui/app.py

# Run GUI (production mode)
uv run marimo run src/gui/app.py

# Run LLM Gateway (指定配置文件)
uv run python -m llm_gateway --config src/llm_gateway/config.yaml

# Run LLM Gateway (development mode)
uv run uvicorn llm_gateway:app --reload --host 0.0.0.0 --port 8000

# Run Playwright MCP Server
uv run python -m playwright_mcp
```

## Import Conventions

```python
# Standard library
from dataclasses import dataclass, field
from typing import Dict, Any, Optional, List
from datetime import datetime
from enum import Enum
import uuid

# Third-party
import numpy as np
import pandas as pd
import vectorbt as vbt

# Local - vbt_backtest
from vbt_backtest import (
    VectorBTBacktester,
    ParameterGrid,
    SignalOutput,
    BacktestResult,
    BacktestConfig,
    TickAggregator,        # Tick数据聚合（从causal模块复用）
    TickAggregatorConfig,
    AggregatedData,
)

# Local - vbt_backtest.causal
from vbt_backtest.causal import (
    FuturesCausalAnalyzer,
    CausalAnalysisResult,
    CausalEdge,
    StableCausalEdge,
    CausalMethod,
    GrangerAnalyzer,
    GrangerConfig,
    GrangerResult,
    HybridAnalyzer,
    HybridStats,
    DYNOTEARSAnalyzer,
    DYNOTEARSConfig,
    NonlinearConfig,
    NonlinearStats,
)

# Local - factor_management
from factor_management import FactorManagementSystem
from factor_management.models import Factor, Category, BacktestRecord
from factor_management.integration import record_backtest

# Local - gui
from gui.services import FactorService, BacktestService, CausalService
from gui.components import create_chart, DataLoader, ParameterForm

# Local - llm_gateway
from llm_gateway import (
    GatewayConfig,
    BackendConfig,
    ProxyConfig,
    ModelAlias,
    RateLimits,
    APIKeyInfo,
    UsageRecord,
    ProxyType,
    LoadBalanceStrategy,
    ConfigManager,
    APIKeyManager,
    RateLimiter,
    UsageTracker,
    ModelRouter,
    ProxyManager,
    LLMService as GatewayLLMService,
    create_app,
)

# Local - playwright_mcp
from playwright_mcp import (
    # Enums
    StepType,
    TaskStatus,
    ExecutionStatus,
    TaskOutputType,
    BrowserStatus,
    CaptchaType,
    ErrorCode,
    # Task related
    Task,
    TaskStep,
    TaskResult,
    OutputConfig,
    # Browser related
    BrowserPool,
    BrowserPoolConfig,
    BrowserInstance,
    # Session related
    SessionManager,
    Session,
    Cookie,
    # Fingerprint related
    FingerprintManager,
    Fingerprint,
    # Automation
    AutomationEngine,
    NLPSelector,
    DOMWatcher,
    DataExtractor,
    TaskManager,
    # CAPTCHA
    CaptchaSolver,
    CaptchaChallenge,
    CaptchaSolution,
    # MCP Server
    PlaywrightMCPServer,
    MCPServerConfig,
    create_mcp_server,
    run_server,
)
```
