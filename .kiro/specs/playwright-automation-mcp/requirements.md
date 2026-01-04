# Requirements Document

## Introduction

基于 Playwright + Camoufox 的智能网页自动化 MCP Server 系统。支持自然语言转自动化操作、DOM 变化监听、反爬虫机制，并提供可复用的 Task 流程管理。系统设计为 FastMCP Server，可被 LLM 调用执行各种网页自动化任务。

核心特性：
- 使用 Camoufox (Firefox) 作为反检测浏览器
- 复用现有 llm_gateway 模块进行 LLM 调用
- SQLite 存储 Task 和执行历史
- 支持多浏览器实例并发执行
- 可扩展的 CAPTCHA 处理模块

## Glossary

- **MCP_Server**: Model Context Protocol Server，提供工具给 LLM 调用的服务端
- **Task**: 一个可复用的自动化流程，包含多个步骤和配置，存储于 SQLite
- **Step**: Task 中的单个操作步骤（点击、输入、提取等）
- **Selector**: CSS/XPath 选择器，用于定位 DOM 元素
- **Camoufox**: 基于 Firefox 的反检测浏览器，支持指纹伪装
- **DOM_Watcher**: DOM 变化监听器，监控页面元素的新增、修改、删除
- **Fingerprint**: 浏览器指纹，包括 User-Agent、屏幕分辨率、WebGL 等特征
- **NLP_Selector**: 通过自然语言描述转换为 CSS/XPath 选择器的功能
- **Browser_Pool**: 浏览器实例池，管理多个并发浏览器实例
- **CAPTCHA_Solver**: 验证码处理模块，支持手动处理和第三方打码服务
- **LLM_Gateway**: 现有的 LLM API 网关模块，提供统一的 LLM 调用接口
- **Session_Manager**: 会话管理器，管理多账号的 Cookie 和登录状态
- **Bezier_Curve**: 贝塞尔曲线，用于生成人类化的鼠标移动轨迹
- **Output_Transformer**: 输出转换器，将任务结果转换为不同格式（JSON、OpenAI、Markdown 等）
- **Data_Extractor**: 数据提取器，从网页中提取结构化数据

## Requirements

### Requirement 1: MCP Server 基础架构

**User Story:** As a developer, I want to have a FastMCP-based server, so that LLM can call automation tools through MCP protocol.

#### Acceptance Criteria

1. THE MCP_Server SHALL expose tools via FastMCP framework
2. WHEN the server starts, THE MCP_Server SHALL initialize Camoufox browser instance
3. THE MCP_Server SHALL support async tool execution for concurrent requests
4. WHEN a tool is called, THE MCP_Server SHALL return structured JSON response
5. IF the server encounters an error, THEN THE MCP_Server SHALL return error details with error code

### Requirement 2: 自然语言转选择器

**User Story:** As a user, I want to describe elements in natural language, so that I can interact with web pages without knowing CSS/XPath.

#### Acceptance Criteria

1. WHEN a natural language description is provided, THE NLP_Selector SHALL convert it to CSS/XPath selector
2. THE NLP_Selector SHALL call LLM via existing llm_gateway module
3. WHEN multiple matching elements exist, THE NLP_Selector SHALL return all candidates with confidence scores
4. THE NLP_Selector SHALL cache successful conversions in SQLite with page URL as key
5. WHEN executing a Task, THE NLP_Selector SHALL first try cached selector for the URL
6. WHEN a cached selector fails (element not found), THE NLP_Selector SHALL re-query LLM for updated selector
7. THE NLP_Selector SHALL support context hints (page URL, surrounding text, DOM snapshot) for better accuracy
8. THE NLP_Selector SHALL send page DOM structure to LLM for accurate element identification
9. THE NLP_Selector SHALL store selector version history for rollback capability
10. WHEN a new selector is generated, THE NLP_Selector SHALL update the Task step with new selector

### Requirement 3: 自动化操作执行

**User Story:** As a user, I want to perform various automation actions, so that I can interact with web pages programmatically.

