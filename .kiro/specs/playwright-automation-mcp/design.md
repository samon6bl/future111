# Design Document

## Overview

本设计文档描述基于 Playwright + Camoufox 的智能网页自动化 MCP Server 系统的技术架构和实现方案。

系统采用模块化设计，核心组件包括：
- **MCP Server**: FastMCP 框架，暴露工具给 LLM 调用
- **Browser Pool**: 管理多个 Camoufox 浏览器实例
- **Automation Engine**: 执行自动化操作，支持反检测
- **NLP Selector**: 自然语言转 CSS/XPath 选择器
- **Task Manager**: 任务流程管理和持久化
- **Session Manager**: 多账号会话管理
- **CAPTCHA Solver**: 可扩展的验证码处理

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        MCP Server (FastMCP)                      │
│  ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────┐   │
│  │navigate │ │  click  │ │  type   │ │ extract │ │run_task │   │
│  └────┬────┘ └────┬────┘ └────┬────┘ └────┬────┘ └────┬────┘   │
└───────┼───────────┼───────────┼───────────┼───────────┼─────────┘
        │           │           │           │           │
        ▼           ▼           ▼           ▼           ▼
┌─────────────────────────────────────────────────────────────────┐
│                      Automation Engine                           │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐          │
│  │ MouseMover   │  │ KeyboardSim  │  │ DOM Watcher  │          │
│  │ (Bezier)     │  │ (HumanLike)  │  │ (Mutation)   │          │
│  └──────────────┘  └──────────────┘  └──────────────┘          │
└─────────────────────────────┬───────────────────────────────────┘
                              │
        ┌─────────────────────┼─────────────────────┐
        ▼                     ▼                     ▼
┌───────────────┐    ┌───────────────┐    ┌───────────────┐
│ NLP Selector  │    │ Browser Pool  │    │ Task Manager  │
│ (LLM Gateway) │    │ (Camoufox)    │    │ (SQLite)      │
└───────┬───────┘    └───────┬───────┘    └───────┬───────┘
        │                    │                    │
        ▼                    ▼                    ▼
┌───────────────┐    ┌───────────────┐    ┌───────────────┐
│ Selector      │    │ Fingerprint   │    │ Execution     │
│ Cache (SQLite)│    │ Manager       │    │ History       │
└───────────────┘    └───────┬───────┘    └───────────────┘
                             │
                    ┌────────┴────────┐
                    ▼                 ▼
            ┌───────────────┐ ┌───────────────┐
            │Session Manager│ │CAPTCHA Solver │
            │(Cookie/Storage)│ │(Extensible)   │
            └───────────────┘ └───────────────┘
```

## Components and Interfaces

### 1. MCP Server (server.py)

FastMCP 服务端，注册所有工具并处理请求。

```python
from dataclasses import dataclass, field
from typing import Optional, Dict, Any, List
from enum import Enum

class ToolResult(Enum):
    SUCCESS = "success"
    ERROR = "error"
    PENDING = "pending"  # For async operations like CAPTCHA

@dataclass
class MCPResponse:
    """MCP 工具响应"""
    status: ToolResult
    data: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    error_code: Optional[str] = None
    screenshot: Optional[str] = None  # Base64 encoded

@dataclass
class MCPServerConfig:
    """MCP Server 配置"""
    host: str = "localhost"
    port: int = 8765
    max_concurrent_browsers: int = 5
    llm_gateway_url: str = "http://localhost:8000"
    database_path: str = "automation.db"
    screenshot_dir: str = "./screenshots"
```

### 2. Browser Pool (browser_pool.py)

管理多个 Camoufox 浏览器实例。

```python
from dataclasses import dataclass, field
from typing import Optional, Dict, List
from enum import Enum
import asyncio

class BrowserStatus(Enum):
    IDLE = "idle"
    BUSY = "busy"
    ERROR = "error"
    STARTING = "starting"

@dataclass
class BrowserInstance:
    """浏览器实例"""
    id: str
    status: BrowserStatus
    fingerprint_id: Optional[str] = None
    session_id: Optional[str] = None
    created_at: float = 0.0
    last_used_at: float = 0.0
    task_count: int = 0

