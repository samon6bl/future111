# Design Document: LiteLLM Gateway

## Overview

LiteLLM Gateway 是一个基于 FastAPI 和 LiteLLM 库构建的 LLM API 网关服务。它提供 OpenAI 和 Anthropic 兼容的 API 端点，支持多后端路由、API 密钥认证、速率限制、使用量追踪和 SOCKS5 代理。

### 核心设计原则

1. **兼容性优先** - 完全兼容 OpenAI 和 Anthropic API 格式
2. **可扩展性** - 支持多后端、多模型、多代理配置
3. **安全性** - API 密钥哈希存储、速率限制防滥用
4. **可观测性** - 完整的日志、指标和使用量追踪

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        LiteLLM Gateway                          │
├─────────────────────────────────────────────────────────────────┤
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐              │
│  │   OpenAI    │  │  Anthropic  │  │   Admin     │              │
│  │  Endpoints  │  │  Endpoints  │  │  Endpoints  │              │
│  └──────┬──────┘  └──────┬──────┘  └──────┬──────┘              │
│         │                │                │                      │
│         └────────────────┼────────────────┘                      │
│                          ▼                                       │
│  ┌───────────────────────────────────────────────────────────┐  │
│  │                    Middleware Layer                        │  │
│  │  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐        │  │
│  │  │  Auth       │  │  Rate       │  │  Logging    │        │  │
│  │  │  Middleware │  │  Limiter    │  │  Middleware │        │  │
│  │  └─────────────┘  └─────────────┘  └─────────────┘        │  │
│  └───────────────────────────────────────────────────────────┘  │
│                          │                                       │
│                          ▼                                       │
│  ┌───────────────────────────────────────────────────────────┐  │
│  │                    Service Layer                           │  │
│  │  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐        │  │
│  │  │  Model      │  │  Usage      │  │  Config     │        │  │
│  │  │  Router     │  │  Tracker    │  │  Manager    │        │  │
│  │  └─────────────┘  └─────────────┘  └─────────────┘        │  │
│  └───────────────────────────────────────────────────────────┘  │
│                          │                                       │
│                          ▼                                       │
│  ┌───────────────────────────────────────────────────────────┐  │
│  │                    LiteLLM Layer                           │  │
│  │  ┌─────────────────────────────────────────────────────┐  │  │
│  │  │  litellm.completion() / litellm.acompletion()       │  │  │
│  │  │  with SOCKS5 proxy support                          │  │  │
│  │  └─────────────────────────────────────────────────────┘  │  │
│  └───────────────────────────────────────────────────────────┘  │
│                          │                                       │
└──────────────────────────┼──────────────────────────────────────┘
                           ▼
        ┌──────────────────────────────────────┐
        │         Backend Providers            │
        │  ┌────────┐ ┌────────┐ ┌────────┐   │
        │  │OpenAI  │ │Anthropic│ │DeepSeek│   │
        │  └────────┘ └────────┘ └────────┘   │
        │  ┌────────┐ ┌────────┐              │
        │  │ Local  │ │ Other  │              │
        │  │ Models │ │Providers│              │
        │  └────────┘ └────────┘              │
        └──────────────────────────────────────┘
```

## Components and Interfaces

### 1. API Endpoints (FastAPI Routers)

#### OpenAI Router (`/v1/`)
```python
@router.post("/chat/completions")
async def chat_completions(request: ChatCompletionRequest) -> ChatCompletionResponse:
    """OpenAI chat completion endpoint"""
    pass

@router.post("/completions")
async def completions(request: CompletionRequest) -> CompletionResponse:
    """OpenAI completion endpoint"""
    pass

@router.get("/models")
async def list_models() -> ModelsResponse:
    """List available models"""
    pass
```

#### Anthropic Router (`/v1/`)
```python
@router.post("/messages")
async def messages(request: AnthropicMessagesRequest) -> AnthropicMessagesResponse:
    """Anthropic messages endpoint"""
    pass
```

#### Admin Router (`/admin/`)
```python
@router.get("/usage")
async def get_usage(api_key: str, start_date: str, end_date: str) -> UsageResponse:
    """Get usage statistics"""
    pass

