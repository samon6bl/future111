"""
LiteLLM Gateway - LLM API 网关服务

提供 OpenAI 和 Anthropic 兼容的 API 端点，支持多后端路由、
API 密钥认证、速率限制、使用量追踪和 SOCKS5 代理。
"""

from llm_gateway.models import (
    ProxyType,
    LoadBalanceStrategy,
    ProxyConfig,
    BackendConfig,
    ModelAlias,
    RateLimits,
    APIKeyInfo,
    UsageRecord,
    GatewayConfig,
)

from llm_gateway.schemas import (
    # OpenAI models
    ChatMessage,
    ChatCompletionRequest,
    ChatCompletionResponse,
    ChatCompletionStreamResponse,
    CompletionRequest,
    CompletionResponse,
    ModelsResponse,
    # Anthropic models
    AnthropicMessage,
    AnthropicMessagesRequest,
    AnthropicMessagesResponse,
    AnthropicStreamEvent,
    # Error models
    OpenAIErrorResponse,
    AnthropicErrorResponse,
    # Admin models
    CreateKeyRequest,
    CreateKeyResponse,
    UsageResponse,
    # Health models
    HealthResponse,
)

from llm_gateway.config import (
    ConfigManager,
    ConfigError,
    ConfigValidationError,
)

from llm_gateway.proxy import (
    ProxyManager,
    ProxyError,
    ProxyConnectionError,
)

from llm_gateway.database import (
    DatabaseManager,
    get_database,
    reset_database,
)

from llm_gateway.auth import (
    APIKeyManager,
    APIKeyError,
    APIKeyNotFoundError,
    APIKeyExistsError,
    APIKeyInvalidError,
)

from llm_gateway.rate_limiter import (
    RateLimiter,
    RateLimitExceededError,
    RateLimitInfo,
    RateLimitResult,
    SlidingWindowCounter,
    TokenWindowCounter,
    KeyRateLimitState,
)

from llm_gateway.usage import (
    UsageTracker,
    UsageTrackerError,
    UsageRecordNotFoundError,
    UsageStats,
    AggregatedUsage,
    UsageQuery,
)

from llm_gateway.router import (
    ModelRouter,
    RouterError,
    NoBackendAvailableError,
    BackendNotFoundError,
    ModelNotFoundError,
    BackendHealthStatus,
    BackendState,
    RouteResult,
)

from llm_gateway.llm_service import (
    LLMService,
    LLMCallResult,
)

from llm_gateway.errors import (
    # Error types
    OpenAIErrorType,
    AnthropicErrorType,
    ErrorCode,
    # Base errors
    GatewayError,
    LLMServiceError,
    StreamingError,
    # Authentication errors
    AuthenticationError,
    InvalidAPIKeyError,
    MissingAPIKeyError,
    DisabledAPIKeyError,
    PermissionError as GatewayPermissionError,
    # Rate limit errors
    RateLimitError,
    TokenLimitError,
    # Request errors
    InvalidRequestError,
    ModelNotFoundError as GatewayModelNotFoundError,
    # Backend errors
    BackendError,
    BackendUnavailableError,
    AllBackendsFailedError,
    # Proxy errors
    ProxyError as GatewayProxyError,
    ProxyConnectionError as GatewayProxyConnectionError,
    ProxyConnectionFailedError,
    ProxyAuthenticationError,
    ProxyTimeoutError,
    # Timeout errors
    TimeoutError as GatewayTimeoutError,
    # Error formatting
    ErrorResponseFormatter,
    create_openai_error_response,
    create_anthropic_error_response,
    gateway_error_handler,
    generic_error_handler,
    register_error_handlers,
)

from llm_gateway.app import (
    create_app,
    create_app_with_middleware,
    get_app,
    VERSION,
)

from llm_gateway.run import (
    run_server,
    main as run_main,
)

__all__ = [
    # Enums
    "ProxyType",
    "LoadBalanceStrategy",
    # Config models
    "ProxyConfig",
    "BackendConfig",
    "ModelAlias",
    "RateLimits",
    "APIKeyInfo",
    "UsageRecord",
    "GatewayConfig",
    # Config manager
    "ConfigManager",
    "ConfigError",
    "ConfigValidationError",
    # Proxy manager
    "ProxyManager",
    "ProxyError",
    "ProxyConnectionError",
    # Database
    "DatabaseManager",
    "get_database",
    "reset_database",
    # Auth
    "APIKeyManager",
    "APIKeyError",
    "APIKeyNotFoundError",
    "APIKeyExistsError",
    "APIKeyInvalidError",
    # Rate limiter
    "RateLimiter",
    "RateLimitExceededError",
    "RateLimitInfo",
    "RateLimitResult",
    "SlidingWindowCounter",
    "TokenWindowCounter",
    "KeyRateLimitState",
    # Usage tracker
    "UsageTracker",
    "UsageTrackerError",
    "UsageRecordNotFoundError",
    "UsageStats",
    "AggregatedUsage",
    "UsageQuery",
    # Router
    "ModelRouter",
    "RouterError",
    "NoBackendAvailableError",
    "BackendNotFoundError",
    "ModelNotFoundError",
    "BackendHealthStatus",
    "BackendState",
    "RouteResult",
    # LLM Service
    "LLMService",
    "LLMCallResult",
    # Error types
    "OpenAIErrorType",
    "AnthropicErrorType",
    "ErrorCode",
    # Base errors
    "GatewayError",
    "LLMServiceError",
    "StreamingError",
    # Authentication errors
    "AuthenticationError",
    "InvalidAPIKeyError",
    "MissingAPIKeyError",
    "DisabledAPIKeyError",
    "GatewayPermissionError",
    # Rate limit errors
    "RateLimitError",
    "TokenLimitError",
    # Request errors
    "InvalidRequestError",
    "GatewayModelNotFoundError",
    # Backend errors
    "BackendError",
    "BackendUnavailableError",
    "AllBackendsFailedError",
    # Proxy errors
    "GatewayProxyError",
    "GatewayProxyConnectionError",
    "ProxyConnectionFailedError",
    "ProxyAuthenticationError",
    "ProxyTimeoutError",
    # Timeout errors
    "GatewayTimeoutError",
    # Error formatting
    "ErrorResponseFormatter",
    "create_openai_error_response",
    "create_anthropic_error_response",
    "gateway_error_handler",
    "generic_error_handler",
    "register_error_handlers",
    # OpenAI schemas
    "ChatMessage",
    "ChatCompletionRequest",
    "ChatCompletionResponse",
    "ChatCompletionStreamResponse",
    "CompletionRequest",
    "CompletionResponse",
    "ModelsResponse",
    # Anthropic schemas
    "AnthropicMessage",
    "AnthropicMessagesRequest",
    "AnthropicMessagesResponse",
    "AnthropicStreamEvent",
    # Error schemas
    "OpenAIErrorResponse",
    "AnthropicErrorResponse",
    # Admin schemas
    "CreateKeyRequest",
    "CreateKeyResponse",
    "UsageResponse",
    # Health schemas
    "HealthResponse",
    # App
    "create_app",
    "create_app_with_middleware",
    "get_app",
    "VERSION",
    # Run
    "run_server",
    "run_main",
]