@dataclass
class BrowserPoolConfig:
    """浏览器池配置"""
    max_instances: int = 5
    instance_timeout: int = 300  # seconds
    health_check_interval: int = 60
    headless: bool = False
    proxy: Optional[str] = None

class IBrowserPool:
    """浏览器池接口"""
    async def acquire(self, fingerprint_id: Optional[str] = None, 
                      session_id: Optional[str] = None) -> BrowserInstance: ...
    async def release(self, instance_id: str) -> None: ...
    async def get_status(self) -> Dict[str, BrowserInstance]: ...
    async def shutdown(self) -> None: ...
```

### 3. Automation Engine (automation.py)

执行自动化操作，包含反检测机制。

```python
from dataclasses import dataclass, field
from typing import Optional, List, Tuple, Callable
from enum import Enum

class ActionType(Enum):
    CLICK = "click"
    TYPE = "type"
    SCROLL = "scroll"
    HOVER = "hover"
    KEYBOARD = "keyboard"
    UPLOAD = "upload"
    SCREENSHOT = "screenshot"

@dataclass
class ActionConfig:
    """操作配置"""
    min_delay: float = 0.1  # 最小延迟（秒）
    max_delay: float = 0.5  # 最大延迟（秒）
    typing_speed: Tuple[float, float] = (0.05, 0.15)  # 打字速度范围
    mouse_speed: float = 1.0  # 鼠标移动速度系数
    click_jitter: int = 5  # 点击位置随机偏移（像素）

@dataclass
class ActionResult:
    """操作结果"""
    success: bool
    action_type: ActionType
    selector: Optional[str] = None
    duration_ms: float = 0.0
    screenshot: Optional[str] = None
    error: Optional[str] = None

class IMouseMover:
    """鼠标移动接口（可扩展）"""
    async def move_to(self, page, x: int, y: int) -> None: ...
    async def move_to_element(self, page, element) -> None: ...

class BezierMouseMover(IMouseMover):
    """贝塞尔曲线鼠标移动（默认实现）"""
    def __init__(self, speed: float = 1.0, jitter: int = 3): ...
```

### 4. NLP Selector (nlp_selector.py)

自然语言转选择器，复用 llm_gateway。

```python
from dataclasses import dataclass, field
from typing import Optional, List, Dict

@dataclass
class SelectorCandidate:
    """选择器候选"""
    selector: str
    selector_type: str  # "css" or "xpath"
    confidence: float
    description: str

@dataclass
class SelectorCache:
    """选择器缓存"""
    id: str
    url_pattern: str  # URL 匹配模式
    nlp_description: str
    selector: str
    selector_type: str
    version: int = 1
    success_count: int = 0
    fail_count: int = 0
    created_at: float = 0.0
    updated_at: float = 0.0

@dataclass
class NLPSelectorConfig:
    """NLP 选择器配置"""
    llm_gateway_url: str = "http://localhost:8000"
    llm_model: str = "deepseek-chat"
    max_dom_length: int = 50000  # DOM 快照最大长度
    cache_enabled: bool = True
    auto_update_on_fail: bool = True

class INLPSelector:
    """NLP 选择器接口"""
    async def convert(self, description: str, page_url: str, 
                      dom_snapshot: str) -> List[SelectorCandidate]: ...
    async def get_cached(self, description: str, url_pattern: str) -> Optional[SelectorCache]: ...
    async def update_cache(self, cache_id: str, new_selector: str) -> None: ...
```

### 5. Task Manager (task_manager.py)

任务流程管理和持久化。

```python
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any, Union
from enum import Enum

class StepType(Enum):
    NAVIGATE = "navigate"
    CLICK = "click"
    TYPE = "type"
    EXTRACT = "extract"
    WAIT = "wait"
    SCREENSHOT = "screenshot"
    CONDITION = "condition"
    LOOP = "loop"
    WATCH_DOM = "watch_dom"
    TRANSFORM = "transform"  # 数据转换步骤

class TaskStatus(Enum):
    DRAFT = "draft"
    ACTIVE = "active"
    ARCHIVED = "archived"

class ExecutionStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    PAUSED = "paused"  # For CAPTCHA

