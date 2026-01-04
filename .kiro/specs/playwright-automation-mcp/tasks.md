# Implementation Plan: Playwright Automation MCP Server

## Overview

基于 Playwright + Camoufox 的智能网页自动化 MCP Server 系统实现计划。使用 Python 实现，FastMCP 框架，SQLite 存储，复用现有 llm_gateway 模块。

## Tasks

- [x] 1. 项目初始化和基础架构
  - [x] 1.1 创建项目目录结构和配置文件
    - 创建 `src/playwright_mcp/` 目录结构
    - 配置 `pyproject.toml` 添加依赖（fastmcp, playwright, camoufox, httpx, jinja2）
    - 创建 `__init__.py` 导出公开 API
    - _Requirements: 1.1_

  - [x] 1.2 实现数据库管理模块 (database.py)
    - 创建 `DatabaseManager` 类
    - 实现 SQLite 连接管理和 Schema 创建
    - 创建所有 9 个表（tasks, execution_logs, task_results, selector_cache, sessions, fingerprints, captcha_logs, error_logs, custom_transformers）
    - _Requirements: 6.2, 12.2_

  - [x] 1.3 实现核心数据模型 (models.py)
    - 创建所有 Enum 类型（StepType, TaskStatus, ExecutionStatus, TaskOutputType, etc.）
    - 创建所有 dataclass（Task, TaskStep, Session, Fingerprint, etc.）
    - _Requirements: 6.1, 7.1, 10.1, 12.1_

  - [x] 1.4 编写数据模型属性测试
    - **Property 10: Task Persistence Round-Trip**
    - **Property 17: Fingerprint Persistence Round-Trip**
    - **Property 20: Session Persistence Round-Trip**
    - **Validates: Requirements 6.2, 6.3, 9.2, 9.3, 11.2, 11.3**

- [x] 2. Checkpoint - 确保基础架构测试通过
  - 确保所有测试通过，如有问题请询问用户

- [x] 3. 浏览器池和指纹管理
  - [x] 3.1 实现指纹管理器 (fingerprint.py)
    - 创建 `Fingerprint` dataclass
    - 实现 `FingerprintManager` 类（create, load, save, generate_random, apply_to_browser）
    - 实现随机指纹生成（User-Agent, WebGL, Canvas, Audio, Fonts）
    - _Requirements: 10.1-10.9_

  - [x] 3.2 实现浏览器池 (browser_pool.py)
    - 创建 `BrowserInstance` 和 `BrowserPoolConfig` dataclass
    - 实现 `BrowserPool` 类（acquire, release, get_status, shutdown）
    - 集成 Camoufox 浏览器初始化
    - 实现实例隔离（独立 profile 和 cookies）
    - 实现健康检查和自动重启
    - _Requirements: 11.1-11.9_

  - [x] 3.3 编写浏览器池属性测试
    - **Property 18: Browser Pool Instance Isolation**
    - **Property 19: Browser Pool Capacity Limit**
    - **Validates: Requirements 10.7, 10.2, 10.5**

- [x] 4. Session 管理
  - [x] 4.1 实现 Session 管理器 (session_manager.py)
    - 创建 `Cookie` 和 `Session` dataclass
    - 实现 `SessionManager` 类（create, load, save, delete, list_all）
    - 实现 Cookie 导入/导出（JSON, Netscape 格式）
    - 实现 localStorage/sessionStorage 持久化
    - 实现 Session 与 Fingerprint 绑定
    - _Requirements: 12.1-12.11_

  - [x] 4.2 编写 Session 管理属性测试
    - **Property 20: Session Persistence Round-Trip**
    - **Property 21: Session Cookie Injection**
    - **Validates: Requirements 11.2, 11.3, 11.6**

- [x] 5. Checkpoint - 确保浏览器和 Session 管理测试通过
  - 确保所有测试通过，如有问题请询问用户

