# Requirements Document

## Introduction

LiteLLM Gateway 是一个基于 LiteLLM 库的 LLM API 网关服务，提供 OpenAI 和 Anthropic 兼容的 API 端点。该网关允许用户通过统一的接口访问多种 LLM 后端（如 DeepSeek、本地模型、OpenAI、Anthropic 等），支持 API 密钥管理、请求路由、负载均衡和使用量追踪。

## Glossary

- **Gateway**: LLM API 网关服务，接收客户端请求并转发到后端 LLM 提供商
- **LiteLLM**: Python 库，提供统一的 LLM API 调用接口
- **Provider**: LLM 服务提供商（如 OpenAI、Anthropic、DeepSeek 等）
- **Model_Router**: 模型路由器，根据配置将请求路由到不同的后端模型
- **API_Key_Manager**: API 密钥管理器，验证和管理客户端 API 密钥
- **Rate_Limiter**: 速率限制器，控制请求频率
- **Usage_Tracker**: 使用量追踪器，记录 token 使用量和请求统计

## Requirements

### Requirement 1: OpenAI 兼容 API 端点

**User Story:** As a developer, I want to access LLM services through OpenAI-compatible API endpoints, so that I can use existing OpenAI client libraries without modification.

#### Acceptance Criteria

1. WHEN a client sends a POST request to `/v1/chat/completions` THEN the Gateway SHALL accept the request in OpenAI chat completion format
2. WHEN a client sends a POST request to `/v1/completions` THEN the Gateway SHALL accept the request in OpenAI completion format
3. WHEN a client requests streaming response with `stream=true` THEN the Gateway SHALL return Server-Sent Events (SSE) in OpenAI format
4. WHEN a client sends a GET request to `/v1/models` THEN the Gateway SHALL return available models in OpenAI format
5. THE Gateway SHALL support all standard OpenAI chat completion parameters (temperature, max_tokens, top_p, etc.)

### Requirement 2: Anthropic 兼容 API 端点

**User Story:** As a developer, I want to access LLM services through Anthropic-compatible API endpoints, so that I can use existing Anthropic client libraries without modification.

#### Acceptance Criteria

1. WHEN a client sends a POST request to `/v1/messages` THEN the Gateway SHALL accept the request in Anthropic messages format
2. WHEN a client requests streaming response THEN the Gateway SHALL return Server-Sent Events (SSE) in Anthropic format
3. THE Gateway SHALL support Anthropic-specific parameters (system prompt as separate field, etc.)
4. WHEN converting between formats THEN the Gateway SHALL preserve message content and metadata

### Requirement 3: 多后端模型路由

**User Story:** As an administrator, I want to configure multiple LLM backends and routing rules, so that I can distribute requests across different providers.

#### Acceptance Criteria

1. WHEN a request specifies a model name THEN the Model_Router SHALL route to the configured backend provider
2. WHEN multiple backends are configured for the same model THEN the Model_Router SHALL support load balancing strategies (round-robin, least-connections)
3. IF a backend provider fails THEN the Model_Router SHALL fallback to alternative providers if configured
4. THE Gateway SHALL support model aliasing (e.g., "gpt-4" -> "deepseek-chat")
5. WHEN loading configuration THEN the Gateway SHALL read from YAML/JSON config file or environment variables

### Requirement 4: API 密钥认证

**User Story:** As an administrator, I want to manage API keys for gateway access, so that I can control who can use the service.

#### Acceptance Criteria

1. WHEN a request includes `Authorization: Bearer <api_key>` header THEN the API_Key_Manager SHALL validate the key
2. IF the API key is invalid or missing THEN the Gateway SHALL return 401 Unauthorized error
3. THE API_Key_Manager SHALL support multiple API keys with different permissions
4. WHEN an API key is created THEN the API_Key_Manager SHALL store it securely (hashed)
5. THE Gateway SHALL support API key rotation without service interruption

### Requirement 5: 速率限制

**User Story:** As an administrator, I want to limit request rates per API key, so that I can prevent abuse and ensure fair usage.

#### Acceptance Criteria

1. WHEN requests exceed the configured rate limit THEN the Rate_Limiter SHALL return 429 Too Many Requests
2. THE Rate_Limiter SHALL support per-minute and per-day request limits
3. THE Rate_Limiter SHALL support per-minute and per-day token limits
4. WHEN rate limit is approaching THEN the Gateway SHALL include rate limit headers in response (X-RateLimit-Remaining, etc.)
5. THE Rate_Limiter SHALL support different limits for different API keys

### Requirement 6: 使用量追踪

**User Story:** As an administrator, I want to track token usage and request statistics, so that I can monitor costs and usage patterns.

#### Acceptance Criteria

1. WHEN a request completes THEN the Usage_Tracker SHALL record input tokens, output tokens, and total tokens
2. THE Usage_Tracker SHALL aggregate usage by API key, model, and time period
3. WHEN querying usage THEN the Gateway SHALL provide `/admin/usage` endpoint with usage statistics
4. THE Usage_Tracker SHALL persist usage data to database (SQLite)
5. THE Gateway SHALL support usage export in JSON/CSV format

### Requirement 7: 健康检查和监控

**User Story:** As an administrator, I want to monitor gateway health and backend availability, so that I can ensure service reliability.

#### Acceptance Criteria

1. WHEN a GET request is sent to `/health` THEN the Gateway SHALL return health status
2. THE Gateway SHALL check backend provider connectivity periodically
3. WHEN a backend is unhealthy THEN the Gateway SHALL mark it as unavailable for routing
4. THE Gateway SHALL expose metrics endpoint `/metrics` for Prometheus scraping
5. THE Gateway SHALL log all requests with configurable log levels

### Requirement 8: 配置管理

**User Story:** As an administrator, I want to configure the gateway through files and environment variables, so that I can easily deploy and manage the service.

#### Acceptance Criteria

1. THE Gateway SHALL load configuration from `config.yaml` file
2. THE Gateway SHALL support environment variable overrides for sensitive values (API keys)
3. WHEN configuration changes THEN the Gateway SHALL support hot-reload without restart
4. THE Gateway SHALL validate configuration on startup and report errors clearly
5. THE Gateway SHALL provide default configuration values for optional settings

### Requirement 9: 代理支持

**User Story:** As a user behind a firewall, I want to configure proxy settings for outbound requests, so that I can access external LLM providers through my network proxy.

#### Acceptance Criteria

1. THE Gateway SHALL support SOCKS5 proxy configuration for outbound requests
2. WHEN proxy is configured THEN the Gateway SHALL route all outbound LLM API requests through the proxy
3. THE Gateway SHALL support proxy configuration via config file (proxy.host, proxy.port, proxy.type)
4. THE Gateway SHALL support proxy configuration via environment variables (HTTPS_PROXY, ALL_PROXY)
5. THE Gateway SHALL support per-provider proxy settings (different proxies for different backends)
6. WHEN proxy connection fails THEN the Gateway SHALL return appropriate error message
7. THE Gateway SHALL support SOCKS5 proxy on localhost:1080 as default when enabled