class TaskOutputType(Enum):
    """任务输出类型（可扩展）"""
    RAW = "raw"                    # 原始数据（Dict/List）
    JSON = "json"                  # JSON 字符串
    OPENAI_CHAT = "openai_chat"    # OpenAI Chat Completion 格式
    OPENAI_EMBEDDING = "openai_embedding"  # OpenAI Embedding 格式
    ANTHROPIC = "anthropic"        # Anthropic 格式
    MARKDOWN = "markdown"          # Markdown 文档
    CSV = "csv"                    # CSV 格式
    WEBHOOK = "webhook"            # 发送到 Webhook
    CUSTOM = "custom"              # 自定义转换器

@dataclass
class OutputConfig:
    """输出配置"""
    type: TaskOutputType = TaskOutputType.RAW
    template: Optional[str] = None  # 输出模板（支持 Jinja2）
    webhook_url: Optional[str] = None  # Webhook URL
    custom_transformer: Optional[str] = None  # 自定义转换器名称
    openai_model: Optional[str] = None  # OpenAI 模型名（用于格式化）
    include_metadata: bool = False  # 是否包含元数据

@dataclass
class TaskStep:
    """任务步骤"""
    id: str
    type: StepType
    name: str
    selector: Optional[str] = None  # CSS/XPath
    nlp_description: Optional[str] = None  # 自然语言描述
    value: Optional[str] = None  # 输入值或提取 schema
    timeout: int = 30000  # ms
    retry_count: int = 3
    retry_delay: int = 1000  # ms
    condition: Optional[str] = None  # 条件表达式
    on_success: Optional[str] = None  # 成功后跳转步骤 ID
    on_failure: Optional[str] = None  # 失败后跳转步骤 ID
    output_key: Optional[str] = None  # 步骤输出存储的 key

@dataclass
class Task:
    """自动化任务"""
    id: str
    name: str
    description: str
    steps: List[TaskStep]
    parameters: Dict[str, Any] = field(default_factory=dict)
    output_config: OutputConfig = field(default_factory=OutputConfig)
    status: TaskStatus = TaskStatus.DRAFT
    version: int = 1
    created_at: float = 0.0
    updated_at: float = 0.0

@dataclass
class TaskResult:
    """任务执行结果"""
    task_id: str
    success: bool
    raw_data: Any  # 原始提取数据
    formatted_output: Any  # 格式化后的输出
    output_type: TaskOutputType
    step_results: Dict[str, Any] = field(default_factory=dict)  # 各步骤结果
    metadata: Dict[str, Any] = field(default_factory=dict)
    execution_time_ms: float = 0.0
    error: Optional[str] = None

@dataclass
class ExecutionLog:
    """执行日志"""
    id: str
    task_id: str
    step_id: str
    status: ExecutionStatus
    started_at: float
    finished_at: Optional[float] = None
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    screenshot: Optional[str] = None
```

### 5.1 Output Transformer (output_transformer.py)

输出格式转换器，支持多种输出格式。

```python
from dataclasses import dataclass
from typing import Any, Dict, Optional, Protocol
from abc import ABC, abstractmethod

class IOutputTransformer(ABC):
    """输出转换器接口（可扩展）"""
    @abstractmethod
    def transform(self, data: Any, config: OutputConfig) -> Any: ...
    @abstractmethod
    def get_content_type(self) -> str: ...

class RawTransformer(IOutputTransformer):
    """原始数据转换器"""
    def transform(self, data: Any, config: OutputConfig) -> Any:
        return data
    def get_content_type(self) -> str:
        return "application/json"

class OpenAIChatTransformer(IOutputTransformer):
    """转换为 OpenAI Chat Completion 格式"""
    def transform(self, data: Any, config: OutputConfig) -> Dict:
        return {
            "id": f"chatcmpl-{uuid.uuid4().hex[:8]}",
            "object": "chat.completion",
            "created": int(time.time()),
            "model": config.openai_model or "gpt-4",
            "choices": [{
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": self._format_content(data, config)
                },
                "finish_reason": "stop"
            }],
            "usage": {
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "total_tokens": 0
            }
        }
    
    def _format_content(self, data: Any, config: OutputConfig) -> str:
        if config.template:
            return self._render_template(config.template, data)
        return json.dumps(data, ensure_ascii=False, indent=2)
    
    def get_content_type(self) -> str:
        return "application/json"