- [x] 6. 自动化引擎
  - [x] 6.1 实现鼠标移动模块 (mouse_mover.py)
    - 创建 `IMouseMover` 接口
    - 实现 `BezierMouseMover` 类（贝塞尔曲线轨迹）
    - 实现随机微抖动和偏移
    - 实现点击位置随机化
    - _Requirements: 3.9-3.11_

  - [x] 6.2 编写鼠标移动属性测试
    - **Property 5: Human-Like Mouse Movement**
    - **Property 6: Click Position Randomization**
    - **Validates: Requirements 3.9, 3.10, 3.11**

  - [x] 6.3 实现自动化引擎 (automation.py)
    - 创建 `ActionType`, `ActionConfig`, `ActionResult` dataclass
    - 实现 `AutomationEngine` 类
    - 实现 click, type, scroll, hover, keyboard, upload, screenshot 操作
    - 集成 `BezierMouseMover`
    - 实现可配置延迟和人类化打字速度
    - _Requirements: 3.1-3.13_

  - [x] 6.4 编写自动化引擎属性测试
    - **Property 7: Action Delay Bounds**
    - **Validates: Requirements 3.12**

- [x] 7. DOM 监听和数据提取
  - [x] 7.1 实现 DOM 监听器 (dom_watcher.py)
    - 创建 `DOMChangeType`, `DOMChange`, `WatchConfig` dataclass
    - 实现 `DOMWatcher` 类（watch, wait_for_change, stop）
    - 使用 MutationObserver 实现高效监听
    - 实现选择器过滤
    - _Requirements: 4.1-4.8_

  - [x] 7.2 编写 DOM 监听属性测试
    - **Property 8: DOM Change Event Completeness**
    - **Property 9: DOM Watch Filter Correctness**
    - **Validates: Requirements 4.5, 4.6**

  - [x] 7.3 实现数据提取器 (data_extractor.py)
    - 创建 `ExtractionSchema`, `ExtractedData` dataclass
    - 实现 `DataExtractor` 类（extract, extract_with_llm）
    - 实现文本、属性、表格、列表提取
    - 集成 llm_gateway 进行非结构化内容解析
    - 实现 JSON Schema 验证
    - _Requirements: 5.1-5.8_

  - [x] 7.4 编写数据提取属性测试
    - **Property 22: Data Extraction Schema Validation**
    - **Validates: Requirements 5.8**

- [x] 8. Checkpoint - 确保自动化引擎测试通过
  - 确保所有测试通过，如有问题请询问用户

- [x] 9. NLP 选择器
  - [x] 9.1 实现 NLP 选择器 (nlp_selector.py)
    - 创建 `SelectorCandidate`, `SelectorCache`, `NLPSelectorConfig` dataclass
    - 实现 `NLPSelector` 类（convert, get_cached, update_cache）
    - 集成 llm_gateway 进行 NLP 转换
    - 实现 SQLite 缓存（按 URL 模式索引）
    - 实现版本历史和自动更新
    - _Requirements: 2.1-2.10_

  - [x] 9.2 编写 NLP 选择器属性测试
    - **Property 3: Selector Cache Consistency**
    - **Property 4: Selector Version History**
    - **Validates: Requirements 2.4, 2.5, 2.9, 2.10**

- [-] 10. Task 管理和输出转换
  - [x] 10.1 实现输出转换器 (output_transformer.py)
    - 创建 `IOutputTransformer` 接口
    - 实现 `RawTransformer`, `OpenAIChatTransformer`, `OpenAIEmbeddingTransformer`
    - 实现 `MarkdownTransformer`, `CSVTransformer`, `WebhookTransformer`
    - 实现 `TransformerRegistry` 注册表
    - 支持 Jinja2 模板渲染
    - _Requirements: 7.1-7.13_

  - [x] 10.2 编写输出转换属性测试
    - **Property 23: Output Transformer Consistency**
    - **Property 24: Custom Transformer Registration**
    - **Property 25: Output Template Rendering**
    - **Validates: Requirements 7.1-7.13**

  - [x] 10.3 实现 Task 管理器 (task_manager.py)
    - 创建 `Task`, `TaskStep`, `TaskResult`, `ExecutionLog` dataclass
    - 实现 `TaskManager` 类（create, load, save, execute, list_all）
    - 实现步骤执行（条件分支、循环、重试）
    - 实现参数替换和模板渲染
    - 集成 `OutputTransformer` 进行结果转换
    - 实现执行历史日志
    - _Requirements: 6.1-6.11_

  - [ ] 10.4 编写 Task 管理属性测试
    - **Property 10: Task Persistence Round-Trip**
    - **Property 11: Task Parameter Substitution**
    - **Property 12: Task Retry Behavior**
    - **Property 13: Execution History Logging**
    - **Property 14: Task Version Increment**
    - **Property 15: Task Import/Export Round-Trip**
    - **Validates: Requirements 6.2-6.11**

