# Playwright Automation MCP Server

基于 Playwright + Camoufox 的智能网页自动化 MCP Server 系统。支持自然语言转自动化操作、DOM 变化监听、反爬虫机制，并提供可复用的 Task 流程管理。

## 功能特性

- **MCP Server** - 基于 FastMCP 框架，提供工具给 LLM 调用
- **自然语言选择器** - 通过自然语言描述定位 DOM 元素
- **反爬虫机制** - 使用 Camoufox 浏览器，支持指纹伪装
- **Task 流程管理** - 可复用的自动化流程，支持参数化和条件分支
- **DOM 监听** - 实时监控页面元素变化
- **CAPTCHA 处理** - 可扩展的验证码处理模块
- **Session 管理** - 多账号会话管理，Cookie 持久化
- **输出转换** - 支持多种输出格式（JSON、OpenAI、Markdown 等）

## 安装

```bash
# 安装自动化模块依赖
uv pip install -e ".[automation]"

# 安装 Playwright 浏览器
uv run playwright install firefox
```

## 快速开始

### 作为 MCP Server 运行

```bash
# 启动 MCP Server
uv run python -m playwright_mcp
```

### 在代码中使用

```python
from playwright_mcp import (
    PlaywrightMCPServer,
    MCPServerConfig,
    create_mcp_server,
    run_server,
)

# 创建配置
config = MCPServerConfig(
    max_concurrent_browsers=5,
    llm_gateway_url="http://localhost:8000",
    database_path="automation.db",
)

# 创建并运行服务器
server = create_mcp_server(config)
run_server(server)
```

## MCP 工具列表

### 导航工具

| 工具 | 说明 |
|------|------|
| `navigate` | 导航到指定 URL |
| `get_page_content` | 获取页面 HTML 或文本内容 |
| `screenshot` | 截取页面或元素截图 |

### 交互工具

| 工具 | 说明 |
|------|------|
| `click` | 点击元素（支持 CSS/XPath/自然语言） |
| `type` | 在输入框中输入文本 |
| `scroll` | 滚动页面或元素 |
| `hover` | 悬停在元素上 |
| `wait_for` | 等待元素或条件 |

### 数据提取工具

| 工具 | 说明 |
|------|------|
| `extract` | 从页面提取结构化数据 |
| `watch_dom` | 监听 DOM 变化 |
| `execute_js` | 执行自定义 JavaScript |

### Task 管理工具

| 工具 | 说明 |
|------|------|
| `run_task` | 执行保存的自动化任务 |
| `save_task` | 保存自动化任务 |
| `list_tasks` | 列出所有任务 |

### Session 管理工具

| 工具 | 说明 |
|------|------|
| `load_session` | 加载保存的会话 |
| `save_session` | 保存当前会话 |
| `list_sessions` | 列出所有会话 |
| `set_fingerprint` | 设置浏览器指纹 |

## 核心组件

### BrowserPool - 浏览器池

管理多个 Camoufox 浏览器实例，支持并发执行。

```python
from playwright_mcp import BrowserPool, BrowserPoolConfig

config = BrowserPoolConfig(
    max_instances=5,
    instance_timeout=300,
    headless=False,
)

pool = BrowserPool(config, fingerprint_manager)
browser = await pool.acquire()
# 使用浏览器...
await pool.release(browser.instance.id)
```

### NLPSelector - 自然语言选择器

通过自然语言描述转换为 CSS/XPath 选择器。

```python
from playwright_mcp import NLPSelector, NLPSelectorConfig

config = NLPSelectorConfig(
    llm_gateway_url="http://localhost:8000",
    llm_model="deepseek-chat",
    cache_enabled=True,
)

selector = await create_nlp_selector(db, config)
candidates = await selector.convert(
    "登录按钮",
    page_url="https://example.com",
    dom_snapshot=dom_html,
)
```

### TaskManager - 任务管理器

管理可复用的自动化流程。

```python
from playwright_mcp import (
    TaskManager,
    Task,
    TaskStep,
    StepType,
    OutputConfig,
    TaskOutputType,
)

# 创建任务
task = Task(
    id="task-001",
    name="登录流程",
    description="自动登录网站",
    steps=[
        TaskStep(
            id="step-1",
            type=StepType.NAVIGATE,
            name="打开登录页",
            value="https://example.com/login",
        ),
        TaskStep(
            id="step-2",
            type=StepType.TYPE,
            name="输入用户名",
            nlp_description="用户名输入框",
            value="${username}",
        ),
        TaskStep(
            id="step-3",
            type=StepType.CLICK,
            name="点击登录",
            nlp_description="登录按钮",
        ),
    ],
    parameters={"username": "default_user"},
    output_config=OutputConfig(type=TaskOutputType.JSON),
)

# 保存并执行
await task_manager.save(task)
result = await task_manager.execute("task-001", {"username": "my_user"})
```

### SessionManager - 会话管理器

管理多账号的 Cookie 和登录状态。