class OpenAIEmbeddingTransformer(IOutputTransformer):
    """转换为 OpenAI Embedding 格式"""
    def transform(self, data: Any, config: OutputConfig) -> Dict:
        # 将提取的文本数据转换为 embedding 请求格式
        return {
            "object": "list",
            "data": [
                {"object": "embedding", "index": i, "embedding": []}
                for i, _ in enumerate(data if isinstance(data, list) else [data])
            ],
            "model": config.openai_model or "text-embedding-ada-002",
            "usage": {"prompt_tokens": 0, "total_tokens": 0}
        }
    
    def get_content_type(self) -> str:
        return "application/json"

class MarkdownTransformer(IOutputTransformer):
    """转换为 Markdown 格式"""
    def transform(self, data: Any, config: OutputConfig) -> str:
        if config.template:
            return self._render_template(config.template, data)
        return self._auto_markdown(data)
    
    def _auto_markdown(self, data: Any) -> str:
        # 自动将数据转换为 Markdown 表格或列表
        pass
    
    def get_content_type(self) -> str:
        return "text/markdown"

class CSVTransformer(IOutputTransformer):
    """转换为 CSV 格式"""
    def transform(self, data: Any, config: OutputConfig) -> str:
        # 将列表数据转换为 CSV
        pass
    
    def get_content_type(self) -> str:
        return "text/csv"

class WebhookTransformer(IOutputTransformer):
    """发送到 Webhook"""
    async def transform(self, data: Any, config: OutputConfig) -> Dict:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                config.webhook_url,
                json=data,
                headers={"Content-Type": "application/json"}
            )
            return {
                "webhook_status": response.status_code,
                "webhook_response": response.text
            }
    
    def get_content_type(self) -> str:
        return "application/json"

class TransformerRegistry:
    """转换器注册表（支持自定义扩展）"""
    _transformers: Dict[TaskOutputType, IOutputTransformer] = {}
    _custom_transformers: Dict[str, IOutputTransformer] = {}
    
    @classmethod
    def register(cls, output_type: TaskOutputType, transformer: IOutputTransformer):
        cls._transformers[output_type] = transformer
    
    @classmethod
    def register_custom(cls, name: str, transformer: IOutputTransformer):
        cls._custom_transformers[name] = transformer
    
    @classmethod
    def get(cls, output_type: TaskOutputType, custom_name: Optional[str] = None) -> IOutputTransformer:
        if output_type == TaskOutputType.CUSTOM and custom_name:
            return cls._custom_transformers.get(custom_name, RawTransformer())
        return cls._transformers.get(output_type, RawTransformer())
```

### 6. Session Manager (session_manager.py)

多账号会话管理。

```python
from dataclasses import dataclass, field
from typing import Optional, List, Dict

@dataclass
class Cookie:
    """Cookie 数据"""
    name: str
    value: str
    domain: str
    path: str = "/"
    expires: Optional[float] = None
    http_only: bool = False
    secure: bool = False
    same_site: str = "Lax"

@dataclass
class Session:
    """会话数据"""
    id: str
    name: str
    cookies: List[Cookie]
    local_storage: Dict[str, str] = field(default_factory=dict)
    session_storage: Dict[str, str] = field(default_factory=dict)
    fingerprint_id: Optional[str] = None
    created_at: float = 0.0
    updated_at: float = 0.0
    expires_at: Optional[float] = None

class ISessionManager:
    """会话管理接口"""
    async def create(self, name: str, fingerprint_id: Optional[str] = None) -> Session: ...
    async def load(self, session_id: str) -> Session: ...
    async def save(self, session: Session) -> None: ...
    async def delete(self, session_id: str) -> None: ...
    async def list_all(self) -> List[Session]: ...
    async def export_cookies(self, session_id: str, format: str = "json") -> str: ...
    async def import_cookies(self, name: str, data: str, format: str = "json") -> Session: ...
```

### 7. Fingerprint Manager (fingerprint.py)

浏览器指纹管理。

```python
from dataclasses import dataclass, field
from typing import Optional, List

