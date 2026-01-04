---
inclusion: always
---

# Project Structure

```
src/
├── vbt_backtest/              # 回测框架模块
│   ├── __init__.py            # 公开API导出
│   ├── config.py              # BacktestConfig, ParallelConfig, FrameworkConfig, VectorizedConfig
│   ├── data.py                # PriceData, SignalOutput, BacktestResult, BacktestTask, SignalMatrixOutput
│   ├── parameter_grid.py      # ParameterGrid 参数网格生成
│   ├── signal.py              # SignalGenerator, VectorizedSignalGenerator, SignalFunction协议
│   ├── engine.py              # BacktestEngine 回测引擎
│   ├── rank_ic.py             # RankICCalculator, RankICResult
│   ├── executor.py            # ParallelExecutor 并行执行器
│   ├── aggregator.py          # ResultAggregator 结果聚合
│   ├── backtester.py          # VectorBTBacktester 主入口类
│   └── causal/                # 因果分析子模块
│       ├── __init__.py        # 公开API导出
│       ├── models.py          # 数据模型：CausalEdge, StableCausalEdge, CausalMethod, 各种Config/Result
│       ├── aggregator.py      # TickAggregator Tick数据聚合
│       ├── preprocessor.py    # Preprocessor 数据预处理（平稳性/协整检验）
│       ├── pcmci_analyzer.py  # PCMCIAnalyzer PCMCI因果分析
│       ├── granger_analyzer.py # GrangerAnalyzer 格兰杰因果分析
│       ├── hybrid_analyzer.py # HybridAnalyzer 混合分析器（Granger+PCMCI）
│       ├── dynotears_analyzer.py # DYNOTEARSAnalyzer 非线性因果分析
│       ├── stability.py       # StabilityAnalyzer 稳定性检验
│       ├── network.py         # CausalNetworkBuilder 因果网络构建
│       ├── alpha.py           # AlphaFactorGenerator Alpha因子生成
│       ├── report.py          # CausalReportGenerator 报告生成
│       └── analyzer.py        # FuturesCausalAnalyzer 主入口facade
│
├── factor_management/         # 因子管理系统模块
│   ├── __init__.py            # 公开API导出
│   ├── system.py              # FactorManagementSystem 主入口facade
│   ├── models/
│   │   ├── entities.py        # Factor, Category, BacktestRecord, Document, FactorStatus
│   │   └── extraction.py      # FactorExtraction, OCRConfig, LLMConfig
│   ├── managers/
│   │   ├── factor_manager.py  # FactorManager 因子CRUD
│   │   ├── category_manager.py # CategoryManager 分类管理
│   │   ├── backtest_manager.py # BacktestRecordManager 回测记录
│   │   └── document_manager.py # DocumentManager 文档管理
│   ├── storage/
│   │   ├── database.py        # DatabaseManager SQLite连接
│   │   ├── repositories.py    # 各实体Repository实现
│   │   ├── migrations.py      # 数据库迁移
│   │   └── export_import.py   # JSON导入导出
│   ├── ai/
│   │   ├── ocr_extractor.py   # OCRExtractor DeepSeek OCR
│   │   └── llm_parser.py      # LLMParser 因子信息提取
│   └── integration/
│       └── hooks.py           # record_backtest装饰器
│
├── gui/                       # 可视化GUI模块
│   ├── __init__.py            # 模块初始化
│   ├── __main__.py            # 入口点
│   ├── app.py                 # Marimo应用主文件
│   ├── main.py                # 主页面布局,包含AI配置、文档提取Tab
│   ├── run.py                 # 启动脚本
│   ├── pages/                 # 页面组件
│   │   ├── __init__.py
│   │   ├── factors.py         # 因子管理页面,包含文档提取子Tab
│   │   ├── backtest.py        # 回测页面
│   │   └── causal.py          # 因果分析页面
│   ├── services/              # 业务服务层
│   │   ├── __init__.py
│   │   ├── factor_service.py  # 因子服务,包含文档提取方法
│   │   ├── backtest_service.py # 回测服务
│   │   └── causal_service.py  # 因果分析服务
│   ├── components/            # UI组件
│   │   ├── __init__.py
│   │   ├── charts.py          # 图表组件
│   │   ├── data_loader.py     # 数据加载组件
│   │   ├── parameter_form.py  # 参数表单组件
│   │   └── result_table.py    # 结果表格组件
│   └── utils/                 # 工具函数
│       ├── __init__.py
│       ├── config.py          # 配置管理,包含OCR/LLM配置
│       ├── data_utils.py      # 数据处理工具,包含ExtractionPageState和ExtractionComponents
│       └── export_import.py   # 导入导出工具
│
└── llm_gateway/               # LLM API网关模块
    ├── __init__.py            # 公开API导出
    ├── __main__.py            # 入口点
    ├── app.py                 # FastAPI应用主文件
    ├── run.py                 # 启动脚本
    ├── config.py              # ConfigManager 配置管理
    ├── config.yaml            # 配置文件（实际使用）
    ├── config.example.yaml    # 配置文件示例
    ├── models.py              # 数据模型：GatewayConfig, BackendConfig, APIKeyInfo等
    ├── schemas.py             # API请求/响应模型（OpenAI/Anthropic兼容）
    ├── errors.py              # 错误类型和处理器
    ├── database.py            # DatabaseManager SQLite数据库
    ├── auth.py                # APIKeyManager API密钥认证
    ├── rate_limiter.py        # RateLimiter 速率限制
    ├── usage.py               # UsageTracker 使用量追踪
    ├── router.py              # ModelRouter 模型路由
    ├── proxy.py               # ProxyManager 代理管理
    ├── llm_service.py         # LLMService LLM调用服务
    ├── middleware/            # 中间件
    │   ├── __init__.py
    │   ├── auth.py            # 认证中间件
    │   ├── logging.py         # 日志中间件
    │   └── rate_limit.py      # 速率限制中间件
    └── routers/               # API路由
        ├── __init__.py
        ├── openai.py          # OpenAI兼容端点
        ├── anthropic.py       # Anthropic兼容端点
        ├── admin.py           # 管理端点
        └── health.py          # 健康检查端点
│
└── playwright_mcp/            # 网页自动化MCP Server模块
    ├── __init__.py            # 公开API导出
    ├── __main__.py            # 入口点
    ├── server.py              # PlaywrightMCPServer MCP服务器
    ├── models.py              # 数据模型：Task, TaskStep, Session, Fingerprint等
    ├── database.py            # DatabaseManager SQLite数据库
    ├── browser_pool.py        # BrowserPool 浏览器实例池
    ├── fingerprint.py         # FingerprintManager 指纹管理
    ├── session_manager.py     # SessionManager 会话管理
    ├── automation.py          # AutomationEngine 自动化引擎
    ├── mouse_mover.py         # BezierMouseMover 人类化鼠标移动
    ├── nlp_selector.py        # NLPSelector 自然语言选择器
    ├── dom_watcher.py         # DOMWatcher DOM变化监听
    ├── data_extractor.py      # DataExtractor 数据提取
    ├── task_manager.py        # TaskManager 任务流程管理
    ├── output_transformer.py  # TransformerRegistry 输出格式转换
    ├── captcha_solver.py      # CaptchaSolver 验证码处理
    └── errors.py              # 错误类型和恢复策略

tests/
├── conftest.py                # pytest fixtures
├── __init__.py
├── test_parameter_grid.py
├── test_signal_generator.py
├── test_backtest_engine.py
├── test_rank_ic.py
├── test_parallel_executor.py
├── test_result_aggregator.py
├── test_data.py
├── test_vectorized_signal.py
├── test_factor_management/
│   ├── __init__.py
│   ├── conftest.py            # 因子管理测试fixtures
│   └── test_properties.py     # 属性测试
└── test_causal/               # 因果分析测试
    ├── __init__.py
    ├── conftest.py            # 因果分析测试fixtures
    ├── test_aggregator_properties.py
    ├── test_alpha_properties.py
    ├── test_network_properties.py
    ├── test_pcmci_properties.py
    ├── test_preprocessor_properties.py
    ├── test_report_properties.py
    ├── test_stability_properties.py
    └── test_nonlinear_properties.py
└── test_llm_gateway/          # LLM网关测试
    ├── __init__.py
    ├── conftest.py            # LLM网关测试fixtures
    └── test_config.py         # 配置测试
└── test_playwright_mcp/       # 网页自动化测试
    ├── __init__.py
    ├── conftest.py            # 网页自动化测试fixtures
    └── test_properties.py     # 属性测试
└── test_gui/                 # GUI模块测试
    ├── __init__.py
    ├── test_extraction_services.py    # 文档提取服务单元测试
    ├── test_extraction_integration.py # 文档提取集成测试
    ├── test_extraction_data_classes.py # 数据类验证
    └── verify_extraction_classes.py   # 语法验证脚本

docs/                          # 文档目录
├── README.md                  # 文档索引
├── backtest.md                # 回测框架文档
├── causal.md                  # 因果分析文档
├── factor_management.md       # 因子管理文档
├── gui.md                     # GUI使用文档
├── llm_gateway.md             # LLM网关文档
└── playwright_mcp.md          # 网页自动化MCP Server文档
```

