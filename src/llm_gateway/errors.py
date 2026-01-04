"""
LiteLLM Gateway 统一错误处理

提供自定义异常类和错误响应格式化，支持 OpenAI 和 Anthropic 格式。

Requirements:
- 4.2: API 密钥无效或缺失时返回 401 Unauthorized
- 5.1: 超过速率限制时返回 429 Too Many Requests
- 9.6: 代理连接失败时返回适当的错误消息
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Dict, Optional, Union

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel


# =============================================================================
# 错误类型枚举
# =============================================================================

class OpenAIErrorType(str, Enum):
    """OpenAI 错误类型"""
    INVALID_REQUEST_ERROR = "invalid_request_error"
    AUTHENTICATION_ERROR = "authentication_error"
    PERMISSION_ERROR = "permission_error"
    NOT_FOUND_ERROR = "not_found_error"
    RATE_LIMIT_ERROR = "rate_limit_error"
    SERVER_ERROR = "server_error"
    BACKEND_ERROR = "backend_error"
    PROXY_ERROR = "proxy_error"
    TIMEOUT_ERROR = "timeout_error"


class AnthropicErrorType(str, Enum):
    """Anthropic 错误类型"""
    INVALID_REQUEST_ERROR = "invalid_request_error"
    AUTHENTICATION_ERROR = "authentication_error"
    PERMISSION_ERROR = "permission_error"
    NOT_FOUND_ERROR = "not_found_error"
    RATE_LIMIT_ERROR = "rate_limit_error"
    API_ERROR = "api_error"
    OVERLOADED_ERROR = "overloaded_error"


class ErrorCode(str, Enum):
    """错误代码"""
    # 认证相关
    MISSING_API_KEY = "missing_api_key"
    INVALID_API_KEY = "invalid_api_key"
    EXPIRED_API_KEY = "expired_api_key"
    DISABLED_API_KEY = "disabled_api_key"
    AUTHENTICATION_REQUIRED = "authentication_required"
    
    # 权限相关
    INSUFFICIENT_PERMISSIONS = "insufficient_permissions"
    
    # 请求相关
    INVALID_REQUEST = "invalid_request"
    INVALID_MODEL = "invalid_model"
    MODEL_NOT_FOUND = "model_not_found"
    INVALID_PARAMETER = "invalid_parameter"
    
    # 速率限制
    RATE_LIMIT_EXCEEDED = "rate_limit_exceeded"
    TOKEN_LIMIT_EXCEEDED = "token_limit_exceeded"
    
    # 后端相关
    BACKEND_ERROR = "backend_error"
    BACKEND_UNAVAILABLE = "backend_unavailable"
    BACKEND_TIMEOUT = "backend_timeout"
    ALL_BACKENDS_FAILED = "all_backends_failed"
    
    # 代理相关
    PROXY_CONNECTION_FAILED = "proxy_connection_failed"
    PROXY_AUTHENTICATION_FAILED = "proxy_authentication_failed"
    PROXY_TIMEOUT = "proxy_timeout"
    
    # 服务器相关
    INTERNAL_ERROR = "internal_error"
    SERVICE_UNAVAILABLE = "service_unavailable"


# =============================================================================
# 自定义异常类
# =============================================================================

class GatewayError(Exception):
    """网关错误基类
    
    所有网关相关错误的基类，提供统一的错误信息格式。
    
    Attributes:
        message: 错误消息
        error_code: 错误代码
        status_code: HTTP 状态码
        details: 额外的错误详情
    """
    
    def __init__(
        self,
        message: str,
        error_code: ErrorCode = ErrorCode.INTERNAL_ERROR,
        status_code: int = 500,
        details: Optional[Dict[str, Any]] = None,
    ):
        self.message = message
        self.error_code = error_code
        self.status_code = status_code
        self.details = details or {}
        super().__init__(message)


class AuthenticationError(GatewayError):
    """认证错误
    
    当 API 密钥无效、缺失或已禁用时抛出。
    Validates: Requirements 4.2
    """
    
    def __init__(
        self,
        message: str = "Authentication required",
        error_code: ErrorCode = ErrorCode.AUTHENTICATION_REQUIRED,
        details: Optional[Dict[str, Any]] = None,
    ):
        super().__init__(
            message=message,
            error_code=error_code,
            status_code=401,
            details=details,
        )


class InvalidAPIKeyError(AuthenticationError):
    """无效 API 密钥错误"""
    
    def __init__(self, message: str = "Invalid API key"):
        super().__init__(
            message=message,
            error_code=ErrorCode.INVALID_API_KEY,
        )


class MissingAPIKeyError(AuthenticationError):
    """缺失 API 密钥错误"""
    
    def __init__(self, message: str = "API key is required"):
        super().__init__(
            message=message,
            error_code=ErrorCode.MISSING_API_KEY,
        )


class DisabledAPIKeyError(AuthenticationError):
    """已禁用 API 密钥错误"""
    
    def __init__(self, message: str = "API key has been disabled"):
        super().__init__(
            message=message,
            error_code=ErrorCode.DISABLED_API_KEY,
        )


class PermissionError(GatewayError):
    """权限错误"""
    
    def __init__(
        self,
        message: str = "Insufficient permissions",
        details: Optional[Dict[str, Any]] = None,
    ):
        super().__init__(
            message=message,
            error_code=ErrorCode.INSUFFICIENT_PERMISSIONS,
            status_code=403,
            details=details,
        )


class RateLimitError(GatewayError):
    """速率限制错误
    
    当请求超过配置的速率限制时抛出。
    Validates: Requirements 5.1
    """
    
    def __init__(
        self,
        message: str = "Rate limit exceeded",
        error_code: ErrorCode = ErrorCode.RATE_LIMIT_EXCEEDED,
        retry_after: Optional[int] = None,
        details: Optional[Dict[str, Any]] = None,
    ):
        self.retry_after = retry_after
        super().__init__(
            message=message,
            error_code=error_code,
            status_code=429,
            details=details,
        )


class TokenLimitError(RateLimitError):
    """Token 限制错误"""
    
    def __init__(
        self,
        message: str = "Token limit exceeded",
        retry_after: Optional[int] = None,
    ):
        super().__init__(
            message=message,
            error_code=ErrorCode.TOKEN_LIMIT_EXCEEDED,
            retry_after=retry_after,
        )


class InvalidRequestError(GatewayError):
    """无效请求错误"""
    
    def __init__(
        self,
        message: str,
        param: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
    ):
        self.param = param
        super().__init__(
            message=message,
            error_code=ErrorCode.INVALID_REQUEST,
            status_code=400,
            details=details,
        )


class ModelNotFoundError(GatewayError):
    """模型未找到错误"""
    
    def __init__(self, model: str):
        self.model = model
        super().__init__(
            message=f"Model '{model}' not found",
            error_code=ErrorCode.MODEL_NOT_FOUND,
            status_code=404,
            details={"model": model},
        )


class BackendError(GatewayError):
    """后端错误
    
    当后端 LLM 服务调用失败时抛出。
    """
    
    def __init__(
        self,
        backend_name: str,
        message: str,
        status_code: int = 502,
        original_error: Optional[Exception] = None,
    ):
        self.backend_name = backend_name
        self.original_error = original_error
        super().__init__(
            message=f"Backend '{backend_name}' error: {message}",
            error_code=ErrorCode.BACKEND_ERROR,
            status_code=status_code,
            details={"backend": backend_name},
        )


class BackendUnavailableError(BackendError):
    """后端不可用错误"""
    
    def __init__(self, backend_name: str):
        super().__init__(
            backend_name=backend_name,
            message="Backend is unavailable",
            status_code=503,
        )
        self.error_code = ErrorCode.BACKEND_UNAVAILABLE


class AllBackendsFailedError(GatewayError):
    """所有后端失败错误"""
    
    def __init__(
        self,
        model: str,
        failed_backends: Optional[list] = None,
    ):
        self.model = model
        self.failed_backends = failed_backends or []
        super().__init__(
            message=f"All backends failed for model '{model}'",
            error_code=ErrorCode.ALL_BACKENDS_FAILED,
            status_code=503,
            details={
                "model": model,
                "failed_backends": self.failed_backends,
            },
        )


class ProxyError(GatewayError):
    """代理错误基类
    
    当代理连接或通信失败时抛出。
    Validates: Requirements 9.6
    """
    
    def __init__(
        self,
        message: str,
        proxy_url: Optional[str] = None,
        error_code: ErrorCode = ErrorCode.PROXY_CONNECTION_FAILED,
        original_error: Optional[Exception] = None,
    ):
        self.proxy_url = proxy_url
        self.original_error = original_error
        super().__init__(
            message=message,
            error_code=error_code,
            status_code=502,
            details={"proxy_url": proxy_url} if proxy_url else {},
        )


class ProxyConnectionError(ProxyError):
    """代理连接失败错误
    
    Validates: Requirements 9.6
    """
    
    def __init__(
        self,
        proxy_url: str,
        original_error: Optional[Exception] = None,
    ):
        message = f"Failed to connect through proxy: {proxy_url}"
        if original_error:
            message = f"{message} - {str(original_error)}"
        super().__init__(
            message=message,
            proxy_url=proxy_url,
            error_code=ErrorCode.PROXY_CONNECTION_FAILED,
            original_error=original_error,
        )


class ProxyAuthenticationError(ProxyError):
    """代理认证失败错误"""
    
    def __init__(self, proxy_url: str):
        super().__init__(
            message=f"Proxy authentication failed: {proxy_url}",
            proxy_url=proxy_url,
            error_code=ErrorCode.PROXY_AUTHENTICATION_FAILED,
        )


class ProxyTimeoutError(ProxyError):
    """代理超时错误"""
    
    def __init__(self, proxy_url: str, timeout: float):
        super().__init__(
            message=f"Proxy connection timed out after {timeout}s: {proxy_url}",
            proxy_url=proxy_url,
            error_code=ErrorCode.PROXY_TIMEOUT,
        )


class TimeoutError(GatewayError):
    """超时错误"""
    
    def __init__(
        self,
        message: str = "Request timed out",
        timeout: Optional[float] = None,
    ):
        self.timeout = timeout
        super().__init__(
            message=message,
            error_code=ErrorCode.BACKEND_TIMEOUT,
            status_code=504,
            details={"timeout": timeout} if timeout else {},
        )


# =============================================================================
# 错误响应格式化
# =============================================================================

class ErrorResponseFormatter:
    """错误响应格式化器
    
    将异常转换为 OpenAI 或 Anthropic 格式的错误响应。
    """
    
    @staticmethod
    def to_openai_format(
        error: Union[GatewayError, Exception],
        param: Optional[str] = None,
    ) -> Dict[str, Any]:
        """转换为 OpenAI 格式错误响应
        
        Args:
            error: 异常对象
            param: 相关参数名（可选）
            
        Returns:
            OpenAI 格式的错误响应字典
        """
        if isinstance(error, GatewayError):
            error_type = ErrorResponseFormatter._get_openai_error_type(error)
            return {
                "error": {
                    "message": error.message,
                    "type": error_type.value,
                    "param": param,
                    "code": error.error_code.value,
                }
            }
        else:
            return {
                "error": {
                    "message": str(error),
                    "type": OpenAIErrorType.SERVER_ERROR.value,
                    "param": None,
                    "code": ErrorCode.INTERNAL_ERROR.value,
                }
            }
    
    @staticmethod
    def to_anthropic_format(
        error: Union[GatewayError, Exception],
    ) -> Dict[str, Any]:
        """转换为 Anthropic 格式错误响应
        
        Args:
            error: 异常对象
            
        Returns:
            Anthropic 格式的错误响应字典
        """
        if isinstance(error, GatewayError):
            error_type = ErrorResponseFormatter._get_anthropic_error_type(error)
            return {
                "type": "error",
                "error": {
                    "type": error_type.value,
                    "message": error.message,
                }
            }
        else:
            return {
                "type": "error",
                "error": {
                    "type": AnthropicErrorType.API_ERROR.value,
                    "message": str(error),
                }
            }
    
    @staticmethod
    def _get_openai_error_type(error: GatewayError) -> OpenAIErrorType:
        """根据异常类型获取 OpenAI 错误类型"""
        if isinstance(error, AuthenticationError):
            return OpenAIErrorType.AUTHENTICATION_ERROR
        elif isinstance(error, PermissionError):
            return OpenAIErrorType.PERMISSION_ERROR
        elif isinstance(error, RateLimitError):
            return OpenAIErrorType.RATE_LIMIT_ERROR
        elif isinstance(error, InvalidRequestError):
            return OpenAIErrorType.INVALID_REQUEST_ERROR
        elif isinstance(error, ModelNotFoundError):
            return OpenAIErrorType.NOT_FOUND_ERROR
        elif isinstance(error, BackendError):
            return OpenAIErrorType.BACKEND_ERROR
        elif isinstance(error, ProxyError):
            return OpenAIErrorType.PROXY_ERROR
        elif isinstance(error, TimeoutError):
            return OpenAIErrorType.TIMEOUT_ERROR
        else:
            return OpenAIErrorType.SERVER_ERROR
    
    @staticmethod
    def _get_anthropic_error_type(error: GatewayError) -> AnthropicErrorType:
        """根据异常类型获取 Anthropic 错误类型"""
        if isinstance(error, AuthenticationError):
            return AnthropicErrorType.AUTHENTICATION_ERROR
        elif isinstance(error, PermissionError):
            return AnthropicErrorType.PERMISSION_ERROR
        elif isinstance(error, RateLimitError):
            return AnthropicErrorType.RATE_LIMIT_ERROR
        elif isinstance(error, InvalidRequestError):
            return AnthropicErrorType.INVALID_REQUEST_ERROR
        elif isinstance(error, ModelNotFoundError):
            return AnthropicErrorType.NOT_FOUND_ERROR
        else:
            return AnthropicErrorType.API_ERROR


# =============================================================================
# FastAPI 异常处理器
# =============================================================================

def create_openai_error_response(
    message: str,
    error_type: str = "invalid_request_error",
    error_code: Optional[str] = None,
    status_code: int = 400,
    param: Optional[str] = None,
) -> HTTPException:
    """创建 OpenAI 格式的 HTTPException
    
    Args:
        message: 错误消息
        error_type: 错误类型
        error_code: 错误代码
        status_code: HTTP 状态码
        param: 相关参数名
        
    Returns:
        HTTPException
    """
    return HTTPException(
        status_code=status_code,
        detail={
            "error": {
                "message": message,
                "type": error_type,
                "param": param,
                "code": error_code,
            }
        },
    )


def create_anthropic_error_response(
    message: str,
    error_type: str = "invalid_request_error",
    status_code: int = 400,
) -> HTTPException:
    """创建 Anthropic 格式的 HTTPException
    
    Args:
        message: 错误消息
        error_type: 错误类型
        status_code: HTTP 状态码
        
    Returns:
        HTTPException
    """
    return HTTPException(
        status_code=status_code,
        detail={
            "type": "error",
            "error": {
                "type": error_type,
                "message": message,
            }
        },
    )


async def gateway_error_handler(request: Request, exc: GatewayError) -> JSONResponse:
    """网关错误处理器
    
    根据请求路径自动选择 OpenAI 或 Anthropic 格式。
    
    Args:
        request: HTTP 请求
        exc: 网关异常
        
    Returns:
        JSONResponse
    """
    # 根据路径判断使用哪种格式
    path = request.url.path
    
    # Anthropic 端点使用 Anthropic 格式
    if "/messages" in path and "/chat/completions" not in path:
        content = ErrorResponseFormatter.to_anthropic_format(exc)
    else:
        # 默认使用 OpenAI 格式
        param = getattr(exc, "param", None)
        content = ErrorResponseFormatter.to_openai_format(exc, param)
    
    headers = {}
    
    # 速率限制错误添加 Retry-After 头
    if isinstance(exc, RateLimitError) and exc.retry_after:
        headers["Retry-After"] = str(exc.retry_after)
    
    return JSONResponse(
        status_code=exc.status_code,
        content=content,
        headers=headers if headers else None,
    )


async def generic_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """通用错误处理器
    
    处理未捕获的异常。
    
    Args:
        request: HTTP 请求
        exc: 异常
        
    Returns:
        JSONResponse
    """
    path = request.url.path
    
    if "/messages" in path and "/chat/completions" not in path:
        content = ErrorResponseFormatter.to_anthropic_format(exc)
    else:
        content = ErrorResponseFormatter.to_openai_format(exc)
    
    return JSONResponse(
        status_code=500,
        content=content,
    )


def register_error_handlers(app) -> None:
    """注册错误处理器到 FastAPI 应用
    
    Args:
        app: FastAPI 应用实例
    """
    app.add_exception_handler(GatewayError, gateway_error_handler)
    # 注册所有子类
    app.add_exception_handler(AuthenticationError, gateway_error_handler)
    app.add_exception_handler(RateLimitError, gateway_error_handler)
    app.add_exception_handler(InvalidRequestError, gateway_error_handler)
    app.add_exception_handler(BackendError, gateway_error_handler)
    app.add_exception_handler(ProxyError, gateway_error_handler)
    app.add_exception_handler(ModelNotFoundError, gateway_error_handler)


# =============================================================================
# 向后兼容的异常类（保持与 llm_service.py 兼容）
# =============================================================================

class LLMServiceError(GatewayError):
    """LLM 服务错误（向后兼容）"""
    
    def __init__(self, message: str):
        super().__init__(
            message=message,
            error_code=ErrorCode.INTERNAL_ERROR,
            status_code=500,
        )


class StreamingError(LLMServiceError):
    """流式响应错误（向后兼容）"""
    pass


class ProxyConnectionFailedError(ProxyConnectionError):
    """代理连接失败错误（向后兼容）
    
    保持与 llm_service.py 中原有类的兼容性。
    """
    pass