@dataclass
class Fingerprint:
    """浏览器指纹"""
    id: str
    name: str
    user_agent: str
    screen_width: int = 1920
    screen_height: int = 1080
    color_depth: int = 24
    timezone: str = "Asia/Shanghai"
    locale: str = "zh-CN"
    webgl_vendor: str = "Google Inc. (NVIDIA)"
    webgl_renderer: str = "ANGLE (NVIDIA, NVIDIA GeForce GTX 1080)"
    canvas_noise: float = 0.0001
    audio_noise: float = 0.0001
    fonts: List[str] = field(default_factory=list)
    created_at: float = 0.0

class IFingerprintManager:
    """指纹管理接口"""
    async def create(self, name: str, **kwargs) -> Fingerprint: ...
    async def generate_random(self, name: str) -> Fingerprint: ...
    async def load(self, fingerprint_id: str) -> Fingerprint: ...
    async def save(self, fingerprint: Fingerprint) -> None: ...
    async def list_all(self) -> List[Fingerprint]: ...
    async def apply_to_browser(self, fingerprint: Fingerprint, browser_context) -> None: ...
```

### 8. CAPTCHA Solver (captcha_solver.py)

可扩展的验证码处理模块。

```python
from dataclasses import dataclass
from typing import Optional, Protocol
from enum import Enum
from abc import ABC, abstractmethod

class CaptchaType(Enum):
    RECAPTCHA_V2 = "recaptcha_v2"
    RECAPTCHA_V3 = "recaptcha_v3"
    HCAPTCHA = "hcaptcha"
    IMAGE = "image"
    SLIDER = "slider"
    UNKNOWN = "unknown"

@dataclass
class CaptchaChallenge:
    """验证码挑战"""
    type: CaptchaType
    site_key: Optional[str] = None
    page_url: str = ""
    image_base64: Optional[str] = None
    extra_data: Optional[dict] = None

@dataclass
class CaptchaSolution:
    """验证码解决方案"""
    success: bool
    token: Optional[str] = None
    answer: Optional[str] = None
    error: Optional[str] = None
    provider: str = "manual"
    solve_time_ms: float = 0.0

class ICaptchaSolver(ABC):
    """验证码解决器接口（可扩展）"""
    @abstractmethod
    async def solve(self, challenge: CaptchaChallenge) -> CaptchaSolution: ...
    @abstractmethod
    def supports(self, captcha_type: CaptchaType) -> bool: ...

class ManualCaptchaSolver(ICaptchaSolver):
    """手动解决验证码"""
    async def solve(self, challenge: CaptchaChallenge) -> CaptchaSolution: ...

class TwoCaptchaSolver(ICaptchaSolver):
    """2Captcha API 实现"""
    def __init__(self, api_key: str): ...

class AntiCaptchaSolver(ICaptchaSolver):
    """Anti-Captcha API 实现"""
    def __init__(self, api_key: str): ...

class CapMonsterSolver(ICaptchaSolver):
    """CapMonster Cloud API 实现"""
    def __init__(self, api_key: str): ...

@dataclass
class CaptchaSolverConfig:
    """验证码解决器配置"""
    providers: List[str] = field(default_factory=lambda: ["manual"])
    two_captcha_key: Optional[str] = None
    anti_captcha_key: Optional[str] = None
    capmonster_key: Optional[str] = None
    timeout: int = 120  # seconds
    fallback_to_manual: bool = True
```

### 9. DOM Watcher (dom_watcher.py)

DOM 变化监听器。

```python
from dataclasses import dataclass
from typing import Optional, List, Callable
from enum import Enum

class DOMChangeType(Enum):
    ADDED = "added"
    REMOVED = "removed"
    ATTRIBUTE = "attribute"
    TEXT = "text"

@dataclass
class DOMChange:
    """DOM 变化事件"""
    type: DOMChangeType
    selector: str
    old_value: Optional[str] = None
    new_value: Optional[str] = None
    timestamp: float = 0.0

@dataclass
class WatchConfig:
    """监听配置"""
    container_selector: str
    filter_selector: Optional[str] = None
    watch_attributes: bool = True
    watch_text: bool = True
    watch_children: bool = True
    timeout: int = 30000  # ms

class IDOMWatcher:
    """DOM 监听接口"""
    async def watch(self, page, config: WatchConfig, 
                    callback: Callable[[DOMChange], None]) -> str: ...
    async def wait_for_change(self, page, config: WatchConfig) -> DOMChange: ...
    async def stop(self, watch_id: str) -> None: ...