## Module Responsibilities

### vbt_backtest 模块

| Module | 职责 |
|--------|------|
| `config` | 配置类定义：回测参数、并行参数、向量化参数、框架总配置 |
| `data` | 核心数据结构：价格数据、信号输出、回测结果、信号矩阵 |
| `parameter_grid` | 参数空间定义，组合生成，数量预估 |
| `signal` | 策略信号生成，向量化信号生成，输出标准化为布尔数组 |
| `engine` | 调用vectorbt执行回测，支持单次和向量化回测 |
| `rank_ic` | Spearman秩相关计算，滚动RankIC序列 |
| `executor` | 多进程并行执行，错误隔离，进度显示 |
| `aggregator` | 结果转DataFrame，排序筛选，CSV/Parquet导出 |
| `backtester` | 主入口，整合所有组件的 `run_grid_search` |

注：`TickAggregator` 从 `vbt_backtest.causal` 子模块导出，可直接从 `vbt_backtest` 主模块导入使用。

### vbt_backtest.causal 子模块

| Module | 职责 |
|--------|------|
| `models` | 数据模型：CausalEdge, StableCausalEdge, CausalMethod, 各��Config/Result类 |
| `aggregator` | TickAggregator: 将半秒Tick数据聚合为多周期K线 |
| `preprocessor` | Preprocessor: 平稳性检验(ADF)、协整检验(Johansen) |
| `pcmci_analyzer` | PCMCIAnalyzer: 使用tigramite执行PCMCI因果分析 |
| `granger_analyzer` | GrangerAnalyzer: 使用statsmodels执行格兰杰因果检验 |
| `hybrid_analyzer` | HybridAnalyzer: 先格兰杰筛选再PCMCI精化 |
| `dynotears_analyzer` | DYNOTEARSAnalyzer: 非线性因果发现（支持非线性关系） |
| `stability` | StabilityAnalyzer: 滚动窗口稳定性检验 |
| `network` | CausalNetworkBuilder: 构建因果关系网络图 |
| `alpha` | AlphaFactorGenerator: 将因果关系转化为Alpha因子 |
| `report` | CausalReportGenerator: 生成分析报告 |
| `analyzer` | FuturesCausalAnalyzer: 主入口facade，整合所有组件，支持方法选择 |

