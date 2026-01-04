# LLM API 网关 (llm_gateway)

基于 FastAPI 的 LLM API 网关服务，提供 OpenAI 和 Anthropic 兼容的 API 端点，支持多后端路由、负载均衡、API 密钥认证、速率限制和使用量追踪。

## 功能特性

- OpenAI 和 Anthropic 兼容的 API 端点
- 多后端路由和负载均衡（Round Robin/Least Connections/Random）
- API 密钥认证和权限管理
- 请求/Token 速率限制
- 使用量追踪和统计
- SOCKS5/HTTP/HTTPS 代理支持
- 模型别名映射
- YAML 配置文件 + 环境变量覆盖

## 快速开始

### 安装

```bash
uv pip install -e ".[gateway]"
```

### 配置

创建配置文件 `config.yaml`：

```yaml
host: "0.0.0.0"
port: 8000
db_path: "gateway.db"
log_level: "INFO"

# 全局代理配置（可选）
proxy:
  enabled: false
  type: socks5
  host: "127.0.0.1"
  port: 1080

# 后端配置
backends:
  - name: openai
    provider: openai
    api_key: ${OPENAI_API_KEY}
    models:
      - gpt-4
      - gpt-4-turbo
      - gpt-3.5-turbo
    weight: 1
    enabled: true

  - name: deepseek
    provider: deepseek
    api_key: ${DEEPSEEK_API_KEY}
    api_base: "https://api.deepseek.com/v1"
    models:
      - deepseek-chat
      - deepseek-coder
    weight: 1
    enabled: true
    # 后端专用代理
    proxy:
      enabled: true
      type: socks5
      host: "127.0.0.1"
      port: 1080

# 模型别名
model_aliases:
  - alias: "gpt-4-latest"
    target_model: "gpt-4-turbo"
    target_backend: "openai"

# 负载均衡策略
load_balance_strategy: round_robin  # round_robin, least_connections, random

# 默认速率限制
default_rate_limits:
  requests_per_minute: 60
  requests_per_day: 10000
  tokens_per_minute: 100000
  tokens_per_day: 1000000
```

### 启动服务

```bash
# 使用配置文件启动
uv run python -m llm_gateway --config config.yaml

# 开发模式（自动重载）
uv run uvicorn llm_gateway:app --reload --host 0.0.0.0 --port 8000
```

## API 端点

### OpenAI 兼容端点

| 端点 | 方法 | 说明 |
|------|------|------|
| `/v1/chat/completions` | POST | Chat Completions API |
| `/v1/completions` | POST | Completions API |
| `/v1/models` | GET | 列出可用模型 |

### Anthropic 兼容端点

| 端点 | 方法 | 说明 |
|------|------|------|
| `/v1/messages` | POST | Messages API |

### 管理端点

| 端点 | 方法 | 说明 |
|------|------|------|
| `/admin/keys` | POST | 创建 API 密钥 |
| `/admin/keys` | GET | 列出 API 密钥 |
| `/admin/keys/{key_id}` | DELETE | 删除 API 密钥 |
| `/admin/usage` | GET | 查询使用量统计 |
| `/admin/usage/{key_id}` | GET | 查询指定密钥使用量 |

### 健康检查

| 端点 | 方法 | 说明 |
|------|------|------|
| `/health` | GET | 健康检查 |
| `/health/backends` | GET | 后端健康状态 |

## 使用示例

### 使用 OpenAI SDK

```python
from openai import OpenAI

client = OpenAI(
    api_key="your-gateway-api-key",
    base_url="http://localhost:8000/v1"
)

response = client.chat.completions.create(
    model="gpt-4",
    messages=[
        {"role": "user", "content": "Hello!"}
    ]
)
print(response.choices[0].message.content)
```

### 使用 Anthropic SDK

```python
import anthropic

client = anthropic.Anthropic(
    api_key="your-gateway-api-key",
    base_url="http://localhost:8000"
)

message = client.messages.create(
    model="claude-3-opus-20240229",
    max_tokens=1024,
    messages=[
        {"role": "user", "content": "Hello!"}
    ]
)
print(message.content[0].text)
```

### 使用 curl