#### Acceptance Criteria

1. THE Automation_Engine SHALL support click action on elements
2. THE Automation_Engine SHALL support text input action with optional clearing
3. THE Automation_Engine SHALL support scroll action (to element, by pixels, to position)
4. THE Automation_Engine SHALL support hover action for triggering hover states
5. THE Automation_Engine SHALL support keyboard shortcuts (Enter, Tab, Escape, etc.)
6. THE Automation_Engine SHALL support file upload action
7. THE Automation_Engine SHALL support screenshot capture (full page, element, viewport)
8. WHEN an action is performed, THE Automation_Engine SHALL wait for page stability before returning
9. THE Automation_Engine SHALL support human-like mouse movement using Bezier curves
10. THE Automation_Engine SHALL add random micro-movements and jitter to mouse trajectory
11. THE Automation_Engine SHALL randomize click position within element bounds (not always center)
12. THE Automation_Engine SHALL support configurable action delays (min/max range)
13. THE Automation_Engine SHALL simulate realistic typing speed with random intervals

### Requirement 4: DOM 变化监听

**User Story:** As a user, I want to monitor DOM changes, so that I can react to dynamic page updates.

#### Acceptance Criteria

1. THE DOM_Watcher SHALL detect element additions in specified containers
2. THE DOM_Watcher SHALL detect element removals in specified containers
3. THE DOM_Watcher SHALL detect attribute changes on specified elements
4. THE DOM_Watcher SHALL detect text content changes on specified elements
5. WHEN a DOM change is detected, THE DOM_Watcher SHALL emit event with change details
6. THE DOM_Watcher SHALL support filtering by selector pattern
7. THE DOM_Watcher SHALL support timeout for waiting specific changes
8. THE DOM_Watcher SHALL use MutationObserver for efficient monitoring

### Requirement 5: 数据提取

**User Story:** As a user, I want to extract structured data from web pages, so that I can collect information in JSON format.

#### Acceptance Criteria

1. THE Data_Extractor SHALL extract text content from elements
2. THE Data_Extractor SHALL extract attribute values from elements
3. THE Data_Extractor SHALL extract table data as structured arrays
4. THE Data_Extractor SHALL extract list items as arrays
5. THE Data_Extractor SHALL support nested data extraction with schema definition
6. WHEN extracting data, THE Data_Extractor SHALL use LLM to parse unstructured content into JSON
7. THE Data_Extractor SHALL support pagination handling for multi-page extraction
8. THE Data_Extractor SHALL validate extracted data against provided JSON schema

### Requirement 6: Task 流程管理

**User Story:** As a user, I want to define and reuse automation workflows, so that I can execute complex tasks repeatedly.

#### Acceptance Criteria

1. THE Task_Manager SHALL support creating tasks with multiple steps
2. THE Task_Manager SHALL persist tasks to SQLite database
3. THE Task_Manager SHALL support loading and executing saved tasks by ID or name
4. THE Task_Manager SHALL support task parameters for dynamic values (variables, templates)
5. WHEN a step fails, THE Task_Manager SHALL support retry with configurable attempts and backoff
6. THE Task_Manager SHALL support conditional branching based on step results
7. THE Task_Manager SHALL support loop execution for repetitive operations
8. WHEN a selector fails, THE Task_Manager SHALL trigger NLP re-conversion automatically
9. THE Task_Manager SHALL log execution history with timestamps, results, and screenshots to SQLite
10. THE Task_Manager SHALL support task versioning for tracking changes
11. THE Task_Manager SHALL support task import/export as JSON for sharing

### Requirement 7: Task 输出格式管理

**User Story:** As a user, I want flexible output formats for task results, so that I can integrate with different systems and APIs.

#### Acceptance Criteria