```

### 10. Data Extractor (data_extractor.py)

数据提取模块。

```python
from dataclasses import dataclass
from typing import Optional, List, Dict, Any

@dataclass
class ExtractionSchema:
    """提取 schema"""
    fields: Dict[str, Dict[str, Any]]  # field_name -> {selector, type, ...}
    is_list: bool = False
    pagination: Optional[Dict[str, Any]] = None

@dataclass
class ExtractedData:
    """提取结果"""
    success: bool
    data: Any  # Dict or List[Dict]
    page_count: int = 1
    errors: List[str] = field(default_factory=list)

class IDataExtractor:
    """数据提取接口"""
    async def extract(self, page, schema: ExtractionSchema) -> ExtractedData: ...
    async def extract_with_llm(self, page, prompt: str, 
                                output_schema: Dict) -> ExtractedData: ...
```

## Data Models

### SQLite Schema

```sql
-- 任务表
CREATE TABLE tasks (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    description TEXT,
    steps TEXT NOT NULL,  -- JSON
    parameters TEXT,  -- JSON
    output_config TEXT,  -- JSON (OutputConfig)
    status TEXT DEFAULT 'draft',
    version INTEGER DEFAULT 1,
    created_at REAL,
    updated_at REAL
);

-- 执行历史表
CREATE TABLE execution_logs (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL,
    step_id TEXT,
    status TEXT NOT NULL,
    started_at REAL NOT NULL,
    finished_at REAL,
    result TEXT,  -- JSON
    error TEXT,
    screenshot_path TEXT,
    FOREIGN KEY (task_id) REFERENCES tasks(id)
);

-- 任务执行结果表（存储格式化输出）
CREATE TABLE task_results (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL,
    execution_id TEXT NOT NULL,
    output_type TEXT NOT NULL,
    raw_data TEXT,  -- JSON
    formatted_output TEXT,  -- 格式化后的输出
    content_type TEXT,  -- MIME type
    metadata TEXT,  -- JSON
    execution_time_ms REAL,
    created_at REAL,
    FOREIGN KEY (task_id) REFERENCES tasks(id)
);

-- 自定义转换器表
CREATE TABLE custom_transformers (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    description TEXT,
    code TEXT NOT NULL,  -- Python 代码或配置
    created_at REAL,
    updated_at REAL
);

-- 选择器缓存表
CREATE TABLE selector_cache (
    id TEXT PRIMARY KEY,
    url_pattern TEXT NOT NULL,
    nlp_description TEXT NOT NULL,
    selector TEXT NOT NULL,
    selector_type TEXT DEFAULT 'css',
    version INTEGER DEFAULT 1,
    success_count INTEGER DEFAULT 0,
    fail_count INTEGER DEFAULT 0,
    created_at REAL,
    updated_at REAL,
    UNIQUE(url_pattern, nlp_description)
);

-- 会话表
CREATE TABLE sessions (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    cookies TEXT NOT NULL,  -- JSON
    local_storage TEXT,  -- JSON
    session_storage TEXT,  -- JSON
    fingerprint_id TEXT,
    created_at REAL,
    updated_at REAL,
    expires_at REAL,
    FOREIGN KEY (fingerprint_id) REFERENCES fingerprints(id)
);

-- 指纹表
CREATE TABLE fingerprints (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    user_agent TEXT NOT NULL,
    screen_width INTEGER DEFAULT 1920,
    screen_height INTEGER DEFAULT 1080,
    color_depth INTEGER DEFAULT 24,
    timezone TEXT DEFAULT 'Asia/Shanghai',
    locale TEXT DEFAULT 'zh-CN',
    webgl_vendor TEXT,
    webgl_renderer TEXT,
    canvas_noise REAL DEFAULT 0.0001,
    audio_noise REAL DEFAULT 0.0001,
    fonts TEXT,  -- JSON array
    created_at REAL
);

-- CAPTCHA 日志表
CREATE TABLE captcha_logs (
    id TEXT PRIMARY KEY,
    type TEXT NOT NULL,
    page_url TEXT,
    provider TEXT,
    success INTEGER,
    solve_time_ms REAL,
    created_at REAL
);

