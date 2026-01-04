"""
Playwright Automation MCP Server

基于 Playwright + Camoufox 的智能网页自动化 MCP Server 系统。
支持自然语言转自动化操作、DOM 变化监听、反爬虫机制，并提供可复用的 Task 流程管理。
"""

from __future__ import annotations

# Core data models
from playwright_mcp.models import (
    # Enums
    StepType,
    TaskStatus,
    ExecutionStatus,
    TaskOutputType,
    BrowserStatus,
    ActionType,
    DOMChangeType,
    CaptchaType,
    ErrorCode,
    # Dataclasses - Task related
    Task,
    TaskStep,
    TaskResult,
    ExecutionLog,
    OutputConfig,
    # Dataclasses - Browser related
    BrowserInstance,
    BrowserPoolConfig,
    ActionConfig,
    ActionResult,
    # Dataclasses - Session related
    Cookie,
    Session,
    # Dataclasses - Fingerprint related
    Fingerprint,
    # Dataclasses - Selector related
    SelectorCandidate,
    SelectorCache,
    NLPSelectorConfig,
    # Dataclasses - DOM related
    DOMChange,
    WatchConfig,
    # Dataclasses - Data extraction related
    ExtractionSchema,
    ExtractedData,
    # Dataclasses - CAPTCHA related
    CaptchaChallenge,
    CaptchaSolution,
    CaptchaSolverConfig,
    # Dataclasses - MCP related
    MCPResponse,
    MCPServerConfig,
)

# Database
from playwright_mcp.database import DatabaseManager

# Fingerprint Manager
from playwright_mcp.fingerprint import (
    FingerprintManager,
    IFingerprintManager,
    ALL_USER_AGENTS,
    WEBGL_CONFIGS,
    SCREEN_RESOLUTIONS,
    TIMEZONES,
    LOCALES,
    COMMON_FONTS,
)

# Browser Pool
from playwright_mcp.browser_pool import (
    BrowserPool,
    IBrowserPool,
    BrowserInstanceWrapper,
)

# Session Manager
from playwright_mcp.session_manager import (
    SessionManager,
    ISessionManager,
)

# Mouse Mover
from playwright_mcp.mouse_mover import (
    IMouseMover,
    BezierMouseMover,
    MouseMoverConfig,
    Point,
)

# Automation Engine
from playwright_mcp.automation import (
    IAutomationEngine,
    AutomationEngine,
    ScrollDirection,
    KeyboardKey,
    ScreenshotOptions,
    ScrollOptions,
    TypeOptions,
)

# DOM Watcher
from playwright_mcp.dom_watcher import (
    IDOMWatcher,
    DOMWatcher,
    WatchHandle,
    create_watch_config,
)

# Data Extractor
from playwright_mcp.data_extractor import (
    IDataExtractor,
    DataExtractor,
    FieldConfig,
    PaginationConfig,
    LLMExtractionConfig,
    create_extraction_schema,
)

# NLP Selector
from playwright_mcp.nlp_selector import (
    INLPSelector,
    NLPSelector,
    LLMClient,
    SelectorVersion,
    NLPSelectorError,
    LLMConversionError,
    SelectorCacheError,
    extract_url_pattern,
    match_url_pattern,
    create_nlp_selector,
)

# Output Transformer
from playwright_mcp.output_transformer import (
    IOutputTransformer,
    RawTransformer,
    JSONTransformer,
    OpenAIChatTransformer,
    OpenAIEmbeddingTransformer,
    AnthropicTransformer,
    MarkdownTransformer,
    CSVTransformer,
    WebhookTransformer,
    TransformerRegistry,
    TemplateRenderer,
)

# Task Manager
from playwright_mcp.task_manager import (
    ITaskManager,
    TaskManager,
    TaskError,
    TaskNotFoundError,
    TaskStepError,
    TaskParameterError,
    TaskExecutionError,
    StepExecutionContext,
    create_task_manager,
)