### factor_management 模块

| Module | 职责 |
|--------|------|
| `system` | 主入口facade，整合所有管理器 |
| `models/entities` | 核心实体：Factor, Category, BacktestRecord, Document |
| `models/extraction` | AI提取相关：FactorExtraction, OCRConfig, LLMConfig |
| `managers/factor_manager` | 因子CRUD操作，重名验证 |
| `managers/category_manager` | 分类层级管理，删除时因子迁移 |
| `managers/backtest_manager` | 回测记录管理，过滤导出 |
| `managers/document_manager` | 文档存储，全文搜索 |
| `storage/database` | SQLite连接管理，Schema创建 |
| `storage/repositories` | 各实体的数据访问层 |
| `storage/migrations` | 数据库版本迁移 |
| `storage/export_import` | JSON格式导入导出 |
| `ai/ocr_extractor` | DeepSeek OCR API调用 |
| `ai/llm_parser` | LLM因子信息提取，对话式优化 |
| `integration/hooks` | @record_backtest装饰器 |

### gui 模块

| Module | 职责 |
|--------|------|
| `app` | Marimo应用主文件，定义应用结构 |
| `main` | 主页面布局，导航和路由，包含AI配置侧边栏和文档提取Tab |
| `run` | 启动脚本，配置服务器参数 |
| `pages/factors` | 因子管理页面：列表、创建、编辑、删除，包含文档提取子Tab |
| `pages/backtest` | 回测页面：参数配置、执行、结果展示 |
| `pages/causal` | 因果分析页面：数据加载、方法选择、结果可视化 |
| `services/factor_service` | 因子业务服务，封装factor_management调用，包含文档提取方法(extract_from_document, parse_factor_from_markdown, create_factor_from_extraction, test_api_connection) |
| `services/backtest_service` | 回测业务服务，封装vbt_backtest调用 |
| `services/causal_service` | 因果分析服务，封装causal模块调用 |
| `components/charts` | 图表组件：Plotly图表封装 |
| `components/data_loader` | 数据加载组件：CSV/Parquet文件加载 |
| `components/parameter_form` | 参数表单组件：动态参数输入 |
| `components/result_table` | 结果表格组件：数据展示和导出 |
| `utils/config` | 配置管理：应用配置加载，包含OCRConfig和LLMConfig(可选) |
| `utils/data_utils` | 数据处理工具：数据转换和验证，包含ExtractionPageState(工作流状态)和ExtractionComponents(组件集合)数据类 |
| `utils/export_import` | 导入导出工具：结果导出功能 |

