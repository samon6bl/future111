"""
Error Handling Module for Playwright Automation MCP Server

错误处理模块，包含：
- 自定义异常类（BrowserError, SelectorError, TaskError 等）
- 错误日志记录（SQLite）
- 错误截图捕获
- 错误恢复策略

Requirements: 14.1-14.9
"""

from __future__ import annotations

import asyncio
import base64
import json
import time
import traceback
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Type, TypeVar, Union

from playwright_mcp.models import ErrorCode


# ============================================================================
# Custom Exception Classes
# ============================================================================

class PlaywrightMCPError(Exception):
    """
    Playwright MCP 基础异常类
    
    所有自定义异常的基类，包含错误代码和上下文信息。
    """
    
    def __init__(
        self,
        message: str,
        error_code: ErrorCode,
        context: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None,
    ):
        """
        初始化异常
        
        Args:
            message: 错误消息
            error_code: 错误代码
            context: 错误上下文信息
            cause: 原始异常
        """
        super().__init__(message)
        self.message = message
        self.error_code = error_code
        self.context = context or {}
        self.cause = cause
        self.timestamp = time.time()
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "error_type": self.__class__.__name__,
            "error_code": self.error_code.value,
            "message": self.message,
            "context": self.context,
            "timestamp": self.timestamp,
            "cause": str(self.cause) if self.cause else None,
        }
    
    def __str__(self) -> str:
        return f"[{self.error_code.value}] {self.message}"


# Browser Errors
class BrowserError(PlaywrightMCPError):
    """浏览器相关错误"""
    pass


class BrowserCrashError(BrowserError):
    """浏览器崩溃错误"""
    
    def __init__(
        self,
        message: str = "Browser crashed unexpectedly",
        context: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None,
    ):
        super().__init__(message, ErrorCode.BROWSER_CRASH, context, cause)


class BrowserTimeoutError(BrowserError):
    """浏览器超时错误"""
    
    def __init__(
        self,
        message: str = "Browser operation timed out",
        url: Optional[str] = None,
        timeout_ms: Optional[int] = None,
        context: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None,
    ):
        ctx = context or {}
        if url:
            ctx["url"] = url
        if timeout_ms:
            ctx["timeout_ms"] = timeout_ms
        super().__init__(message, ErrorCode.BROWSER_TIMEOUT, ctx, cause)


class BrowserNotAvailableError(BrowserError):
    """浏览器不可用错误"""
    
    def __init__(
        self,
        message: str = "No browser instance available",
        context: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None,
    ):
        super().__init__(message, ErrorCode.BROWSER_NOT_AVAILABLE, context, cause)


# Element Errors
class ElementError(PlaywrightMCPError):
    """元素相关错误"""
    pass


class ElementNotFoundError(ElementError):
    """元素未找到错误"""
    
    def __init__(
        self,
        selector: str,
        message: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None,
    ):
        msg = message or f"Element not found: {selector}"
        ctx = context or {}
        ctx["selector"] = selector
        super().__init__(msg, ErrorCode.ELEMENT_NOT_FOUND, ctx, cause)


class ElementNotVisibleError(ElementError):
    """元素不可见错误"""
    
    def __init__(
        self,
        selector: str,
        message: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None,
    ):
        msg = message or f"Element not visible: {selector}"
        ctx = context or {}
        ctx["selector"] = selector
        super().__init__(msg, ErrorCode.ELEMENT_NOT_VISIBLE, ctx, cause)


class ElementNotInteractableError(ElementError):
    """元素不可交互错误"""
    
    def __init__(
        self,
        selector: str,
        message: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None,
    ):
        msg = message or f"Element not interactable: {selector}"
        ctx = context or {}
        ctx["selector"] = selector
        super().__init__(msg, ErrorCode.ELEMENT_NOT_INTERACTABLE, ctx, cause)


# Selector Errors
class SelectorError(PlaywrightMCPError):
    """选择器相关错误"""
    pass


class SelectorInvalidError(SelectorError):
    """选择器无效错误"""
    
    def __init__(
        self,
        selector: str,
        message: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None,
    ):
        msg = message or f"Invalid selector: {selector}"
        ctx = context or {}
        ctx["selector"] = selector
        super().__init__(msg, ErrorCode.SELECTOR_INVALID, ctx, cause)


class SelectorAmbiguousError(SelectorError):
    """选择器匹配多个元素错误"""
    
    def __init__(
        self,
        selector: str,
        match_count: int,
        message: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None,
    ):
        msg = message or f"Selector matches {match_count} elements: {selector}"
        ctx = context or {}
        ctx["selector"] = selector
        ctx["match_count"] = match_count
        super().__init__(msg, ErrorCode.SELECTOR_AMBIGUOUS, ctx, cause)