1. THE Task_Manager SHALL support configurable output types per task
2. THE Task_Manager SHALL support RAW output type for original data (Dict/List)
3. THE Task_Manager SHALL support JSON output type for JSON string format
4. THE Task_Manager SHALL support OPENAI_CHAT output type for OpenAI Chat Completion format
5. THE Task_Manager SHALL support OPENAI_EMBEDDING output type for OpenAI Embedding format
6. THE Task_Manager SHALL support ANTHROPIC output type for Anthropic API format
7. THE Task_Manager SHALL support MARKDOWN output type for Markdown documents
8. THE Task_Manager SHALL support CSV output type for tabular data
9. THE Task_Manager SHALL support WEBHOOK output type for sending results to external endpoints
10. THE Task_Manager SHALL support CUSTOM output type with user-defined transformers
11. THE Task_Manager SHALL support Jinja2 templates for output formatting
12. THE Task_Manager SHALL allow registering custom transformers at runtime
13. WHEN a task completes, THE Task_Manager SHALL transform raw data using configured output type

### Requirement 8: 反爬虫机制

**User Story:** As a user, I want to bypass anti-bot detection, so that I can automate websites with protection.

#### Acceptance Criteria

1. THE Anti_Detection SHALL use Camoufox browser with stealth mode
2. THE Anti_Detection SHALL support custom browser fingerprint configuration
3. THE Anti_Detection SHALL randomize User-Agent from realistic pool
4. THE Anti_Detection SHALL support WebGL fingerprint spoofing
5. THE Anti_Detection SHALL support Canvas fingerprint spoofing
6. THE Anti_Detection SHALL support timezone and locale spoofing
7. THE Anti_Detection SHALL implement human-like delays between actions (configurable range)
8. THE Anti_Detection SHALL support proxy rotation (HTTP/SOCKS5)
9. THE Anti_Detection SHALL support cookie persistence across sessions
10. THE Anti_Detection SHALL detect CAPTCHA challenges and trigger CAPTCHA_Solver

### Requirement 9: CAPTCHA 处理模块

**User Story:** As a user, I want extensible CAPTCHA handling, so that I can choose manual solving or third-party services.

#### Acceptance Criteria

1. THE CAPTCHA_Solver SHALL detect common CAPTCHA types (reCAPTCHA, hCaptcha, image CAPTCHA, slider)
2. THE CAPTCHA_Solver SHALL support manual solving mode with user notification
3. THE CAPTCHA_Solver SHALL define abstract interface for third-party solver integration
4. THE CAPTCHA_Solver SHALL support 2Captcha API as reference implementation
5. THE CAPTCHA_Solver SHALL support Anti-Captcha API as optional provider
6. THE CAPTCHA_Solver SHALL support CapMonster Cloud API as optional provider
7. WHEN CAPTCHA is detected, THE CAPTCHA_Solver SHALL pause execution and wait for solution
8. THE CAPTCHA_Solver SHALL support configurable timeout for CAPTCHA solving
9. THE CAPTCHA_Solver SHALL log CAPTCHA encounters and solutions for analysis
10. THE CAPTCHA_Solver SHALL support provider fallback chain (try provider A, then B, then manual)

### Requirement 10: 指纹管理

**User Story:** As a user, I want to manage browser fingerprints, so that I can maintain consistent identities or rotate them.

#### Acceptance Criteria

1. THE Fingerprint_Manager SHALL support creating fingerprint profiles
2. THE Fingerprint_Manager SHALL support saving fingerprint profiles to storage
3. THE Fingerprint_Manager SHALL support loading fingerprint profiles by name
4. THE Fingerprint_Manager SHALL support random fingerprint generation
5. THE Fingerprint_Manager SHALL include screen resolution, color depth, timezone
6. THE Fingerprint_Manager SHALL include WebGL vendor and renderer strings
7. THE Fingerprint_Manager SHALL include audio context fingerprint
8. THE Fingerprint_Manager SHALL include font list fingerprint
9. WHEN a profile is loaded, THE Fingerprint_Manager SHALL apply all settings to browser

### Requirement 11: 浏览器实例池与并发控制

**User Story:** As a user, I want to run multiple browser instances concurrently, so that I can execute tasks in parallel.

#### Acceptance Criteria

