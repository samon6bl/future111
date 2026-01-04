"""
Core Data Models for Playwright Automation MCP Server

包含所有 Enum 类型和 dataclass 定义。
"""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple


# ============================================================================
# Enum Types
# ============================================================================

class StepType(Enum):
    """任务步骤类型"""
    NAVIGATE = "navigate"
    CLICK = "click"
    TYPE = "type"
    EXTRACT = "extract"
    WAIT = "wait"
    SCREENSHOT = "screenshot"
    CONDITION = "condition"
    LOOP = "loop"
    WATCH_DOM = "watch_dom"
    TRANSFORM = "transform"


class TaskStatus(Enum):
    """任务状态"""
    DRAFT = "draft"
    ACTIVE = "active"
    ARCHIVED = "archived"


class ExecutionStatus(Enum):
    """执行状态"""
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


class BrowserStatus(Enum):
    """浏览器实例状态"""
    IDLE = "idle"
    BUSY = "busy"
    ERROR = "error"
    STARTING = "starting"


class ActionType(Enum):
    """自动化操作类型"""
    CLICK = "click"
    TYPE = "type"
    SCROLL = "scroll"
    HOVER = "hover"
    KEYBOARD = "keyboard"
    UPLOAD = "upload"
    SCREENSHOT = "screenshot"


class DOMChangeType(Enum):
    """DOM 变化类型"""
    ADDED = "added"
    REMOVED = "removed"
    ATTRIBUTE = "attribute"
    TEXT = "text"


class CaptchaType(Enum):
    """验证码类型"""
    RECAPTCHA_V2 = "recaptcha_v2"
    RECAPTCHA_V3 = "recaptcha_v3"
    HCAPTCHA = "hcaptcha"
    IMAGE = "image"
    SLIDER = "slider"
    UNKNOWN = "unknown"


class ToolResult(Enum):
    """MCP 工具执行结果状态"""
    SUCCESS = "success"
    ERROR = "error"
    PENDING = "pending"  # For async operations like CAPTCHA


class ErrorCode(Enum):
    """错误代码"""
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


# ============================================================================
# Task Related Dataclasses
# ============================================================================

@dataclass
class OutputConfig:
    """输出配置"""
    type: TaskOutputType = TaskOutputType.RAW
    template: Optional[str] = None  # 输出模板（支持 Jinja2）
    webhook_url: Optional[str] = None  # Webhook URL
    custom_transformer: Optional[str] = None  # 自定义转换器名称
    openai_model: Optional[str] = None  # OpenAI 模型名（用于格式化）
    include_metadata: bool = False  # 是否包含元数据
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "type": self.type.value,
            "template": self.template,
            "webhook_url": self.webhook_url,
            "custom_transformer": self.custom_transformer,
            "openai_model": self.openai_model,
            "include_metadata": self.include_metadata,
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "OutputConfig":
        """从字典创建"""
        return cls(
            type=TaskOutputType(data.get("type", "raw")),
            template=data.get("template"),
            webhook_url=data.get("webhook_url"),
            custom_transformer=data.get("custom_transformer"),
            openai_model=data.get("openai_model"),
            include_metadata=data.get("include_metadata", False),
        )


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
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "id": self.id,
            "type": self.type.value,
            "name": self.name,
            "selector": self.selector,
            "nlp_description": self.nlp_description,
            "value": self.value,
            "timeout": self.timeout,
            "retry_count": self.retry_count,
            "retry_delay": self.retry_delay,
            "condition": self.condition,
            "on_success": self.on_success,
            "on_failure": self.on_failure,
            "output_key": self.output_key,
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "TaskStep":
        """从字典创建"""
        return cls(
            id=data["id"],
            type=StepType(data["type"]),
            name=data["name"],
            selector=data.get("selector"),
            nlp_description=data.get("nlp_description"),
            value=data.get("value"),
            timeout=data.get("timeout", 30000),
            retry_count=data.get("retry_count", 3),
            retry_delay=data.get("retry_delay", 1000),
            condition=data.get("condition"),
            on_success=data.get("on_success"),
            on_failure=data.get("on_failure"),
            output_key=data.get("output_key"),
        )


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
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "steps": [step.to_dict() for step in self.steps],
            "parameters": self.parameters,
            "output_config": self.output_config.to_dict(),
            "status": self.status.value,
            "version": self.version,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Task":
        """从字典创建"""
        return cls(
            id=data["id"],
            name=data["name"],
            description=data.get("description", ""),
            steps=[TaskStep.from_dict(s) for s in data.get("steps", [])],
            parameters=data.get("parameters", {}),
            output_config=OutputConfig.from_dict(data.get("output_config", {})),
            status=TaskStatus(data.get("status", "draft")),
            version=data.get("version", 1),
            created_at=data.get("created_at", time.time()),
            updated_at=data.get("updated_at", time.time()),
        )
    
    def to_json(self) -> str:
        """转换为 JSON 字符串"""
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=2)
    
    @classmethod
    def from_json(cls, json_str: str) -> "Task":
        """从 JSON 字符串创建"""
        return cls.from_dict(json.loads(json_str))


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