```bash
# Chat Completions
curl http://localhost:8000/v1/chat/completions \
  -H "Authorization: Bearer your-api-key" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "gpt-4",
    "messages": [{"role": "user", "content": "Hello!"}]
  }'

# 创建 API 密钥
curl -X POST http://localhost:8000/admin/keys \
  -H "Authorization: Bearer admin-key" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "my-key",
    "permissions": ["chat", "completions"]
  }'
```

## 配置说明

### 环境变量

配置文件支持环境变量替换：

```yaml
api_key: ${OPENAI_API_KEY}           # 必须存在
api_key: ${API_KEY:default-value}    # 带默认值
```

支持的环境变量覆盖：

| 环境变量 | 配置项 |
|---------|--------|
| `LLM_GATEWAY_HOST` | host |
| `LLM_GATEWAY_PORT` | port |
| `LLM_GATEWAY_DB_PATH` | db_path |
| `LLM_GATEWAY_LOG_LEVEL` | log_level |
| `LLM_GATEWAY_PROXY_HOST` | proxy.host |
| `LLM_GATEWAY_PROXY_PORT` | proxy.port |
| `LLM_GATEWAY_PROXY_ENABLED` | proxy.enabled |
| `LLM_GATEWAY_BACKEND_{NAME}_API_KEY` | backends[name].api_key |

### 代理配置

支持全局代理和后端专用代理：

```yaml
# 全局代理
proxy:
  enabled: true
  type: socks5  # socks5, http, https
  host: "127.0.0.1"
  port: 1080
  username: "user"      # 可选
  password: "password"  # 可选

# 后端专用代理（覆盖全局配置）
backends:
  - name: openai
    proxy:
      enabled: true
      type: http
      host: "proxy.example.com"
      port: 8080
```

### 负载均衡策略

| 策略 | 说明 |
|------|------|
| `round_robin` | 轮询（默认） |
| `least_connections` | 最少连接 |
| `random` | 随机 |

### 速率限制

```yaml
default_rate_limits:
  requests_per_minute: 60      # 每分钟请求数
  requests_per_day: 10000      # 每天请求数
  tokens_per_minute: 100000    # 每分钟 token 数
  tokens_per_day: 1000000      # 每天 token 数
```

## 核心组件

| 组件 | 说明 |
|------|------|
| `ConfigManager` | 配置加载和验证 |
| `APIKeyManager` | API 密钥管理 |
| `RateLimiter` | 速率限制 |
| `UsageTracker` | 使用量追踪 |
| `ModelRouter` | 模型路由和负载均衡 |
| `ProxyManager` | 代理管理 |
| `LLMService` | LLM API 调用 |

## 数据模型

### GatewayConfig

```python
@dataclass
class GatewayConfig:
    host: str = "0.0.0.0"
    port: int = 8000
    backends: List[BackendConfig]
    model_aliases: List[ModelAlias]
    load_balance_strategy: LoadBalanceStrategy
    default_rate_limits: RateLimits
    proxy: ProxyConfig
    db_path: str = "gateway.db"
    log_level: str = "INFO"
```

### BackendConfig

```python
@dataclass
class BackendConfig:
    name: str                          # 后端名称
    provider: str                      # 提供商 (openai, anthropic, deepseek)
    api_key: str                       # API 密钥
    api_base: Optional[str] = None     # API 基础 URL
    models: List[str]                  # 支持的模型
    weight: int = 1                    # 负载均衡权重
    enabled: bool = True               # 是否启用
    proxy: Optional[ProxyConfig] = None # 专用代理
```

### APIKeyInfo

```python
@dataclass
class APIKeyInfo:
    key_id: str                        # 密钥 ID
    name: str                          # 密钥名称
    key_hash: str                      # 密钥哈希
    permissions: List[str]             # 权限列表
    rate_limits: RateLimits            # 速率限制
    created_at: datetime               # 创建时间
    last_used_at: Optional[datetime]   # 最后使用时间
    enabled: bool = True               # 是否启用
```

## 错误处理

网关返回标准的 OpenAI/Anthropic 错误格式：

```json
{
  "error": {
    "message": "Rate limit exceeded",
    "type": "rate_limit_error",
    "code": "rate_limit_exceeded"
  }
}
```

## 监控和日志

- 请求日志包含：请求 ID、模型、延迟、token 使用量
- 使用量统计存储在 SQLite 数据库
- 支持 `/health` 端点进行健康检查