-- 错误日志表
CREATE TABLE error_logs (
    id TEXT PRIMARY KEY,
    task_id TEXT,
    step_id TEXT,
    error_type TEXT NOT NULL,
    error_message TEXT,
    stack_trace TEXT,
    screenshot_path TEXT,
    context TEXT,  -- JSON
    created_at REAL
);
```


## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system-essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

Based on the prework analysis, the following properties have been identified:

### Property 1: MCP Response Structure Consistency
*For any* MCP tool call (success or error), the response SHALL be a valid JSON object containing `status`, and either `data` (on success) or `error` and `error_code` (on failure).
**Validates: Requirements 1.4, 1.5**

### Property 2: Concurrent Tool Execution
*For any* set of independent tool calls submitted concurrently, all calls SHALL complete without blocking each other, and total execution time SHALL be less than sequential execution time.
**Validates: Requirements 1.3**

### Property 3: Selector Cache Consistency
*For any* successful NLP-to-selector conversion, the result SHALL be cached in SQLite. Subsequent requests with the same description and URL pattern SHALL return the cached selector first.
**Validates: Requirements 2.4, 2.5**

### Property 4: Selector Version History
*For any* selector update (due to cache miss or manual update), the previous version SHALL be preserved in history, and version number SHALL increment.
**Validates: Requirements 2.9, 2.10**

### Property 5: Human-Like Mouse Movement
*For any* mouse movement from point A to point B, the trajectory SHALL follow a Bezier curve pattern with random micro-movements, and the path length SHALL be greater than the straight-line distance.
**Validates: Requirements 3.9, 3.10**

### Property 6: Click Position Randomization
*For any* click action on an element, the click position SHALL be within the element bounds, and over multiple clicks on the same element, positions SHALL vary (not always center).
**Validates: Requirements 3.11**

### Property 7: Action Delay Bounds
*For any* automation action with configured delay range [min, max], the actual delay SHALL be within this range.
**Validates: Requirements 3.12**

### Property 8: DOM Change Event Completeness
*For any* DOM change (addition, removal, attribute, text) within a watched container, the emitted event SHALL contain the change type, affected selector, and timestamp.
**Validates: Requirements 4.5**

### Property 9: DOM Watch Filter Correctness
*For any* DOM watcher with a filter selector, only changes matching the filter SHALL be reported.
**Validates: Requirements 4.6**

### Property 10: Task Persistence Round-Trip
*For any* valid Task object, saving to SQLite and then loading by ID or name SHALL produce an equivalent Task object.
**Validates: Requirements 6.2, 6.3**

### Property 11: Task Parameter Substitution
*For any* Task with parameters and step values containing parameter placeholders, executing the task with parameter values SHALL substitute all placeholders correctly.
**Validates: Requirements 6.4**

### Property 12: Task Retry Behavior
*For any* Task step configured with retry_count=N, if the step fails, it SHALL be retried up to N times before marking as failed.
**Validates: Requirements 6.5**

### Property 13: Execution History Logging
*For any* Task execution (success or failure), an execution log entry SHALL be created with task_id, status, timestamps, and result/error.
**Validates: Requirements 6.9**

### Property 14: Task Version Increment
*For any* Task update operation, the version number SHALL increment by 1.
**Validates: Requirements 6.10**

### Property 15: Task Import/Export Round-Trip
*For any* valid Task, exporting to JSON and then importing SHALL produce an equivalent Task (excluding auto-generated fields like id and timestamps).
**Validates: Requirements 6.11**

### Property 16: CAPTCHA Provider Fallback
*For any* CAPTCHA challenge with multiple providers configured, if provider A fails, the system SHALL try provider B, and so on until success or all providers exhausted.
**Validates: Requirements 8.10**

### Property 17: Fingerprint Persistence Round-Trip
*For any* valid Fingerprint profile, saving to storage and then loading by ID or name SHALL produce an equivalent Fingerprint object.
**Validates: Requirements 9.2, 9.3**

### Property 18: Browser Pool Instance Isolation
*For any* two browser instances from the pool, they SHALL have separate profiles, cookies, and storage (no data leakage between instances).
**Validates: Requirements 10.7**

### Property 19: Browser Pool Capacity Limit
*For any* number of concurrent acquire requests exceeding max_instances, excess requests SHALL be queued and processed when instances become available.
**Validates: Requirements 10.2, 10.5**

### Property 20: Session Persistence Round-Trip
*For any* valid Session object, saving to SQLite and then loading by ID or name SHALL produce an equivalent Session object with all cookies and storage data.
**Validates: Requirements 11.2, 11.3**

### Property 21: Session Cookie Injection
*For any* loaded Session, injecting cookies into a browser context SHALL result in the browser having all session cookies accessible.
**Validates: Requirements 11.6**

### Property 22: Data Extraction Schema Validation
*For any* data extraction with a JSON schema, the extracted data SHALL be validated against the schema, and validation errors SHALL be reported.
**Validates: Requirements 5.8**

### Property 23: Output Transformer Consistency
*For any* Task with a configured output_type, the TaskResult.formatted_output SHALL match the expected format for that output_type (e.g., OpenAI Chat format for OPENAI_CHAT type).
**Validates: Requirements 6.4 (extended)**

### Property 24: Custom Transformer Registration
*For any* registered custom transformer, calling TransformerRegistry.get(CUSTOM, name) SHALL return the registered transformer instance.
**Validates: Requirements 6.4 (extended)**

### Property 25: Output Template Rendering
*For any* OutputConfig with a template, the formatted output SHALL contain all data fields substituted into the template correctly.
**Validates: Requirements 6.4 (extended)**

## Error Handling

### Error Types

```python
from enum import Enum