class NLPConversionError(SelectorError):
    """NLP 转换失败错误"""
    
    def __init__(
        self,
        description: str,
        message: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None,
    ):
        msg = message or f"Failed to convert NLP description: {description}"
        ctx = context or {}
        ctx["nlp_description"] = description
        super().__init__(msg, ErrorCode.NLP_CONVERSION_FAILED, ctx, cause)


# Task Errors
class TaskError(PlaywrightMCPError):
    """任务相关错误"""
    pass


class TaskNotFoundError(TaskError):
    """任务未找到错误"""
    
    def __init__(
        self,
        task_id: Optional[str] = None,
        task_name: Optional[str] = None,
        message: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None,
    ):
        identifier = task_id or task_name or "unknown"
        msg = message or f"Task not found: {identifier}"
        ctx = context or {}
        if task_id:
            ctx["task_id"] = task_id
        if task_name:
            ctx["task_name"] = task_name
        super().__init__(msg, ErrorCode.TASK_NOT_FOUND, ctx, cause)


class TaskStepError(TaskError):
    """任务步骤执行错误"""
    
    def __init__(
        self,
        task_id: str,
        step_id: str,
        step_name: str,
        message: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None,
    ):
        msg = message or f"Task step failed: {step_name} (step_id={step_id})"
        ctx = context or {}
        ctx["task_id"] = task_id
        ctx["step_id"] = step_id
        ctx["step_name"] = step_name
        super().__init__(msg, ErrorCode.TASK_STEP_FAILED, ctx, cause)


class TaskTimeoutError(TaskError):
    """任务超时错误"""
    
    def __init__(
        self,
        task_id: str,
        timeout_ms: int,
        message: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None,
    ):
        msg = message or f"Task timed out after {timeout_ms}ms"
        ctx = context or {}
        ctx["task_id"] = task_id
        ctx["timeout_ms"] = timeout_ms
        super().__init__(msg, ErrorCode.TASK_TIMEOUT, ctx, cause)


class TaskParameterError(TaskError):
    """任务参数缺失错误"""
    
    def __init__(
        self,
        task_id: str,
        parameter_name: str,
        message: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None,
    ):
        msg = message or f"Missing required parameter: {parameter_name}"
        ctx = context or {}
        ctx["task_id"] = task_id
        ctx["parameter_name"] = parameter_name
        super().__init__(msg, ErrorCode.TASK_PARAMETER_MISSING, ctx, cause)


# Session Errors
class SessionError(PlaywrightMCPError):
    """会话相关错误"""
    pass


class SessionNotFoundError(SessionError):
    """会话未找到错误"""
    
    def __init__(
        self,
        session_id: Optional[str] = None,
        session_name: Optional[str] = None,
        message: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None,
    ):
        identifier = session_id or session_name or "unknown"
        msg = message or f"Session not found: {identifier}"
        ctx = context or {}
        if session_id:
            ctx["session_id"] = session_id
        if session_name:
            ctx["session_name"] = session_name
        super().__init__(msg, ErrorCode.SESSION_NOT_FOUND, ctx, cause)


class SessionExpiredError(SessionError):
    """会话过期错误"""
    
    def __init__(
        self,
        session_id: str,
        expired_at: float,
        message: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None,
    ):
        msg = message or f"Session expired: {session_id}"
        ctx = context or {}
        ctx["session_id"] = session_id
        ctx["expired_at"] = expired_at
        super().__init__(msg, ErrorCode.SESSION_EXPIRED, ctx, cause)


class CookieInjectionError(SessionError):
    """Cookie 注入失败错误"""
    
    def __init__(
        self,
        session_id: str,
        message: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None,
    ):
        msg = message or f"Failed to inject cookies for session: {session_id}"
        ctx = context or {}
        ctx["session_id"] = session_id
        super().__init__(msg, ErrorCode.COOKIE_INJECTION_FAILED, ctx, cause)


# CAPTCHA Errors
class CaptchaError(PlaywrightMCPError):
    """验证码相关错误"""
    pass


class CaptchaDetectedError(CaptchaError):
    """检测到验证码错误"""
    
    def __init__(
        self,
        captcha_type: str,
        page_url: str,
        message: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None,
    ):
        msg = message or f"CAPTCHA detected: {captcha_type}"
        ctx = context or {}
        ctx["captcha_type"] = captcha_type
        ctx["page_url"] = page_url
        super().__init__(msg, ErrorCode.CAPTCHA_DETECTED, ctx, cause)


class CaptchaSolveError(CaptchaError):
    """验证码解决失败错误"""
    
    def __init__(
        self,
        captcha_type: str,
        provider: str,
        message: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None,
    ):
        msg = message or f"Failed to solve CAPTCHA using {provider}"
        ctx = context or {}
        ctx["captcha_type"] = captcha_type
        ctx["provider"] = provider
        super().__init__(msg, ErrorCode.CAPTCHA_SOLVE_FAILED, ctx, cause)