```python
from playwright_mcp import SessionManager, Session

session_manager = SessionManager(db)

# 保存当前会话
session = await session_manager.create("my_account")
await session_manager.save(session)

# 加载会话
session = await session_manager.load(session_id)
```

### FingerprintManager - 指纹管理器

管理浏览器指纹配置。

```python
from playwright_mcp import FingerprintManager, Fingerprint

fingerprint_manager = FingerprintManager(db)

# 生成随机指纹
fingerprint = await fingerprint_manager.generate_random("profile-1")

# 应用指纹到浏览器
await fingerprint_manager.apply_to_browser(fingerprint, browser_context)
```

### CaptchaSolver - 验证码处理

可扩展的验证码处理模块。

```python
from playwright_mcp import (
    create_captcha_solver,
    CaptchaSolverConfig,
    CaptchaChallenge,
    CaptchaType,
)

config = CaptchaSolverConfig(
    providers=["2captcha", "manual"],
    two_captcha_key="your-api-key",
    fallback_to_manual=True,
)

solver = create_captcha_solver(config)
challenge = CaptchaChallenge(
    type=CaptchaType.RECAPTCHA_V2,
    site_key="site-key",
    page_url="https://example.com",
)
solution = await solver.solve(challenge)
```

## 输出格式

支持多种输出格式转换：

| 类型 | 说明 |
|------|------|
| `RAW` | 原始数据（Dict/List） |
| `JSON` | JSON 字符串 |
| `OPENAI_CHAT` | OpenAI Chat Completion 格式 |
| `OPENAI_EMBEDDING` | OpenAI Embedding 格式 |
| `ANTHROPIC` | Anthropic API 格式 |
| `MARKDOWN` | Markdown 文档 |
| `CSV` | CSV 格式 |
| `WEBHOOK` | 发送到 Webhook |
| `CUSTOM` | 自定义转换器 |

```python
from playwright_mcp import OutputConfig, TaskOutputType

# 配置输出格式
output_config = OutputConfig(
    type=TaskOutputType.OPENAI_CHAT,
    openai_model="gpt-4",
    include_metadata=True,
)
```

## 错误处理

系统提供完善的错误处理和恢复机制：

```python
from playwright_mcp import (
    PlaywrightMCPError,
    BrowserError,
    ElementNotFoundError,
    SelectorError,
    TaskError,
    CaptchaError,
    ErrorHandler,
    create_error_handler,
)

# 创建错误处理器
error_handler = create_error_handler(db, screenshot_dir)

try:
    # 执行操作...
except ElementNotFoundError as e:
    # 元素未找到，可能需要更新选择器
    pass
except CaptchaError as e:
    # 遇到验证码
    pass
```

## 数据模型

### 核心枚举

```python
from playwright_mcp import (
    StepType,        # 任务步骤类型
    TaskStatus,      # 任务状态
    ExecutionStatus, # 执行状态
    TaskOutputType,  # 输出类型
    BrowserStatus,   # 浏览器状态
    ActionType,      # 操作类型
    DOMChangeType,   # DOM 变化类型
    CaptchaType,     # 验证码类型
    ErrorCode,       # 错误代码
)
```

### 核心数据类

```python
from playwright_mcp import (
    # Task 相关
    Task,
    TaskStep,
    TaskResult,
    ExecutionLog,
    OutputConfig,
    # Browser 相关
    BrowserInstance,
    BrowserPoolConfig,
    ActionConfig,
    ActionResult,
    # Session 相关
    Cookie,
    Session,
    # Fingerprint 相关
    Fingerprint,
    # Selector 相关
    SelectorCandidate,
    SelectorCache,
    NLPSelectorConfig,
    # DOM 相关
    DOMChange,
    WatchConfig,
    # 数据提取相关
    ExtractionSchema,
    ExtractedData,
    # CAPTCHA 相关
    CaptchaChallenge,
    CaptchaSolution,
    CaptchaSolverConfig,
    # MCP 相关
    MCPResponse,
    MCPServerConfig,
)
```

## 配置示例

### MCP Server 配置

```python
config = MCPServerConfig(
    host="localhost",
    port=8765,
    max_concurrent_browsers=5,
    llm_gateway_url="http://localhost:8000",
    database_path="automation.db",
    screenshot_dir="./screenshots",
)
```

### 浏览器池配置

```python
pool_config = BrowserPoolConfig(
    max_instances=5,
    instance_timeout=300,
    health_check_interval=60,
    headless=False,
    proxy="socks5://127.0.0.1:1080",
)
```

## 与 LLM Gateway 集成

playwright_mcp 复用 llm_gateway 模块进行 LLM 调用：

```python
# NLP 选择器使用 llm_gateway 进行自然语言转换
nlp_config = NLPSelectorConfig(
    llm_gateway_url="http://localhost:8000",  # llm_gateway 地址
    llm_model="deepseek-chat",
)
```

## 测试

```bash
# 运行 playwright_mcp 测试
uv run pytest tests/test_playwright_mcp/ -v
```