# ============================================================================
# Browser Related Dataclasses
# ============================================================================

@dataclass
class BrowserInstance:
    """浏览器实例"""
    id: str
    status: BrowserStatus
    fingerprint_id: Optional[str] = None
    session_id: Optional[str] = None
    created_at: float = field(default_factory=time.time)
    last_used_at: float = field(default_factory=time.time)
    task_count: int = 0


@dataclass
class BrowserPoolConfig:
    """浏览器池配置"""
    max_instances: int = 5
    instance_timeout: int = 300  # seconds
    health_check_interval: int = 60
    headless: bool = False
    proxy: Optional[str] = None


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


# ============================================================================
# Session Related Dataclasses
# ============================================================================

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
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "name": self.name,
            "value": self.value,
            "domain": self.domain,
            "path": self.path,
            "expires": self.expires,
            "httpOnly": self.http_only,
            "secure": self.secure,
            "sameSite": self.same_site,
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Cookie":
        """从字典创建"""
        return cls(
            name=data["name"],
            value=data["value"],
            domain=data["domain"],
            path=data.get("path", "/"),
            expires=data.get("expires"),
            http_only=data.get("httpOnly", data.get("http_only", False)),
            secure=data.get("secure", False),
            same_site=data.get("sameSite", data.get("same_site", "Lax")),
        )


@dataclass
class Session:
    """会话数据"""
    id: str
    name: str
    cookies: List[Cookie]
    local_storage: Dict[str, str] = field(default_factory=dict)
    session_storage: Dict[str, str] = field(default_factory=dict)
    fingerprint_id: Optional[str] = None
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    expires_at: Optional[float] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "id": self.id,
            "name": self.name,
            "cookies": [c.to_dict() for c in self.cookies],
            "local_storage": self.local_storage,
            "session_storage": self.session_storage,
            "fingerprint_id": self.fingerprint_id,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "expires_at": self.expires_at,
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Session":
        """从字典创建"""
        return cls(
            id=data["id"],
            name=data["name"],
            cookies=[Cookie.from_dict(c) for c in data.get("cookies", [])],
            local_storage=data.get("local_storage", {}),
            session_storage=data.get("session_storage", {}),
            fingerprint_id=data.get("fingerprint_id"),
            created_at=data.get("created_at", time.time()),
            updated_at=data.get("updated_at", time.time()),
            expires_at=data.get("expires_at"),
        )
    
    def to_json(self) -> str:
        """转换为 JSON 字符串"""
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=2)
    
    @classmethod
    def from_json(cls, json_str: str) -> "Session":
        """从 JSON 字符串创建"""
        return cls.from_dict(json.loads(json_str))