class CaptchaTimeoutError(CaptchaError):
    """验证码解决超时错误"""
    
    def __init__(
        self,
        captcha_type: str,
        timeout_seconds: int,
        message: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None,
    ):
        msg = message or f"CAPTCHA solving timed out after {timeout_seconds}s"
        ctx = context or {}
        ctx["captcha_type"] = captcha_type
        ctx["timeout_seconds"] = timeout_seconds
        super().__init__(msg, ErrorCode.CAPTCHA_TIMEOUT, ctx, cause)


# Network Errors
class NetworkError(PlaywrightMCPError):
    """网络相关错误"""
    pass


class NavigationError(NetworkError):
    """导航失败错误"""
    
    def __init__(
        self,
        url: str,
        message: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None,
    ):
        msg = message or f"Navigation failed: {url}"
        ctx = context or {}
        ctx["url"] = url
        super().__init__(msg, ErrorCode.NAVIGATION_FAILED, ctx, cause)


class RateLimitError(NetworkError):
    """速率限制错误"""
    
    def __init__(
        self,
        url: str,
        retry_after: Optional[int] = None,
        message: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None,
    ):
        msg = message or f"Rate limited: {url}"
        ctx = context or {}
        ctx["url"] = url
        if retry_after:
            ctx["retry_after"] = retry_after
        super().__init__(msg, ErrorCode.RATE_LIMITED, ctx, cause)


class ProxyError(NetworkError):
    """代理错误"""
    
    def __init__(
        self,
        proxy: str,
        message: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None,
    ):
        msg = message or f"Proxy error: {proxy}"
        ctx = context or {}
        ctx["proxy"] = proxy
        super().__init__(msg, ErrorCode.PROXY_ERROR, ctx, cause)


# LLM Errors
class LLMError(PlaywrightMCPError):
    """LLM 相关错误"""
    pass


class LLMGatewayError(LLMError):
    """LLM 网关错误"""
    
    def __init__(
        self,
        gateway_url: str,
        status_code: Optional[int] = None,
        message: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None,
    ):
        msg = message or f"LLM Gateway error: {gateway_url}"
        ctx = context or {}
        ctx["gateway_url"] = gateway_url
        if status_code:
            ctx["status_code"] = status_code
        super().__init__(msg, ErrorCode.LLM_GATEWAY_ERROR, ctx, cause)


class LLMResponseInvalidError(LLMError):
    """LLM 响应无效错误"""
    
    def __init__(
        self,
        message: Optional[str] = None,
        response: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None,
    ):
        msg = message or "Invalid LLM response"
        ctx = context or {}
        if response:
            ctx["response"] = response[:500]  # 截断过长响应
        super().__init__(msg, ErrorCode.LLM_RESPONSE_INVALID, ctx, cause)


# ============================================================================
# Error Log Entry
# ============================================================================

@dataclass
class ErrorLogEntry:
    """错误日志条目"""
    id: str
    task_id: Optional[str]
    step_id: Optional[str]
    error_type: str
    error_message: str
    stack_trace: Optional[str] = None
    screenshot_path: Optional[str] = None
    context: Dict[str, Any] = field(default_factory=dict)
    created_at: float = field(default_factory=time.time)
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "id": self.id,
            "task_id": self.task_id,
            "step_id": self.step_id,
            "error_type": self.error_type,
            "error_message": self.error_message,
            "stack_trace": self.stack_trace,
            "screenshot_path": self.screenshot_path,
            "context": self.context,
            "created_at": self.created_at,
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ErrorLogEntry":
        """从字典创建"""
        return cls(
            id=data["id"],
            task_id=data.get("task_id"),
            step_id=data.get("step_id"),
            error_type=data["error_type"],
            error_message=data["error_message"],
            stack_trace=data.get("stack_trace"),
            screenshot_path=data.get("screenshot_path"),
            context=data.get("context", {}),
            created_at=data.get("created_at", time.time()),
        )
    
    @classmethod
    def from_exception(
        cls,
        error: Exception,
        task_id: Optional[str] = None,
        step_id: Optional[str] = None,
        screenshot_path: Optional[str] = None,
    ) -> "ErrorLogEntry":
        """从异常创建日志条目"""
        context = {}
        if isinstance(error, PlaywrightMCPError):
            error_type = error.__class__.__name__
            error_message = error.message
            context = error.context
        else:
            error_type = error.__class__.__name__
            error_message = str(error)
        
        return cls(
            id=str(uuid.uuid4()),
            task_id=task_id,
            step_id=step_id,
            error_type=error_type,
            error_message=error_message,
            stack_trace=traceback.format_exc(),
            screenshot_path=screenshot_path,
            context=context,
        )


# ============================================================================
# Error Logger
# ============================================================================

