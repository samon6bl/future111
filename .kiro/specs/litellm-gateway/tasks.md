# Implementation Plan: LiteLLM Gateway

## Overview

基于 FastAPI 和 LiteLLM 构建 LLM API 网关，提供 OpenAI/Anthropic 兼容端点、多后端路由、API 密钥认证、速率限制、使用量追踪和 SOCKS5 代理支持。

## Tasks

- [x] 1. 项目结构和数据模型
  - [x] 1.1 创建项目目录结构和依赖配置
    - 创建 `src/llm_gateway/` 目录结构
    - 更新 `pyproject.toml` 添加 gateway 依赖（litellm, fastapi, uvicorn, httpx[socks]）
    - _Requirements: 8.1_
  - [x] 1.2 实现核心数据模型
    - 创建 `models.py`：ProxyConfig, BackendConfig, ModelAlias, RateLimits, APIKeyInfo, UsageRecord, GatewayConfig
    - 使用 dataclass 和 Enum
    - _Requirements: 3.1, 8.1_
  - [x] 1.3 实现 Pydantic 请求/响应模型
    - 创建 `schemas.py`：ChatCompletionRequest, ChatCompletionResponse, AnthropicMessagesRequest, AnthropicMessagesResponse
    - _Requirements: 1.1, 1.2, 2.1_

- [x] 2. 配置管理
  - [x] 2.1 实现 ConfigManager
    - 创建 `config.py`：从 YAML 文件加载配置
    - 支持环境变量覆盖敏感值
    - 配置验证和默认值
    - _Requirements: 8.1, 8.2, 8.4, 8.5_
  - [ ]* 2.2 写属性测试：配置验证
    - **Property 13: Configuration Validation**
    - **Property 14: Default Configuration**
    - **Validates: Requirements 8.4, 8.5**

- [x] 3. 代理管理
  - [x] 3.1 实现 ProxyManager
    - 创建 `proxy.py`：SOCKS5 代理配置管理
    - 支持全局代理和按 Provider 代理
    - 创建带代理的 httpx 客户端
    - 默认 localhost:1080
    - _Requirements: 9.1, 9.3, 9.4, 9.5, 9.7_
  - [ ]* 3.2 写属性测试：代理路由
    - **Property 15: Proxy Routing**
    - **Property 16: Per-Provider Proxy**
    - **Validates: Requirements 9.2, 9.5**

- [x] 4. 数据库和存储
  - [x] 4.1 实现数据库 Schema
    - 创建 `database.py`：SQLite 连接和表创建
    - api_keys 表（哈希存储）
    - usage_records 表
    - _Requirements: 4.4, 6.4_
  - [x] 4.2 实现 APIKeyManager
    - 创建 `auth.py`：API 密钥 CRUD
    - 密钥哈希存储（bcrypt/argon2）
    - 密钥验证
    - _Requirements: 4.1, 4.2, 4.3, 4.4_
  - [ ]* 4.3 写属性测试：API 密钥安全
    - **Property 7: API Key Validation**
    - **Property 8: API Key Security**
    - **Validates: Requirements 4.1, 4.2, 4.4**

- [x] 5. Checkpoint - 基础设施完成
  - 确保所有测试通过，如有问题请询问用户

- [-] 6. 速率限制
  - [x] 6.1 实现 RateLimiter
    - 创建 `rate_limiter.py`：内存计数器 + 滑动窗口
    - 支持请求数和 token 数限制
    - 支持按 API key 不同限制
    - _Requirements: 5.1, 5.2, 5.3, 5.5_
  - [ ]* 6.2 写属性测试：速率限制
    - **Property 9: Rate Limiting Enforcement**
    - **Property 10: Rate Limit Headers**
    - **Validates: Requirements 5.1, 5.2, 5.3, 5.4**

- [x] 7. 使用量追踪
  - [x] 7.1 实现 UsageTracker
    - 创建 `usage.py`：记录请求使用量
    - 按 API key、model、时间聚合
    - 支持 JSON/CSV 导出
    - _Requirements: 6.1, 6.2, 6.4, 6.5_
  - [ ]* 7.2 写属性测试：使用量记录
    - **Property 11: Usage Recording**
    - **Property 12: Usage Persistence**
    - **Validates: Requirements 6.1, 6.4**

