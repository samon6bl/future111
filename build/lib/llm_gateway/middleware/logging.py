"""
LiteLLM Gateway 日志中间件

记录所有请求的日志，支持可配置的日志级别。
"""

from __future__ import annotations

import logging
import time
import uuid
from typing import Callable, List, Optional

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from llm_gateway.models import APIKeyInfo


# 默认日志格式
DEFAULT_LOG_FORMAT = (
    "%(asctime)s - %(name)s - %(levelname)s - "
    "[%(request_id)s] %(method)s %(path)s - %(status_code)s - %(duration_ms).2fms"
)


class RequestContextFilter(logging.Filter):
    """请求上下文日志过滤器
    
    向日志记录添加请求上下文信息。
    """
    
    def __init__(self):
        super().__init__()
        self.request_id = "-"
        self.method = "-"
        self.path = "-"
        self.status_code = 0
        self.duration_ms = 0.0
    
    def filter(self, record):
        record.request_id = self.request_id
        record.method = self.method
        record.path = self.path
        record.status_code = self.status_code
        record.duration_ms = self.duration_ms
        return True


class LoggingMiddleware(BaseHTTPMiddleware):
    """请求日志中间件
    
    记录所有 HTTP 请求的详细信息，包括：
    - 请求方法和路径
    - 响应状态码
    - 请求处理时间
    - API 密钥信息（如果已认证）
    - 请求 ID（用于追踪）
    
    Attributes:
        logger: 日志记录器
        log_level: 日志级别
        exclude_paths: 不记录日志的路径列表
        log_request_body: 是否记录请求体
        log_response_body: 是否记录响应体
    """
    
    def __init__(
        self,
        app,
        logger_name: str = "llm_gateway.requests",
        log_level: str = "INFO",
        exclude_paths: Optional[List[str]] = None,
        log_request_body: bool = False,
        log_response_body: bool = False,
    ):
        """初始化日志中间件
        
        Args:
            app: ASGI 应用
            logger_name: 日志记录器名称
            log_level: 日志级别（DEBUG, INFO, WARNING, ERROR）
            exclude_paths: 不记录日志的路径列表
            log_request_body: 是否记录请求体（敏感信息，默认关闭）
            log_response_body: 是否记录响应体（敏感信息，默认关闭）
        """
        super().__init__(app)
        self.logger = logging.getLogger(logger_name)
        self.log_level = getattr(logging, log_level.upper(), logging.INFO)
        self.exclude_paths = exclude_paths or ["/health", "/metrics"]
        self.log_request_body = log_request_body
        self.log_response_body = log_response_body
        
        # 设置日志级别
        if not self.logger.handlers:
            handler = logging.StreamHandler()
            handler.setFormatter(logging.Formatter(
                "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
            ))
            self.logger.addHandler(handler)
        self.logger.setLevel(self.log_level)
    
    def _is_excluded_path(self, path: str) -> bool:
        """检查路径是否在排除列表中
        
        Args:
            path: 请求路径
            
        Returns:
            是否排除日志记录
        """
        for excluded in self.exclude_paths:
            if path == excluded or path.startswith(excluded + "/"):
                return True
        return False
    
    def _generate_request_id(self) -> str:
        """生成请求 ID
        
        Returns:
            唯一请求 ID
        """
        return str(uuid.uuid4())[:8]
    
    def _get_client_ip(self, request: Request) -> str:
        """获取客户端 IP 地址
        
        支持代理转发的 X-Forwarded-For 头。
        
        Args:
            request: HTTP 请求
            
        Returns:
            客户端 IP 地址
        """
        # 检查代理转发头
        forwarded_for = request.headers.get("X-Forwarded-For")
        if forwarded_for:
            # 取第一个 IP（原始客户端）
            return forwarded_for.split(",")[0].strip()
        
        # 检查 X-Real-IP 头
        real_ip = request.headers.get("X-Real-IP")
        if real_ip:
            return real_ip
        
        # 使用直接连接的客户端 IP
        if request.client:
            return request.client.host
        
        return "unknown"
    
    def _mask_api_key(self, api_key: Optional[str]) -> str:
        """遮蔽 API 密钥
        
        Args:
            api_key: API 密钥
            
        Returns:
            遮蔽后的密钥（只显示前缀和最后 4 位）
        """
        if not api_key:
            return "-"
        if len(api_key) <= 8:
            return "***"
        return f"{api_key[:7]}...{api_key[-4:]}"
    
    async def dispatch(
        self,
        request: Request,
        call_next: Callable,
    ) -> Response:
        """处理请求
        
        Args:
            request: HTTP 请求
            call_next: 下一个中间件/处理器
            
        Returns:
            HTTP 响应
        """
        # 检查是否排除日志记录
        if self._is_excluded_path(request.url.path):
            return await call_next(request)
        
        # 生成请求 ID
        request_id = self._generate_request_id()
        
        # 存储请求 ID 到 request.state
        request.state.request_id = request_id
        
        # 记录请求开始时间
        start_time = time.time()
        
        # 获取请求信息
        method = request.method
        path = request.url.path
        query_string = str(request.url.query) if request.url.query else ""
        client_ip = self._get_client_ip(request)
        user_agent = request.headers.get("User-Agent", "-")
        
        # 记录请求开始
        self.logger.log(
            self.log_level,
            f"[{request_id}] --> {method} {path}"
            + (f"?{query_string}" if query_string else "")
            + f" from {client_ip}"
        )
        
        # 如果需要记录请求体
        if self.log_request_body and self.logger.isEnabledFor(logging.DEBUG):
            try:
                body = await request.body()
                if body:
                    # 限制日志长度
                    body_str = body.decode("utf-8", errors="replace")[:1000]
                    self.logger.debug(f"[{request_id}] Request body: {body_str}")
            except Exception as e:
                self.logger.debug(f"[{request_id}] Failed to read request body: {e}")
        
        # 处理请求
        try:
            response = await call_next(request)
        except Exception as e:
            # 记录异常
            duration_ms = (time.time() - start_time) * 1000
            self.logger.error(
                f"[{request_id}] <-- {method} {path} - 500 - {duration_ms:.2f}ms - Error: {e}"
            )
            raise
        
        # 计算处理时间
        duration_ms = (time.time() - start_time) * 1000
        
        # 获取 API 密钥信息（如果已认证）
        key_info: Optional[APIKeyInfo] = getattr(request.state, "api_key_info", None)
        key_id = key_info.key_id if key_info else "-"
        
        # 记录响应
        log_message = (
            f"[{request_id}] <-- {method} {path} - {response.status_code} - "
            f"{duration_ms:.2f}ms - key:{key_id}"
        )
        
        # 根据状态码选择日志级别
        if response.status_code >= 500:
            self.logger.error(log_message)
        elif response.status_code >= 400:
            self.logger.warning(log_message)
        else:
            self.logger.log(self.log_level, log_message)
        
        # 添加请求 ID 到响应头
        response.headers["X-Request-ID"] = request_id
        
        return response


def setup_logging(
    log_level: str = "INFO",
    log_format: Optional[str] = None,
) -> None:
    """配置全局日志
    
    Args:
        log_level: 日志级别
        log_format: 日志格式
    """
    level = getattr(logging, log_level.upper(), logging.INFO)
    
    if log_format is None:
        log_format = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    
    logging.basicConfig(
        level=level,
        format=log_format,
    )
    
    # 设置第三方库的日志级别
    logging.getLogger("uvicorn").setLevel(level)
    logging.getLogger("uvicorn.access").setLevel(level)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