# CAPTCHA Solver
from playwright_mcp.captcha_solver import (
    ICaptchaSolver,
    BaseCaptchaSolver,
    ManualCaptchaSolver,
    TwoCaptchaSolver,
    AntiCaptchaSolver,
    CapMonsterSolver,
    CaptchaSolverChain,
    CaptchaLogger,
    CaptchaDetector,
    CaptchaSolverError,
    CaptchaTimeoutError,
    CaptchaProviderError,
    CaptchaNotSupportedError,
    create_captcha_solver,
    create_captcha_detector,
)

# MCP Server
from playwright_mcp.server import (
    PlaywrightMCPServer,
    create_mcp_server,
    run_server,
)

# Error Handling
from playwright_mcp.errors import (
    # Base exception
    PlaywrightMCPError,
    # Browser errors
    BrowserError,
    BrowserCrashError,
    BrowserTimeoutError,
    BrowserNotAvailableError,
    # Element errors
    ElementError,
    ElementNotFoundError,
    ElementNotVisibleError,
    ElementNotInteractableError,
    # Selector errors
    SelectorError,
    SelectorInvalidError,
    SelectorAmbiguousError,
    NLPConversionError,
    # Task errors - using aliases to avoid conflict with task_manager
    TaskError as TaskErrorBase,
    TaskNotFoundError as TaskNotFoundErrorBase,
    TaskStepError as TaskStepErrorBase,
    TaskTimeoutError,
    TaskParameterError as TaskParameterErrorBase,
    # Session errors
    SessionError,
    SessionNotFoundError,
    SessionExpiredError,
    CookieInjectionError,
    # CAPTCHA errors
    CaptchaError,
    CaptchaDetectedError,
    CaptchaSolveError,
    CaptchaTimeoutError as CaptchaTimeoutErrorBase,
    # Network errors
    NetworkError,
    NavigationError,
    RateLimitError,
    ProxyError,
    # LLM errors
    LLMError,
    LLMGatewayError,
    LLMResponseInvalidError,
    # Error logging
    ErrorLogEntry,
    ErrorLogger,
    # Screenshot capture
    ScreenshotCapture,
    # Recovery
    RecoveryAction,
    RecoveryStrategy,
    RecoveryManager,
    DEFAULT_RECOVERY_STRATEGIES,
    # Error handler
    ErrorHandler,
    create_error_handler,
    get_error_code_description,
)