- [x] 8. 模型路由
  - [x] 8.1 实现 ModelRouter
    - 创建 `router.py`：模型路由逻辑
    - 模型别名解析
    - 负载均衡（round-robin, least-connections）
    - 故障转移
    - _Requirements: 3.1, 3.2, 3.3, 3.4_
  - [ ]* 8.2 写属性测试：路由正确性
    - **Property 4: Model Routing Correctness**
    - **Property 5: Load Balancing Distribution**
    - **Property 6: Failover Behavior**
    - **Validates: Requirements 3.1, 3.2, 3.3, 3.4**

- [x] 9. Checkpoint - 核心服务完成
  - 确保所有测试通过，如有问题请询问用户

- [x] 10. LLM 服务层
  - [x] 10.1 实现 LLMService
    - 创建 `llm_service.py`：封装 LiteLLM 调用
    - 支持同步和异步调用
    - 支持流式响应
    - 集成代理配置
    - _Requirements: 1.1, 1.2, 1.3, 2.1, 2.2, 9.2_
  - [ ]* 10.2 写属性测试：消息格式
    - **Property 1: API Format Acceptance**
    - **Property 2: Streaming Response Format**
    - **Property 3: Message Content Preservation**
    - **Validates: Requirements 1.1, 1.2, 1.3, 2.1, 2.2, 2.4**

- [x] 11. FastAPI 中间件
  - [x] 11.1 实现 AuthMiddleware
    - 创建 `middleware/auth.py`：API 密钥认证
    - 从 Authorization header 提取密钥
    - 验证并注入 key_info 到 request.state
    - _Requirements: 4.1, 4.2_
  - [x] 11.2 实现 RateLimitMiddleware
    - 创建 `middleware/rate_limit.py`：速率限制检查
    - 添加 rate limit headers
    - _Requirements: 5.1, 5.4_
  - [x] 11.3 实现 LoggingMiddleware
    - 创建 `middleware/logging.py`：请求日志
    - 可配置日志级别
    - _Requirements: 7.5_

- [x] 12. API 端点
  - [x] 12.1 实现 OpenAI 兼容端点
    - 创建 `routers/openai.py`
    - POST /v1/chat/completions
    - POST /v1/completions
    - GET /v1/models
    - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5_
  - [x] 12.2 实现 Anthropic 兼容端点
    - 创建 `routers/anthropic.py`
    - POST /v1/messages
    - _Requirements: 2.1, 2.2, 2.3_
  - [x] 12.3 实现 Admin 端点
    - 创建 `routers/admin.py`
    - GET /admin/usage
    - POST /admin/keys
    - _Requirements: 6.3_
  - [x] 12.4 实现健康检查端点
    - 创建 `routers/health.py`
    - GET /health
    - GET /metrics
    - _Requirements: 7.1, 7.4_

- [ ] 13. Checkpoint - API 端点完成
  - 确保所有测试通过，如有问题请询问用户

- [x] 14. 应用组装和启动
  - [x] 14.1 实现 FastAPI 应用
    - 创建 `app.py`：组装所有组件
    - 注册中间件和路由
    - 配置 CORS
    - _Requirements: 1.1, 2.1, 7.1_
  - [x] 14.2 实现启动脚本
    - 创建 `run.py`：uvicorn 启动
    - 创建 `__main__.py`：命令行入口
    - _Requirements: 8.1_
  - [x] 14.3 创建示例配置文件
    - 创建 `config.example.yaml`
    - 包含所有配置选项和注释
    - _Requirements: 8.1, 8.5_

- [x] 15. 错误处理
  - [x] 15.1 实现统一错误处理
    - 创建 `errors.py`：自定义异常类
    - OpenAI 格式错误响应
    - Anthropic 格式错误响应
    - 代理错误处理
    - _Requirements: 4.2, 5.1, 9.6_
  - [ ]* 15.2 写属性测试：代理错误
    - **Property 17: Proxy Error Handling**
    - **Validates: Requirements 9.6**

- [ ] 16. 最终 Checkpoint
  - 确保所有测试通过，如有问题请询问用户

## Notes

- 任务标记 `*` 为可选测试任务，可跳过以加快 MVP 开发
- 每个任务引用具体需求以便追溯
- Checkpoint 用于增量验证
- 属性测试验证正确性属性
- 使用 hypothesis 库进行属性测试，最少 100 次迭代