1. THE Browser_Pool SHALL manage multiple Camoufox browser instances
2. THE Browser_Pool SHALL support configurable maximum concurrent instances
3. THE Browser_Pool SHALL support instance allocation with fingerprint assignment
4. THE Browser_Pool SHALL support instance recycling after task completion
5. WHEN all instances are busy, THE Browser_Pool SHALL queue requests
6. THE Browser_Pool SHALL support instance health check and auto-restart
7. THE Browser_Pool SHALL isolate instances with separate profiles and cookies
8. THE Browser_Pool SHALL support graceful shutdown of all instances
9. THE Browser_Pool SHALL track instance usage statistics

### Requirement 12: Session 与账号管理

**User Story:** As a user, I want to manage multiple account sessions, so that I can switch between different identities.

#### Acceptance Criteria

1. THE Session_Manager SHALL support creating named session profiles
2. THE Session_Manager SHALL persist session cookies to SQLite database
3. THE Session_Manager SHALL support loading session by profile name
4. THE Session_Manager SHALL support exporting session cookies as JSON
5. THE Session_Manager SHALL support importing session cookies from JSON/Netscape format
6. WHEN a session is loaded, THE Session_Manager SHALL inject cookies into browser context
7. THE Session_Manager SHALL support session expiration tracking
8. THE Session_Manager SHALL support binding session to specific fingerprint profile
9. THE Session_Manager SHALL support automatic session refresh before expiration
10. THE Session_Manager SHALL isolate sessions between browser instances
11. THE Session_Manager SHALL support localStorage and sessionStorage persistence

### Requirement 13: MCP 工具接口

**User Story:** As a developer, I want well-defined MCP tools, so that LLM can effectively use the automation capabilities.

#### Acceptance Criteria

1. THE MCP_Server SHALL expose `navigate` tool for URL navigation
2. THE MCP_Server SHALL expose `click` tool with selector or NLP description
3. THE MCP_Server SHALL expose `type` tool for text input
4. THE MCP_Server SHALL expose `extract` tool for data extraction
5. THE MCP_Server SHALL expose `screenshot` tool for page capture
6. THE MCP_Server SHALL expose `wait_for` tool for element/condition waiting
7. THE MCP_Server SHALL expose `watch_dom` tool for DOM monitoring
8. THE MCP_Server SHALL expose `run_task` tool for executing saved tasks
9. THE MCP_Server SHALL expose `save_task` tool for persisting workflows
10. THE MCP_Server SHALL expose `list_tasks` tool for viewing available tasks
11. THE MCP_Server SHALL expose `set_fingerprint` tool for fingerprint configuration
12. THE MCP_Server SHALL expose `get_page_content` tool for retrieving page HTML/text
13. THE MCP_Server SHALL expose `execute_js` tool for running custom JavaScript
14. THE MCP_Server SHALL expose `load_session` tool for loading account session
15. THE MCP_Server SHALL expose `save_session` tool for persisting current session
16. THE MCP_Server SHALL expose `list_sessions` tool for viewing available sessions
17. EACH tool SHALL have clear JSON schema for parameters and return values
18. THE MCP_Server SHALL support tool chaining for complex operations

### Requirement 14: 错误处理与恢复

**User Story:** As a user, I want robust error handling, so that automation can recover from failures gracefully.

#### Acceptance Criteria

1. IF an element is not found, THEN THE System SHALL retry with exponential backoff
2. IF a page navigation times out, THEN THE System SHALL report timeout error with URL
3. IF the browser crashes, THEN THE System SHALL restart browser from Browser_Pool and restore session
4. IF a selector becomes invalid, THEN THE System SHALL trigger NLP re-conversion
5. THE System SHALL capture screenshot on error for debugging
6. THE System SHALL log all errors with stack traces and context to SQLite
7. IF rate limiting is detected, THEN THE System SHALL pause and retry with configurable delay
8. IF CAPTCHA is detected, THEN THE System SHALL delegate to CAPTCHA_Solver
9. THE System SHALL support configurable error notification (webhook, email)