## Conventions

- 所有公开类在 `__init__.py` 中导出
- 配置类使用 `dataclass` 并提供默认值
- 数据类型注解使用 `typing` 模块
- 中文注释说明业务逻辑
- GUI模块使用Marimo框架，组件化设计
- 因果分析支持四种方法：PCMCI、Granger、Hybrid、DYNOTEARS
- LLM网关模块使用FastAPI框架，支持多后端路由和负载均衡
- 网页自动化模块使用FastMCP框架，支持LLM工具调用

### llm_gateway 模块

| Module | 职责 |
|--------|------|
| `models` | 数据模型：GatewayConfig, BackendConfig, APIKeyInfo, UsageRecord等 |
| `schemas` | API请求/响应模型：OpenAI和Anthropic兼容格式 |
| `config` | ConfigManager: YAML配置加载、环境变量覆盖、配置验证 |
| `app` | FastAPI应用主文件，组装组件和中间件 |
| `run` | 启动脚本，uvicorn服务器配置 |
| `database` | DatabaseManager: SQLite数据库管理 |
| `auth` | APIKeyManager: API密钥认证和权限管理 |
| `rate_limiter` | RateLimiter: 请求/Token速率限制 |
| `usage` | UsageTracker: 使用量追踪和统计 |
| `router` | ModelRouter: 模型路由和负载均衡 |
| `proxy` | ProxyManager: SOCKS5/HTTP代理管理 |
| `llm_service` | LLMService: LLM API调用封装 |
| `errors` | 错误类型定义和错误处理器 |
| `middleware/auth` | 认证中间件 |
| `middleware/logging` | 日志中间件 |
| `middleware/rate_limit` | 速率限制中间件 |
| `routers/openai` | OpenAI兼容API端点 |
| `routers/anthropic` | Anthropic兼容API端点 |
| `routers/admin` | 管理API端点（密钥管理、使用量查询） |
| `routers/health` | 健康检查端点 |

### playwright_mcp 模块

| Module | 职责 |
|--------|------|
| `models` | 数据模型：Task, TaskStep, Session, Fingerprint, Cookie, MCPResponse等 |
| `server` | PlaywrightMCPServer: FastMCP服务器，注册工具并处理请求 |
| `database` | DatabaseManager: SQLite数据库管理（任务、会话、指纹、缓存） |
| `browser_pool` | BrowserPool: 浏览器实例池管理，支持并发执行 |
| `fingerprint` | FingerprintManager: 浏览器指纹管理和伪装 |
| `session_manager` | SessionManager: 多账号会话管理，Cookie持久化 |
| `automation` | AutomationEngine: 自动化操作执行，支持反检测 |
| `mouse_mover` | BezierMouseMover: 人类化鼠标移动（贝塞尔曲线） |
| `nlp_selector` | NLPSelector: 自然语言转CSS/XPath选择器 |
| `dom_watcher` | DOMWatcher: DOM变化监听（MutationObserver） |
| `data_extractor` | DataExtractor: 结构化数据提取 |
| `task_manager` | TaskManager: 任务流程管理，支持参数化和条件分支 |
| `output_transformer` | TransformerRegistry: 输出格式转换（JSON/OpenAI/Markdown等） |
| `captcha_solver` | CaptchaSolver: 验证码处理（手动/2Captcha/Anti-Captcha） |
| `errors` | 错误类型定义和恢复策略 |