@router.post("/keys")
async def create_api_key(request: CreateKeyRequest) -> CreateKeyResponse:
    """Create new API key"""
    pass
```

### 2. Service Layer

#### ModelRouter
```python
class ModelRouter:
    """模型路由器 - 根据配置将请求路由到后端"""
    
    def __init__(self, config: GatewayConfig):
        self.config = config
        self.backends: Dict[str, BackendConfig] = {}
        self.load_balancers: Dict[str, LoadBalancer] = {}
    
    async def route(self, model: str, request: dict) -> LLMResponse:
        """路由请求到适当的后端"""
        pass
    
    def resolve_model(self, model: str) -> str:
        """解析模型别名"""
        pass
    
    async def check_backend_health(self, backend: str) -> bool:
        """检查后端健康状态"""
        pass
```

#### APIKeyManager
```python
class APIKeyManager:
    """API 密钥管理器"""
    
    def __init__(self, db_path: str):
        self.db_path = db_path
    
    def validate_key(self, api_key: str) -> Optional[APIKeyInfo]:
        """验证 API 密钥"""
        pass
    
    def create_key(self, name: str, permissions: List[str], rate_limits: RateLimits) -> str:
        """创建新的 API 密钥"""
        pass
    
    def revoke_key(self, key_id: str) -> bool:
        """撤销 API 密钥"""
        pass
```

#### RateLimiter
```python
class RateLimiter:
    """速率限制器"""
    
    def __init__(self, config: RateLimitConfig):
        self.config = config
        self.request_counts: Dict[str, Counter] = {}
        self.token_counts: Dict[str, Counter] = {}
    
    async def check_limit(self, api_key: str) -> RateLimitResult:
        """检查是否超过速率限制"""
        pass
    
    async def record_usage(self, api_key: str, tokens: int) -> None:
        """记录使用量"""
        pass
    
    def get_remaining(self, api_key: str) -> RateLimitInfo:
        """获取剩余配额"""
        pass
```

#### UsageTracker
```python
class UsageTracker:
    """使用量追踪器"""
    
    def __init__(self, db_path: str):
        self.db_path = db_path
    
    async def record(self, api_key: str, model: str, input_tokens: int, 
                     output_tokens: int, latency_ms: float) -> None:
        """记录请求使用量"""
        pass
    
    async def get_usage(self, api_key: str, start_date: datetime, 
                        end_date: datetime) -> UsageStats:
        """获取使用量统计"""
        pass
    
    async def export(self, format: str = "json") -> bytes:
        """导出使用量数据"""
        pass
```

#### ProxyManager
```python
class ProxyManager:
    """代理管理器 - 管理 SOCKS5 代理配置"""
    
    def __init__(self, config: ProxyConfig):
        self.config = config
        self.default_proxy = f"socks5://{config.host}:{config.port}"
    
    def get_proxy_for_provider(self, provider: str) -> Optional[str]:
        """获取指定 provider 的代理配置"""
        pass
    
    def create_httpx_client(self, provider: str) -> httpx.AsyncClient:
        """创建带代理的 httpx 客户端"""
        pass
```

### 3. Middleware

#### AuthMiddleware
```python
class AuthMiddleware:
    """认证中间件"""
    
    async def __call__(self, request: Request, call_next):
        api_key = self.extract_api_key(request)
        if not api_key:
            return JSONResponse(status_code=401, content={"error": "Missing API key"})
        
        key_info = self.key_manager.validate_key(api_key)
        if not key_info:
            return JSONResponse(status_code=401, content={"error": "Invalid API key"})
        
        request.state.api_key_info = key_info
        return await call_next(request)
```

#### RateLimitMiddleware
```python
class RateLimitMiddleware:
    """速率限制中间件"""
    
    async def __call__(self, request: Request, call_next):
        api_key = request.state.api_key_info.key_id
        result = await self.rate_limiter.check_limit(api_key)
        
        if not result.allowed:
            return JSONResponse(
                status_code=429,
                content={"error": "Rate limit exceeded"},
                headers=self.get_rate_limit_headers(result)
            )
        
        response = await call_next(request)
        return self.add_rate_limit_headers(response, result)