__all__ = [
    # Enums
    "StepType",
    "TaskStatus",
    "ExecutionStatus",
    "TaskOutputType",
    "BrowserStatus",
    "ActionType",
    "DOMChangeType",
    "CaptchaType",
    "ErrorCode",
    # Dataclasses - Task related
    "Task",
    "TaskStep",
    "TaskResult",
    "ExecutionLog",
    "OutputConfig",
    # Dataclasses - Browser related
    "BrowserInstance",
    "BrowserPoolConfig",
    "ActionConfig",
    "ActionResult",
    # Dataclasses - Session related
    "Cookie",
    "Session",
    # Dataclasses - Fingerprint related
    "Fingerprint",
    # Dataclasses - Selector related
    "SelectorCandidate",
    "SelectorCache",
    "NLPSelectorConfig",
    # Dataclasses - DOM related
    "DOMChange",
    "WatchConfig",
    # Dataclasses - Data extraction related
    "ExtractionSchema",
    "ExtractedData",
    # Dataclasses - CAPTCHA related
    "CaptchaChallenge",
    "CaptchaSolution",
    "CaptchaSolverConfig",
    # Dataclasses - MCP related
    "MCPResponse",
    "MCPServerConfig",
    # Database
    "DatabaseManager",
    # Fingerprint Manager
    "FingerprintManager",
    "IFingerprintManager",
    "ALL_USER_AGENTS",
    "WEBGL_CONFIGS",
    "SCREEN_RESOLUTIONS",
    "TIMEZONES",
    "LOCALES",
    "COMMON_FONTS",
    # Browser Pool
    "BrowserPool",
    "IBrowserPool",
    "BrowserInstanceWrapper",
    # Session Manager
    "SessionManager",
    "ISessionManager",
    # Mouse Mover
    "IMouseMover",
    "BezierMouseMover",
    "MouseMoverConfig",
    "Point",
    # Automation Engine
    "IAutomationEngine",
    "AutomationEngine",
    "ScrollDirection",
    "KeyboardKey",
    "ScreenshotOptions",
    "ScrollOptions",
    "TypeOptions",
    # DOM Watcher
    "IDOMWatcher",
    "DOMWatcher",
    "WatchHandle",
    "create_watch_config",
    # Data Extractor
    "IDataExtractor",
    "DataExtractor",
    "FieldConfig",
    "PaginationConfig",
    "LLMExtractionConfig",
    "create_extraction_schema",
    # NLP Selector
    "INLPSelector",
    "NLPSelector",
    "LLMClient",
    "SelectorVersion",
    "NLPSelectorError",
    "LLMConversionError",
    "SelectorCacheError",
    "extract_url_pattern",
    "match_url_pattern",
    "create_nlp_selector",
    # Output Transformer
    "IOutputTransformer",
    "RawTransformer",
    "JSONTransformer",
    "OpenAIChatTransformer",
    "OpenAIEmbeddingTransformer",
    "AnthropicTransformer",
    "MarkdownTransformer",
    "CSVTransformer",
    "WebhookTransformer",
    "TransformerRegistry",
    "TemplateRenderer",
    # Task Manager
    "ITaskManager",
    "TaskManager",
    "TaskError",
    "TaskNotFoundError",
    "TaskStepError",
    "TaskParameterError",
    "TaskExecutionError",
    "StepExecutionContext",
    "create_task_manager",
    # CAPTCHA Solver
    "ICaptchaSolver",
    "BaseCaptchaSolver",
    "ManualCaptchaSolver",
    "TwoCaptchaSolver",
    "AntiCaptchaSolver",
    "CapMonsterSolver",
    "CaptchaSolverChain",
    "CaptchaLogger",
    "CaptchaDetector",
    "CaptchaSolverError",
    "CaptchaTimeoutError",
    "CaptchaProviderError",
    "CaptchaNotSupportedError",
    "create_captcha_solver",
    "create_captcha_detector",
    # MCP Server
    "PlaywrightMCPServer",
    "create_mcp_server",
    "run_server",
    # Error Handling - Base exception
    "PlaywrightMCPError",
    # Error Handling - Browser errors
    "BrowserError",
    "BrowserCrashError",
    "BrowserTimeoutError",
    "BrowserNotAvailableError",
    # Error Handling - Element errors
    "ElementError",
    "ElementNotFoundError",
    "ElementNotVisibleError",
    "ElementNotInteractableError",
    # Error Handling - Selector errors
    "SelectorError",
    "SelectorInvalidError",
    "SelectorAmbiguousError",
    "NLPConversionError",
    # Error Handling - Task errors
    "TaskErrorBase",
    "TaskNotFoundErrorBase",
    "TaskStepErrorBase",
    "TaskTimeoutError",
    "TaskParameterErrorBase",
    # Error Handling - Session errors
    "SessionError",
    "SessionNotFoundError",
    "SessionExpiredError",
    "CookieInjectionError",
    # Error Handling - CAPTCHA errors
    "CaptchaError",
    "CaptchaDetectedError",
    "CaptchaSolveError",
    "CaptchaTimeoutErrorBase",
    # Error Handling - Network errors
    "NetworkError",
    "NavigationError",
    "RateLimitError",
    "ProxyError",
    # Error Handling - LLM errors
    "LLMError",
    "LLMGatewayError",
    "LLMResponseInvalidError",
    # Error Handling - Error logging
    "ErrorLogEntry",
    "ErrorLogger",
    # Error Handling - Screenshot capture
    "ScreenshotCapture",
    # Error Handling - Recovery
    "RecoveryAction",
    "RecoveryStrategy",
    "RecoveryManager",
    "DEFAULT_RECOVERY_STRATEGIES",
    # Error Handling - Error handler
    "ErrorHandler",
    "create_error_handler",
    "get_error_code_description",
]