- [ ] 11. Checkpoint - 确保 Task 管理测试通过
  - 确保所有测试通过，如有问题请询问用户

- [-] 12. CAPTCHA 处理
  - [x] 12.1 实现 CAPTCHA 解决器 (captcha_solver.py)
    - 创建 `CaptchaType`, `CaptchaChallenge`, `CaptchaSolution` dataclass
    - 创建 `ICaptchaSolver` 抽象接口
    - 实现 `ManualCaptchaSolver`（手动模式）
    - 实现 `TwoCaptchaSolver`（2Captcha API）
    - 实现 `CaptchaSolverChain`（provider fallback）
    - _Requirements: 9.1-9.10_

  - [ ] 12.2 编写 CAPTCHA 处理属性测试
    - **Property 16: CAPTCHA Provider Fallback**
    - **Validates: Requirements 8.10**

- [x] 13. 错误处理
  - [x] 13.1 实现错误处理模块 (errors.py)
    - 创建 `ErrorCode` 枚举
    - 创建自定义异常类（BrowserError, SelectorError, TaskError, etc.）
    - 实现错误日志记录（SQLite）
    - 实现错误截图捕获
    - 实现错误恢复策略
    - _Requirements: 14.1-14.9_

- [-] 14. MCP Server 集成
  - [x] 14.1 实现 MCP Server (server.py)
    - 创建 `MCPResponse`, `MCPServerConfig` dataclass
    - 使用 FastMCP 框架创建服务端
    - 注册所有 18 个工具（navigate, click, type, extract, screenshot, wait_for, watch_dom, run_task, save_task, list_tasks, set_fingerprint, get_page_content, execute_js, load_session, save_session, list_sessions, etc.）
    - 实现工具参数 JSON Schema
    - 集成所有组件（BrowserPool, TaskManager, SessionManager, etc.）
    - _Requirements: 1.1-1.5, 13.1-13.18_

  - [ ] 14.2 编写 MCP Server 属性测试
    - **Property 1: MCP Response Structure Consistency**
    - **Property 2: Concurrent Tool Execution**
    - **Validates: Requirements 1.3, 1.4, 1.5**

- [ ] 15. Checkpoint - 确保 MCP Server 测试通过
  - 确保所有测试通过，如有问题请询问用户

- [ ] 16. 集成测试和文档
  - [ ] 16.1 编写集成测试
    - 测试完整的自动化流程（导航 → 点击 → 提取 → 转换）
    - 测试 Task 执行流程
    - 测试 Session 切换
    - 测试错误恢复

  - [ ] 16.2 编写文档
    - 创建 `docs/playwright_mcp.md` 使用文档
    - 更新 `README.md` 添加模块说明
    - 添加 MCP 配置示例

- [ ] 17. Final Checkpoint - 确保所有测试通过
  - 确保所有测试通过，如有问题请询问用户

## Notes

- All tasks are required for comprehensive testing
- Each task references specific requirements for traceability
- Checkpoints ensure incremental validation
- Property tests validate universal correctness properties
- Unit tests validate specific examples and edge cases
- 使用 Python 3.9+ 和 hypothesis 进行属性测试
- 复用现有 llm_gateway 模块进行 LLM 调用