```

## Data Models

```python
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any
from enum import Enum
from datetime import datetime

class LoadBalanceStrategy(Enum):
    """负载均衡策略"""
    ROUND_ROBIN = "round_robin"
    LEAST_CONNECTIONS = "least_connections"
    RANDOM = "random"

class ProxyType(Enum):
    """代理类型"""
    SOCKS5 = "socks5"
    HTTP = "http"
    HTTPS = "https"

@dataclass
class ProxyConfig:
    """代理配置"""
    enabled: bool = False
    type: ProxyType = ProxyType.SOCKS5
    host: str = "127.0.0.1"
    port: int = 1080
    username: Optional[str] = None
    password: Optional[str] = None

@dataclass
class BackendConfig:
    """后端配置"""
    name: str
    provider: str  # openai, anthropic, deepseek, etc.
    api_key: str
    api_base: Optional[str] = None
    models: List[str] = field(default_factory=list)
    weight: int = 1  # 负载均衡权重
    enabled: bool = True
    proxy: Optional[ProxyConfig] = None  # 后端专用代理

@dataclass
class ModelAlias:
    """模型别名"""
    alias: str
    target_model: str
    target_backend: str

@dataclass
class RateLimits:
    """速率限制配置"""
    requests_per_minute: int = 60
    requests_per_day: int = 10000
    tokens_per_minute: int = 100000
    tokens_per_day: int = 1000000

@dataclass
class APIKeyInfo:
    """API 密钥信息"""
    key_id: str
    name: str
    key_hash: str
    permissions: List[str]
    rate_limits: RateLimits
    created_at: datetime
    last_used_at: Optional[datetime] = None
    enabled: bool = True

@dataclass
class UsageRecord:
    """使用量记录"""
    id: str
    api_key_id: str
    model: str
    input_tokens: int
    output_tokens: int
    total_tokens: int
    latency_ms: float
    timestamp: datetime
    success: bool
    error_message: Optional[str] = None

@dataclass
class GatewayConfig:
    """网关总配置"""
    host: str = "0.0.0.0"
    port: int = 8000
    backends: List[BackendConfig] = field(default_factory=list)
    model_aliases: List[ModelAlias] = field(default_factory=list)
    load_balance_strategy: LoadBalanceStrategy = LoadBalanceStrategy.ROUND_ROBIN
    default_rate_limits: RateLimits = field(default_factory=RateLimits)
    proxy: ProxyConfig = field(default_factory=ProxyConfig)  # 全局代理
    db_path: str = "gateway.db"
    log_level: str = "INFO"

# Request/Response Models (Pydantic)
from pydantic import BaseModel

class ChatMessage(BaseModel):
    role: str
    content: str

class ChatCompletionRequest(BaseModel):
    model: str
    messages: List[ChatMessage]
    temperature: Optional[float] = 1.0
    max_tokens: Optional[int] = None
    top_p: Optional[float] = 1.0
    stream: Optional[bool] = False
    # ... other OpenAI parameters

class ChatCompletionResponse(BaseModel):
    id: str
    object: str = "chat.completion"
    created: int
    model: str
    choices: List[dict]
    usage: dict

class AnthropicMessagesRequest(BaseModel):
    model: str
    messages: List[ChatMessage]
    system: Optional[str] = None
    max_tokens: int
    temperature: Optional[float] = 1.0
    stream: Optional[bool] = False