class ErrorLogger:
    """
    错误日志记录器
    
    将错误记录到 SQLite 数据库，支持查询和统计。
    """
    
    def __init__(self, db_manager: Any):
        """
        初始化错误日志记录器
        
        Args:
            db_manager: DatabaseManager 实例
        """
        self.db = db_manager
    
    def log(self, entry: ErrorLogEntry) -> str:
        """
        记录错误日志
        
        Args:
            entry: 错误日志条目
            
        Returns:
            str: 日志 ID
        """
        sql = """
            INSERT INTO error_logs 
            (id, task_id, step_id, error_type, error_message, 
             stack_trace, screenshot_path, context, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        params = (
            entry.id,
            entry.task_id,
            entry.step_id,
            entry.error_type,
            entry.error_message,
            entry.stack_trace,
            entry.screenshot_path,
            json.dumps(entry.context, ensure_ascii=False),
            entry.created_at,
        )
        self.db.execute(sql, params)
        return entry.id
    
    def log_exception(
        self,
        error: Exception,
        task_id: Optional[str] = None,
        step_id: Optional[str] = None,
        screenshot_path: Optional[str] = None,
    ) -> str:
        """
        记录异常
        
        Args:
            error: 异常对象
            task_id: 任务 ID
            step_id: 步骤 ID
            screenshot_path: 截图路径
            
        Returns:
            str: 日志 ID
        """
        entry = ErrorLogEntry.from_exception(
            error, task_id, step_id, screenshot_path
        )
        return self.log(entry)
    
    def get_by_id(self, log_id: str) -> Optional[ErrorLogEntry]:
        """
        根据 ID 获取错误日志
        
        Args:
            log_id: 日志 ID
            
        Returns:
            Optional[ErrorLogEntry]: 错误日志条目
        """
        sql = "SELECT * FROM error_logs WHERE id = ?"
        row = self.db.fetch_one(sql, (log_id,))
        if row:
            return self._row_to_entry(row)
        return None
    
    def get_by_task(
        self,
        task_id: str,
        limit: int = 100,
    ) -> List[ErrorLogEntry]:
        """
        获取任务的错误日志
        
        Args:
            task_id: 任务 ID
            limit: 返回数量限制
            
        Returns:
            List[ErrorLogEntry]: 错误日志列表
        """
        sql = """
            SELECT * FROM error_logs 
            WHERE task_id = ? 
            ORDER BY created_at DESC 
            LIMIT ?
        """
        rows = self.db.fetch_all(sql, (task_id, limit))
        return [self._row_to_entry(row) for row in rows]
    
    def get_recent(
        self,
        limit: int = 100,
        error_type: Optional[str] = None,
    ) -> List[ErrorLogEntry]:
        """
        获取最近的错误日志
        
        Args:
            limit: 返回数量限制
            error_type: 错误类型过滤
            
        Returns:
            List[ErrorLogEntry]: 错误日志列表
        """
        if error_type:
            sql = """
                SELECT * FROM error_logs 
                WHERE error_type = ?
                ORDER BY created_at DESC 
                LIMIT ?
            """
            rows = self.db.fetch_all(sql, (error_type, limit))
        else:
            sql = """
                SELECT * FROM error_logs 
                ORDER BY created_at DESC 
                LIMIT ?
            """
            rows = self.db.fetch_all(sql, (limit,))
        return [self._row_to_entry(row) for row in rows]
    
    def get_statistics(
        self,
        since: Optional[float] = None,
    ) -> Dict[str, int]:
        """
        获取错误统计
        
        Args:
            since: 起始时间戳
            
        Returns:
            Dict[str, int]: 错误类型 -> 数量
        """
        if since:
            sql = """
                SELECT error_type, COUNT(*) as count 
                FROM error_logs 
                WHERE created_at >= ?
                GROUP BY error_type
            """
            rows = self.db.fetch_all(sql, (since,))
        else:
            sql = """
                SELECT error_type, COUNT(*) as count 
                FROM error_logs 
                GROUP BY error_type
            """
            rows = self.db.fetch_all(sql)
        return {row["error_type"]: row["count"] for row in rows}
    
    def delete_old(self, before: float) -> int:
        """
        删除旧的错误日志
        
        Args:
            before: 时间戳，删除此时间之前的日志
            
        Returns:
            int: 删除的记录数
        """
        sql = "DELETE FROM error_logs WHERE created_at < ?"
        with self.db.get_cursor() as cursor:
            cursor.execute(sql, (before,))
            return cursor.rowcount
    
    def _row_to_entry(self, row) -> ErrorLogEntry:
        """将数据库行转换为 ErrorLogEntry"""
        context = {}
        if row["context"]:
            try:
                context = json.loads(row["context"])
            except json.JSONDecodeError:
                pass
        
        return ErrorLogEntry(
            id=row["id"],
            task_id=row["task_id"],
            step_id=row["step_id"],
            error_type=row["error_type"],
            error_message=row["error_message"],
            stack_trace=row["stack_trace"],
            screenshot_path=row["screenshot_path"],
            context=context,
            created_at=row["created_at"],
        )


# ============================================================================
# Screenshot Capture
# ============================================================================

class ScreenshotCapture:
    """
    错误截图捕获器
    
    在发生错误时自动捕获页面截图用于调试。
    """
    
    def __init__(
        self,
        screenshot_dir: str = "./screenshots",
        max_screenshots: int = 1000,
    ):
        """
        初始化截图捕获器
        
        Args:
            screenshot_dir: 截图保存目录
            max_screenshots: 最大截图数量（超过后删除旧截图）
        """
        self.screenshot_dir = Path(screenshot_dir)
        self.max_screenshots = max_screenshots
        self._ensure_dir()
    
    def _ensure_dir(self) -> None:
        """确保截图目录存在"""
        self.screenshot_dir.mkdir(parents=True, exist_ok=True)
    
    async def capture(
        self,
        page: Any,
        prefix: str = "error",
        full_page: bool = True,
    ) -> Optional[str]:
        """
        捕获页面截图
        
        Args:
            page: Playwright Page 对象
            prefix: 文件名前缀
            full_page: 是否捕获整个页面
            
        Returns:
            Optional[str]: 截图文件路径，失败返回 None
        """
        try:
            timestamp = int(time.time() * 1000)
            filename = f"{prefix}_{timestamp}.png"
            filepath = self.screenshot_dir / filename
            
            await page.screenshot(path=str(filepath), full_page=full_page)
            
            # 清理旧截图
            self._cleanup_old_screenshots()
            
            return str(filepath)
        except Exception:
            return None
    
    async def capture_to_base64(
        self,
        page: Any,
        full_page: bool = True,
    ) -> Optional[str]:
        """
        捕获页面截图并返回 Base64 编码
        
        Args:
            page: Playwright Page 对象
            full_page: 是否捕获整个页面
            
        Returns:
            Optional[str]: Base64 编码的截图，失败返回 None
        """
        try:
            screenshot_bytes = await page.screenshot(full_page=full_page)
            return base64.b64encode(screenshot_bytes).decode("utf-8")
        except Exception:
            return None
    
    def _cleanup_old_screenshots(self) -> None:
        """清理旧截图"""
        screenshots = sorted(
            self.screenshot_dir.glob("*.png"),
            key=lambda p: p.stat().st_mtime,
        )
        
        if len(screenshots) > self.max_screenshots:
            for screenshot in screenshots[:-self.max_screenshots]:
                try:
                    screenshot.unlink()
                except Exception:
                    pass
    
    def get_screenshot_count(self) -> int:
        """获取截图数量"""
        return len(list(self.screenshot_dir.glob("*.png")))
    
    def clear_all(self) -> int:
        """
        清除所有截图
        
        Returns:
            int: 删除的截图数量
        """
        count = 0
        for screenshot in self.screenshot_dir.glob("*.png"):
            try:
                screenshot.unlink()
                count += 1
            except Exception:
                pass
        return count


# ============================================================================
# Recovery Strategy
# ============================================================================

class RecoveryAction(Enum):
    """恢复动作类型"""
    RETRY = "retry"                    # 重试操作
    RETRY_WITH_BACKOFF = "retry_with_backoff"  # 指数退避重试
    RESTART_BROWSER = "restart_browser"  # 重启浏览器
    RESTORE_SESSION = "restore_session"  # 恢复会话
    NLP_RECONVERT = "nlp_reconvert"    # 重新转换选择器
    DELEGATE_CAPTCHA = "delegate_captcha"  # 委托验证码处理
    PAUSE_AND_RETRY = "pause_and_retry"  # 暂停后重试
    SKIP = "skip"                      # 跳过
    ABORT = "abort"                    # 中止


@dataclass
class RecoveryStrategy:
    """恢复策略"""
    action: RecoveryAction
    max_retries: int = 3
    initial_delay_ms: int = 1000
    max_delay_ms: int = 30000
    backoff_factor: float = 2.0
    pause_duration_ms: int = 5000
    
    def calculate_delay(self, attempt: int) -> int:
        """
        计算重试延迟（指数退避）
        
        Args:
            attempt: 当前尝试次数（从 0 开始）
            
        Returns:
            int: 延迟毫秒数
        """
        if self.action != RecoveryAction.RETRY_WITH_BACKOFF:
            return self.initial_delay_ms
        
        delay = self.initial_delay_ms * (self.backoff_factor ** attempt)
        return min(int(delay), self.max_delay_ms)


# 默认恢复策略映射
DEFAULT_RECOVERY_STRATEGIES: Dict[ErrorCode, RecoveryStrategy] = {
    # Browser errors
    ErrorCode.BROWSER_CRASH: RecoveryStrategy(
        action=RecoveryAction.RESTART_BROWSER,
        max_retries=3,
    ),
    ErrorCode.BROWSER_TIMEOUT: RecoveryStrategy(
        action=RecoveryAction.RETRY_WITH_BACKOFF,
        max_retries=3,
        initial_delay_ms=2000,
    ),
    ErrorCode.BROWSER_NOT_AVAILABLE: RecoveryStrategy(
        action=RecoveryAction.RETRY_WITH_BACKOFF,
        max_retries=5,
        initial_delay_ms=1000,
    ),
    
    # Element errors
    ErrorCode.ELEMENT_NOT_FOUND: RecoveryStrategy(
        action=RecoveryAction.RETRY_WITH_BACKOFF,
        max_retries=3,
        initial_delay_ms=500,
    ),
    ErrorCode.ELEMENT_NOT_VISIBLE: RecoveryStrategy(
        action=RecoveryAction.RETRY_WITH_BACKOFF,
        max_retries=3,
        initial_delay_ms=500,
    ),
    ErrorCode.ELEMENT_NOT_INTERACTABLE: RecoveryStrategy(
        action=RecoveryAction.RETRY_WITH_BACKOFF,
        max_retries=3,
        initial_delay_ms=500,
    ),
    
    # Selector errors
    ErrorCode.SELECTOR_INVALID: RecoveryStrategy(
        action=RecoveryAction.NLP_RECONVERT,
        max_retries=2,
    ),
    ErrorCode.SELECTOR_AMBIGUOUS: RecoveryStrategy(
        action=RecoveryAction.NLP_RECONVERT,
        max_retries=2,
    ),
    ErrorCode.NLP_CONVERSION_FAILED: RecoveryStrategy(
        action=RecoveryAction.RETRY_WITH_BACKOFF,
        max_retries=2,
        initial_delay_ms=1000,
    ),
    
    # Task errors
    ErrorCode.TASK_NOT_FOUND: RecoveryStrategy(
        action=RecoveryAction.ABORT,
    ),
    ErrorCode.TASK_STEP_FAILED: RecoveryStrategy(
        action=RecoveryAction.RETRY,
        max_retries=3,
        initial_delay_ms=1000,
    ),
    ErrorCode.TASK_TIMEOUT: RecoveryStrategy(
        action=RecoveryAction.RETRY_WITH_BACKOFF,
        max_retries=2,
        initial_delay_ms=2000,
    ),
    ErrorCode.TASK_PARAMETER_MISSING: RecoveryStrategy(
        action=RecoveryAction.ABORT,
    ),
    
    # Session errors
    ErrorCode.SESSION_NOT_FOUND: RecoveryStrategy(
        action=RecoveryAction.ABORT,
    ),
    ErrorCode.SESSION_EXPIRED: RecoveryStrategy(
        action=RecoveryAction.RESTORE_SESSION,
        max_retries=1,
    ),
    ErrorCode.COOKIE_INJECTION_FAILED: RecoveryStrategy(
        action=RecoveryAction.RETRY,
        max_retries=2,
    ),
    
    # CAPTCHA errors
    ErrorCode.CAPTCHA_DETECTED: RecoveryStrategy(
        action=RecoveryAction.DELEGATE_CAPTCHA,
        max_retries=3,
    ),
    ErrorCode.CAPTCHA_SOLVE_FAILED: RecoveryStrategy(
        action=RecoveryAction.RETRY,
        max_retries=2,
    ),
    ErrorCode.CAPTCHA_TIMEOUT: RecoveryStrategy(
        action=RecoveryAction.RETRY,
        max_retries=2,
    ),
    
    # Network errors
    ErrorCode.NAVIGATION_FAILED: RecoveryStrategy(
        action=RecoveryAction.RETRY_WITH_BACKOFF,
        max_retries=3,
        initial_delay_ms=1000,
    ),
    ErrorCode.RATE_LIMITED: RecoveryStrategy(
        action=RecoveryAction.PAUSE_AND_RETRY,
        max_retries=3,
        pause_duration_ms=10000,
    ),
    ErrorCode.PROXY_ERROR: RecoveryStrategy(
        action=RecoveryAction.RETRY_WITH_BACKOFF,
        max_retries=3,
        initial_delay_ms=2000,
    ),
    
    # LLM errors
    ErrorCode.LLM_GATEWAY_ERROR: RecoveryStrategy(
        action=RecoveryAction.RETRY_WITH_BACKOFF,
        max_retries=3,
        initial_delay_ms=1000,
    ),
    ErrorCode.LLM_RESPONSE_INVALID: RecoveryStrategy(
        action=RecoveryAction.RETRY,
        max_retries=2,
    ),
}


class RecoveryManager:
    """
    错误恢复管理器
    
    根据错误类型选择恢复策略并执行恢复操作。
    """
    
    def __init__(
        self,
        strategies: Optional[Dict[ErrorCode, RecoveryStrategy]] = None,
    ):
        """
        初始化恢复管理器
        
        Args:
            strategies: 自定义恢复策略映射
        """
        self.strategies = strategies or DEFAULT_RECOVERY_STRATEGIES.copy()
        self._attempt_counts: Dict[str, int] = {}
    
    def get_strategy(self, error: PlaywrightMCPError) -> RecoveryStrategy:
        """
        获取错误的恢复策略
        
        Args:
            error: 异常对象
            
        Returns:
            RecoveryStrategy: 恢复策略
        """
        return self.strategies.get(
            error.error_code,
            RecoveryStrategy(action=RecoveryAction.ABORT),
        )
    
    def should_retry(
        self,
        error: PlaywrightMCPError,
        context_key: str,
    ) -> bool:
        """
        判断是否应该重试
        
        Args:
            error: 异常对象
            context_key: 上下文键（用于跟踪重试次数）
            
        Returns:
            bool: 是否应该重试
        """
        strategy = self.get_strategy(error)
        
        if strategy.action == RecoveryAction.ABORT:
            return False
        
        attempt = self._attempt_counts.get(context_key, 0)
        return attempt < strategy.max_retries
    
    def get_retry_delay(
        self,
        error: PlaywrightMCPError,
        context_key: str,
    ) -> int:
        """
        获取重试延迟
        
        Args:
            error: 异常对象
            context_key: 上下文键
            
        Returns:
            int: 延迟毫秒数
        """
        strategy = self.get_strategy(error)
        attempt = self._attempt_counts.get(context_key, 0)
        return strategy.calculate_delay(attempt)
    
    def record_attempt(self, context_key: str) -> int:
        """
        记录重试尝试
        
        Args:
            context_key: 上下文键
            
        Returns:
            int: 当前尝试次数
        """
        self._attempt_counts[context_key] = self._attempt_counts.get(context_key, 0) + 1
        return self._attempt_counts[context_key]
    
    def reset_attempts(self, context_key: str) -> None:
        """
        重置重试计数
        
        Args:
            context_key: 上下文键
        """
        self._attempt_counts.pop(context_key, None)
    
    def clear_all_attempts(self) -> None:
        """清除所有重试计数"""
        self._attempt_counts.clear()
    
    def set_strategy(
        self,
        error_code: ErrorCode,
        strategy: RecoveryStrategy,
    ) -> None:
        """
        设置自定义恢复策略
        
        Args:
            error_code: 错误代码
            strategy: 恢复策略
        """
        self.strategies[error_code] = strategy


# ============================================================================
# Error Handler
# ============================================================================

T = TypeVar("T")


class ErrorHandler:
    """
    统一错误处理器
    
    整合错误日志记录、截图捕获和恢复策略。
    """
    
    def __init__(
        self,
        error_logger: Optional[ErrorLogger] = None,
        screenshot_capture: Optional[ScreenshotCapture] = None,
        recovery_manager: Optional[RecoveryManager] = None,
    ):
        """
        初始化错误处理器
        
        Args:
            error_logger: 错误日志记录器
            screenshot_capture: 截图捕获器
            recovery_manager: 恢复管理器
        """
        self.error_logger = error_logger
        self.screenshot_capture = screenshot_capture
        self.recovery_manager = recovery_manager or RecoveryManager()
    
    async def handle(
        self,
        error: Exception,
        page: Optional[Any] = None,
        task_id: Optional[str] = None,
        step_id: Optional[str] = None,
        capture_screenshot: bool = True,
    ) -> ErrorLogEntry:
        """
        处理错误
        
        Args:
            error: 异常对象
            page: Playwright Page 对象（用于截图）
            task_id: 任务 ID
            step_id: 步骤 ID
            capture_screenshot: 是否捕获截图
            
        Returns:
            ErrorLogEntry: 错误日志条目
        """
        screenshot_path = None
        
        # 捕获截图
        if capture_screenshot and page and self.screenshot_capture:
            screenshot_path = await self.screenshot_capture.capture(page)
        
        # 创建日志条目
        entry = ErrorLogEntry.from_exception(
            error, task_id, step_id, screenshot_path
        )
        
        # 记录日志
        if self.error_logger:
            self.error_logger.log(entry)
        
        return entry
    
    async def handle_with_retry(
        self,
        operation: Callable[[], T],
        context_key: str,
        page: Optional[Any] = None,
        task_id: Optional[str] = None,
        step_id: Optional[str] = None,
        on_retry: Optional[Callable[[Exception, int], None]] = None,
    ) -> T:
        """
        带重试的错误处理
        
        Args:
            operation: 要执行的操作（可以是同步或异步）
            context_key: 上下文键（用于跟踪重试）
            page: Playwright Page 对象
            task_id: 任务 ID
            step_id: 步骤 ID
            on_retry: 重试回调函数
            
        Returns:
            T: 操作结果
            
        Raises:
            Exception: 超过最大重试次数后抛出原始异常
        """
        while True:
            try:
                # 检查是否是协程函数
                result = operation()
                if asyncio.iscoroutine(result):
                    return await result
                return result
            except Exception as e:
                # 转换为 PlaywrightMCPError
                if not isinstance(e, PlaywrightMCPError):
                    e = self._convert_exception(e)
                
                # 检查是否应该重试
                if not self.recovery_manager.should_retry(e, context_key):
                    await self.handle(e, page, task_id, step_id)
                    raise e
                
                # 记录尝试
                attempt = self.recovery_manager.record_attempt(context_key)
                
                # 获取延迟
                delay_ms = self.recovery_manager.get_retry_delay(e, context_key)
                
                # 回调
                if on_retry:
                    on_retry(e, attempt)
                
                # 等待
                await asyncio.sleep(delay_ms / 1000)
    
    def _convert_exception(self, error: Exception) -> PlaywrightMCPError:
        """
        将普通异常转换为 PlaywrightMCPError
        
        Args:
            error: 原始异常
            
        Returns:
            PlaywrightMCPError: 转换后的异常
        """
        error_str = str(error).lower()
        
        # 根据错误消息推断错误类型
        if "timeout" in error_str:
            return BrowserTimeoutError(str(error), cause=error)
        elif "not found" in error_str or "no element" in error_str:
            return ElementNotFoundError("unknown", str(error), cause=error)
        elif "not visible" in error_str:
            return ElementNotVisibleError("unknown", str(error), cause=error)
        elif "navigation" in error_str:
            return NavigationError("unknown", str(error), cause=error)
        elif "rate limit" in error_str or "429" in error_str:
            return RateLimitError("unknown", message=str(error), cause=error)
        else:
            # 默认为浏览器错误
            return BrowserError(
                str(error),
                ErrorCode.BROWSER_CRASH,
                cause=error,
            )


# ============================================================================
# Utility Functions
# ============================================================================

def create_error_handler(
    db_manager: Optional[Any] = None,
    screenshot_dir: str = "./screenshots",
    custom_strategies: Optional[Dict[ErrorCode, RecoveryStrategy]] = None,
) -> ErrorHandler:
    """
    创建错误处理器的工厂函数
    
    Args:
        db_manager: DatabaseManager 实例
        screenshot_dir: 截图保存目录
        custom_strategies: 自定义恢复策略
        
    Returns:
        ErrorHandler: 错误处理器实例
    """
    error_logger = ErrorLogger(db_manager) if db_manager else None
    screenshot_capture = ScreenshotCapture(screenshot_dir)
    recovery_manager = RecoveryManager(custom_strategies)
    
    return ErrorHandler(
        error_logger=error_logger,
        screenshot_capture=screenshot_capture,
        recovery_manager=recovery_manager,
    )


def get_error_code_description(error_code: ErrorCode) -> str:
    """
    获取错误代码的描述
    
    Args:
        error_code: 错误代码
        
    Returns:
        str: 错误描述
    """
    descriptions = {
        ErrorCode.BROWSER_CRASH: "Browser crashed unexpectedly",
        ErrorCode.BROWSER_TIMEOUT: "Browser operation timed out",
        ErrorCode.BROWSER_NOT_AVAILABLE: "No browser instance available",
        ErrorCode.ELEMENT_NOT_FOUND: "Element not found on page",
        ErrorCode.ELEMENT_NOT_VISIBLE: "Element exists but not visible",
        ErrorCode.ELEMENT_NOT_INTERACTABLE: "Element cannot be interacted with",
        ErrorCode.SELECTOR_INVALID: "Invalid CSS/XPath selector",
        ErrorCode.SELECTOR_AMBIGUOUS: "Selector matches multiple elements",
        ErrorCode.NLP_CONVERSION_FAILED: "Failed to convert NLP to selector",
        ErrorCode.TASK_NOT_FOUND: "Task not found in database",
        ErrorCode.TASK_STEP_FAILED: "Task step execution failed",
        ErrorCode.TASK_TIMEOUT: "Task execution timed out",
        ErrorCode.TASK_PARAMETER_MISSING: "Required task parameter missing",
        ErrorCode.SESSION_NOT_FOUND: "Session not found in database",
        ErrorCode.SESSION_EXPIRED: "Session has expired",
        ErrorCode.COOKIE_INJECTION_FAILED: "Failed to inject cookies",
        ErrorCode.CAPTCHA_DETECTED: "CAPTCHA challenge detected",
        ErrorCode.CAPTCHA_SOLVE_FAILED: "Failed to solve CAPTCHA",
        ErrorCode.CAPTCHA_TIMEOUT: "CAPTCHA solving timed out",
        ErrorCode.NAVIGATION_FAILED: "Page navigation failed",
        ErrorCode.RATE_LIMITED: "Request rate limited",
        ErrorCode.PROXY_ERROR: "Proxy connection error",
        ErrorCode.LLM_GATEWAY_ERROR: "LLM Gateway request failed",
        ErrorCode.LLM_RESPONSE_INVALID: "Invalid LLM response format",
    }
    return descriptions.get(error_code, "Unknown error")
