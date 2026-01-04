---
inclusion: always
---

# Test Status

## 测试运行命令

```bash
# 运行所有测试
uv run pytest tests/

# 运行带覆盖率的测试
uv run pytest tests/ --cov=src/vbt_backtest --cov=src/factor_management --cov=src/llm_gateway --cov=src/playwright_mcp

# 运行属性测试
uv run pytest tests/ -k "property"

# 运行 vectorized-backtest 测试
uv run pytest tests/test_vectorized_signal.py -v

# 运行 factor-management 测试
uv run pytest tests/test_factor_management/ -v

# 运行 causal 因果分析测试
uv run pytest tests/test_causal/ -v

# 运行非线性因果分析测试
uv run pytest tests/test_causal/test_nonlinear_properties.py -v

# 运行 llm-gateway 测试
uv run pytest tests/test_llm_gateway/ -v

# 运行 playwright-mcp 测试
uv run pytest tests/test_playwright_mcp/ -v
```

## 当前测试状态 (2026-01-02)

### 总体情况
- **通过**: 大部分测试
- **跳过**: 2 个测试 (pyarrow 相关)
- **失败**: 3 个测试 (待修复)


### 失败的测试

#### 1. factor-management 模块
**测试**: `TestDuplicateFactorNameProperties::test_duplicate_factor_name_rejection`
- **错误**: `sqlite3.IntegrityError: UNIQUE constraint failed: factors.name`
- **原因**: 测试中创建重复因子名时，代码抛出数据库约束错误而非预期的业务异常
- **状态**: 待修复

#### 2. vectorized-backtest 模块 (Property 4)
**测试**: `TestRankICVectorizedProperties::test_rank_ic_vectorized_calculation_correctness`
- **错误**: `ValueError: Unable to coerce to Series, length must be 1: given 50`
- **原因**: 当只有 1 个参数组合时，`run_vectorized()` 返回的 returns 是 DataFrame 而不是 Series
- **状态**: 待修复

#### 3. causal 模块 - aggregator
**测试**: `TestOHLCVAggregationProperties::test_ohlcv_aggregation_correctness`
- **状态**: 待修复

### 通过的属性测试

#### vectorized-backtest 模块
| Property | 测试名称 | 状态 |
|----------|---------|------|
| Property 1 | Signal Matrix Shape Correctness | ✅ 通过 |
| Property 2 | Vectorized vs Sequential Consistency | ✅ 通过 |
| Property 3 | Batch Merge Correctness | ✅ 通过 |
| Property 4 | RankIC Vectorized Calculation Correctness | ❌ 失败 |

#### futures-causal-analysis 模块
| 测试文件 | 测试内容 | 状态 |
|---------|---------|------|
| test_aggregator_properties.py | Tick数据聚合属性测试 | ⚠️ 1失败/7通过 |
| test_preprocessor_properties.py | 数据预处理属性测试 | ✅ 通过 |
| test_pcmci_properties.py | PCMCI因果分析属性测试 | ✅ 通过 |
| test_stability_properties.py | 稳定性检验属性测试 | ✅ 通过 |
| test_network_properties.py | 因果网络构建属性测试 | ✅ 通过 |
| test_alpha_properties.py | Alpha因子生成属性测试 | ✅ 通过 |
| test_report_properties.py | 报告生成属性测试 | ✅ 通过 |
| test_nonlinear_properties.py | 非线性因果分析属性测试 | ✅ 通过 |

## 已实现的扩展

### granger-causality-extension
- `CausalMethod` 枚举 (PCMCI, GRANGER, HYBRID)
- `GrangerAnalyzer` 格兰杰因果分析器
- `HybridAnalyzer` 混合分析器
- `GrangerConfig`, `GrangerResult`, `HybridStats` 数据类

### nonlinear-causal-extension
- `DYNOTEARSAnalyzer` 非线性因果分析器
- `NonlinearConfig`, `DYNOTEARSConfig` 配置类
- `NonlinearStats`, `TwoStageResult` 结果类
- `IndependenceTestType` 独立性检验类型枚举

### llm-gateway
- `GatewayConfig`, `BackendConfig`, `ProxyConfig` 配置类
- `APIKeyInfo`, `UsageRecord`, `RateLimits` 数据类
- `ProxyType`, `LoadBalanceStrategy` 枚举类型
- `ConfigManager` 配置管理器
- `APIKeyManager` API 密钥管理
- `RateLimiter` 速率限制器
- `UsageTracker` 使用量追踪
- `ModelRouter` 模型路由器
- `ProxyManager` 代理管理器
- `LLMService` LLM 调用服务
- OpenAI/Anthropic/Gemini 兼容 API 端点
- Master API Key 认证支持
- Gemini 原生 API 支持 (provider: "gemini")

### playwright-automation-mcp
- `PlaywrightMCPServer` MCP 服务器
- `Task`, `TaskStep`, `TaskResult` 任务数据类
- `StepType`, `TaskStatus`, `ExecutionStatus` 枚举类型
- `BrowserPool`, `BrowserPoolConfig` 浏览器池
- `FingerprintManager`, `Fingerprint` 指纹管理
- `SessionManager`, `Session`, `Cookie` 会话管理
- `AutomationEngine` 自动化引擎
- `BezierMouseMover` 人类化鼠标移动
- `NLPSelector`, `SelectorCache` 自然语言选择器
- `DOMWatcher`, `DOMChange` DOM 变化监听
- `DataExtractor`, `ExtractionSchema` 数据提取
- `TaskManager` 任务流程管理
- `TransformerRegistry`, `OutputConfig` 输出格式转换
- `CaptchaSolver`, `CaptchaChallenge` 验证码处理
- `ErrorHandler`, `RecoveryManager` 错误处理和恢复