# ============================================================================
# Fingerprint Related Dataclasses
# ============================================================================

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
    created_at: float = field(default_factory=time.time)
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "id": self.id,
            "name": self.name,
            "user_agent": self.user_agent,
            "screen_width": self.screen_width,
            "screen_height": self.screen_height,
            "color_depth": self.color_depth,
            "timezone": self.timezone,
            "locale": self.locale,
            "webgl_vendor": self.webgl_vendor,
            "webgl_renderer": self.webgl_renderer,
            "canvas_noise": self.canvas_noise,
            "audio_noise": self.audio_noise,
            "fonts": self.fonts,
            "created_at": self.created_at,
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Fingerprint":
        """从字典创建"""
        return cls(
            id=data["id"],
            name=data["name"],
            user_agent=data["user_agent"],
            screen_width=data.get("screen_width", 1920),
            screen_height=data.get("screen_height", 1080),
            color_depth=data.get("color_depth", 24),
            timezone=data.get("timezone", "Asia/Shanghai"),
            locale=data.get("locale", "zh-CN"),
            webgl_vendor=data.get("webgl_vendor", "Google Inc. (NVIDIA)"),
            webgl_renderer=data.get("webgl_renderer", "ANGLE (NVIDIA, NVIDIA GeForce GTX 1080)"),
            canvas_noise=data.get("canvas_noise", 0.0001),
            audio_noise=data.get("audio_noise", 0.0001),
            fonts=data.get("fonts", []),
            created_at=data.get("created_at", time.time()),
        )
    
    def to_json(self) -> str:
        """转换为 JSON 字符串"""
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=2)
    
    @classmethod
    def from_json(cls, json_str: str) -> "Fingerprint":
        """从 JSON 字符串创建"""
        return cls.from_dict(json.loads(json_str))


# ============================================================================
# Selector Related Dataclasses
# ============================================================================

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
    selector_type: str = "css"
    version: int = 1
    success_count: int = 0
    fail_count: int = 0
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)


@dataclass
class NLPSelectorConfig:
    """NLP 选择器配置"""
    llm_gateway_url: str = "http://localhost:8000"
    llm_model: str = "deepseek-chat"
    max_dom_length: int = 50000  # DOM 快照最大长度
    cache_enabled: bool = True
    auto_update_on_fail: bool = True


# ============================================================================
# DOM Related Dataclasses
# ============================================================================

@dataclass
class DOMChange:
    """DOM 变化事件"""
    type: DOMChangeType
    selector: str
    old_value: Optional[str] = None
    new_value: Optional[str] = None
    timestamp: float = field(default_factory=time.time)


@dataclass
class WatchConfig:
    """监听配置"""
    container_selector: str
    filter_selector: Optional[str] = None
    watch_attributes: bool = True
    watch_text: bool = True
    watch_children: bool = True
    timeout: int = 30000  # ms


# ============================================================================
# Data Extraction Related Dataclasses
# ============================================================================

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


# ============================================================================
# CAPTCHA Related Dataclasses
# ============================================================================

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


@dataclass
class CaptchaSolverConfig:
    """验证码解决器配置"""
    providers: List[str] = field(default_factory=lambda: ["manual"])
    two_captcha_key: Optional[str] = None
    anti_captcha_key: Optional[str] = None
    capmonster_key: Optional[str] = None
    timeout: int = 120  # seconds
    fallback_to_manual: bool = True


# ============================================================================
# MCP Related Dataclasses
# ============================================================================

@dataclass
class MCPResponse:
    """MCP 工具响应"""
    status: ToolResult
    data: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    error_code: Optional[str] = None
    screenshot: Optional[str] = None  # Base64 encoded
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        result = {"status": self.status.value}
        if self.data is not None:
            result["data"] = self.data
        if self.error is not None:
            result["error"] = self.error
        if self.error_code is not None:
            result["error_code"] = self.error_code
        if self.screenshot is not None:
            result["screenshot"] = self.screenshot
        return result


@dataclass
class MCPServerConfig:
    """MCP Server 配置"""
    host: str = "localhost"
    port: int = 8765
    max_concurrent_browsers: int = 5
    llm_gateway_url: str = "http://localhost:8000"
    database_path: str = "automation.db"
    screenshot_dir: str = "./screenshots"