```

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system-essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: API Format Acceptance
*For any* valid OpenAI or Anthropic format request, the Gateway SHALL accept and process it without format errors.
**Validates: Requirements 1.1, 1.2, 2.1**

### Property 2: Streaming Response Format
*For any* streaming request, the Gateway SHALL return properly formatted Server-Sent Events that can be parsed by standard SSE clients.
**Validates: Requirements 1.3, 2.2**

### Property 3: Message Content Preservation
*For any* message content, when converting between OpenAI and Anthropic formats, the content and metadata SHALL be preserved exactly.
**Validates: Requirements 2.4**

### Property 4: Model Routing Correctness
*For any* model name (including aliases), the Model_Router SHALL route to the correct configured backend provider.
**Validates: Requirements 3.1, 3.4**

### Property 5: Load Balancing Distribution
*For any* model with multiple backends, requests SHALL be distributed according to the configured load balancing strategy.
**Validates: Requirements 3.2**

### Property 6: Failover Behavior
*For any* backend failure, if fallback backends are configured, the Gateway SHALL successfully route to an alternative backend.
**Validates: Requirements 3.3**

### Property 7: API Key Validation
*For any* request, if the API key is invalid or missing, the Gateway SHALL return 401 Unauthorized; if valid, the request SHALL proceed.
**Validates: Requirements 4.1, 4.2**

### Property 8: API Key Security
*For any* stored API key, the stored value SHALL be a cryptographic hash, not the plaintext key.
**Validates: Requirements 4.4**

### Property 9: Rate Limiting Enforcement
*For any* API key, when requests or tokens exceed configured limits, the Gateway SHALL return 429 Too Many Requests.
**Validates: Requirements 5.1, 5.2, 5.3**

### Property 10: Rate Limit Headers
*For any* response, the Gateway SHALL include accurate rate limit headers (X-RateLimit-Remaining, etc.).
**Validates: Requirements 5.4**

### Property 11: Usage Recording
*For any* completed request, the Usage_Tracker SHALL record accurate token counts (input, output, total).
**Validates: Requirements 6.1**

### Property 12: Usage Persistence
*For any* recorded usage, the data SHALL be persisted to the database and retrievable via the admin endpoint.
**Validates: Requirements 6.4**

### Property 13: Configuration Validation
*For any* invalid configuration, the Gateway SHALL report clear validation errors on startup.
**Validates: Requirements 8.4**

### Property 14: Default Configuration
*For any* optional configuration field not specified, the Gateway SHALL apply documented default values.
**Validates: Requirements 8.5**

### Property 15: Proxy Routing
*For any* outbound request when proxy is configured, the request SHALL be routed through the configured proxy.
**Validates: Requirements 9.2**

### Property 16: Per-Provider Proxy
*For any* provider with specific proxy configuration, requests to that provider SHALL use the provider-specific proxy.
**Validates: Requirements 9.5**

### Property 17: Proxy Error Handling
*For any* proxy connection failure, the Gateway SHALL return an appropriate error message indicating the proxy issue.
**Validates: Requirements 9.6**

## Error Handling

### Error Categories

1. **Client Errors (4xx)**
   - 400 Bad Request: Invalid request format
   - 401 Unauthorized: Missing or invalid API key
   - 403 Forbidden: Insufficient permissions
   - 429 Too Many Requests: Rate limit exceeded

2. **Server Errors (5xx)**
   - 500 Internal Server Error: Unexpected errors
   - 502 Bad Gateway: Backend provider error
   - 503 Service Unavailable: All backends unhealthy
   - 504 Gateway Timeout: Backend timeout

### Error Response Format

```python
@dataclass
class ErrorResponse:
    error: dict  # {"message": str, "type": str, "code": str}
    
# OpenAI format
{
    "error": {
        "message": "Invalid API key",
        "type": "invalid_request_error",
        "code": "invalid_api_key"
    }
}

# Anthropic format
{
    "type": "error",
    "error": {
        "type": "authentication_error",
        "message": "Invalid API key"
    }
}
```

### Proxy Error Handling

```python
class ProxyError(Exception):
    """代理连接错误"""
    pass

# 代理错误响应
{
    "error": {
        "message": "Failed to connect through proxy: Connection refused",
        "type": "proxy_error",
        "code": "proxy_connection_failed"
    }
}
```

## Testing Strategy

### Unit Tests
- Test individual components in isolation
- Mock external dependencies (LiteLLM, database)
- Focus on edge cases and error conditions

### Property-Based Tests
- Use `hypothesis` library for property testing
- Minimum 100 iterations per property test
- Test format conversions, routing logic, rate limiting

### Integration Tests
- Test full request flow with mocked backends
- Test middleware chain
- Test database persistence

### Test Configuration
- Framework: `pytest` + `hypothesis`
- Property tests: `@settings(max_examples=100)`
- Mock LiteLLM calls to avoid external API dependencies
- Use SQLite in-memory database for tests