class ErrorCode(Enum):
    # Browser errors
    BROWSER_CRASH = "E001"
    BROWSER_TIMEOUT = "E002"
    BROWSER_NOT_AVAILABLE = "E003"
    
    # Element errors
    ELEMENT_NOT_FOUND = "E101"
    ELEMENT_NOT_VISIBLE = "E102"
    ELEMENT_NOT_INTERACTABLE = "E103"
    
    # Selector errors
    SELECTOR_INVALID = "E201"
    SELECTOR_AMBIGUOUS = "E202"
    NLP_CONVERSION_FAILED = "E203"
    
    # Task errors
    TASK_NOT_FOUND = "E301"
    TASK_STEP_FAILED = "E302"
    TASK_TIMEOUT = "E303"
    TASK_PARAMETER_MISSING = "E304"
    
    # Session errors
    SESSION_NOT_FOUND = "E401"
    SESSION_EXPIRED = "E402"
    COOKIE_INJECTION_FAILED = "E403"
    
    # CAPTCHA errors
    CAPTCHA_DETECTED = "E501"
    CAPTCHA_SOLVE_FAILED = "E502"
    CAPTCHA_TIMEOUT = "E503"
    
    # Network errors
    NAVIGATION_FAILED = "E601"
    RATE_LIMITED = "E602"
    PROXY_ERROR = "E603"
    
    # LLM errors
    LLM_GATEWAY_ERROR = "E701"
    LLM_RESPONSE_INVALID = "E702"
```

### Error Recovery Strategies

| Error Code | Recovery Strategy |
|------------|-------------------|
| E001 | Restart browser from pool, restore session |
| E002 | Retry with increased timeout |
| E101 | Retry with exponential backoff, then NLP re-conversion |
| E201 | Trigger NLP re-conversion |
| E302 | Retry step up to configured retry_count |
| E501 | Delegate to CAPTCHA_Solver |
| E602 | Pause and retry with configurable delay |

## Testing Strategy

### Unit Tests
- Test individual components in isolation
- Mock external dependencies (LLM Gateway, Camoufox)
- Focus on edge cases and error conditions

### Property-Based Tests
- Use Hypothesis library for Python
- Minimum 100 iterations per property
- Test data model round-trips
- Test invariants across operations

### Integration Tests
- Test component interactions
- Use real Camoufox browser (headless mode)
- Test MCP tool chains

### Test Configuration
```python
# pytest + hypothesis
from hypothesis import settings, given, strategies as st

@settings(max_examples=100)
@given(st.text(min_size=1))
def test_task_name_persistence(name):
    """Property 10: Task persistence round-trip"""
    # Test implementation
    pass
```

### Test Categories
| Category | Framework | Focus |
|----------|-----------|-------|
| Unit | pytest | Component isolation |
| Property | hypothesis | Invariants, round-trips |
| Integration | pytest + playwright | End-to-end flows |
| Performance | locust | Concurrent load |
