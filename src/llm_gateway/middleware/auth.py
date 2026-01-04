"""
LiteLLM Gateway 认证中间件

从 Authorization header 提取 API 密钥，验证并注入 key_info 到 request.state。
"""

from __future__ import annotations

import logging
from typing import Callable, List, Optional

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from llm_gateway.auth import APIKeyManager
from llm_gateway.models import APIKeyInfo, RateLimits


logger = logging.getLogger(__name__)


class AuthenticationError(Exception):
    """认证错误"""
    
    def __init__(self, message: str, error_code: str = "authentication_error"):
        super().__init__(message)
        self.message = message
        self.error_code = error_code


class AuthMiddleware(BaseHTTPMiddleware):
    """API 密钥认证中间件
    
    从请求的 Authorization header 中提取 Bearer token，
    验证 API 密钥并将 key_info 注入到 request.state。
    
    支持两种认证方式：
    1. 数据库中的 API 密钥
    2. 配置文件中的 master_api_key（拥有所有权限）
    
    Attributes:
        key_manager: API 密钥管理器
        exclude_paths: 不需要认证的路径列表
        master_api_key: 主 API 密钥（可选）
    """
    
    def __init__(
        self,
        app,
        key_manager: APIKeyManager,
        exclude_paths: Optional[List[str]] = None,
        master_api_key: Optional[str] = None,
    ):
        """初始化认证中间件
        
        Args:
            app: ASGI 应用
            key_manager: API 密钥管理器
            exclude_paths: 不需要认证的路径列表，默认包含 /health, /metrics
            master_api_key: 主 API 密钥（可选，拥有所有权限）
        """
        super().__init__(app)
        self.key_manager = key_manager
        self.exclude_paths = exclude_paths or ["/health", "/metrics", "/docs", "/openapi.json"]
        self.master_api_key = master_api_key
    
    def _is_excluded_path(self, path: str) -> bool:
        """检查路径是否在排除列表中
        
        Args:
            path: 请求路径
            
        Returns:
            是否排除认证
        """
        for excluded in self.exclude_paths:
            if path == excluded or path.startswith(excluded + "/"):
                return True
        return False
    
    def _extract_api_key(self, request: Request) -> Optional[str]:
        """从请求中提取 API 密钥
        
        支持两种方式：
        1. Authorization: Bearer <api_key>
        2. X-API-Key: <api_key>
        
        Args:
            request: HTTP 请求
            
        Returns:
            API 密钥或 None
        """
        # 优先从 Authorization header 提取
        auth_header = request.headers.get("Authorization")
        if auth_header:
            if auth_header.startswith("Bearer "):
                return auth_header[7:]  # 去掉 "Bearer " 前缀
            # 也支持直接传递密钥（不带 Bearer 前缀）
            return auth_header
        
        # 备选：从 X-API-Key header 提取
        api_key_header = request.headers.get("X-API-Key")
        if api_key_header:
            return api_key_header
        
        return None
    
    def _create_error_response(
        self,
        message: str,
        error_type: str = "invalid_request_error",
        error_code: str = "invalid_api_key",
        status_code: int = 401,
    ) -> JSONResponse:
        """创建 OpenAI 格式的错误响应
        
        Args:
            message: 错误消息
            error_type: 错误类型
            error_code: 错误代码
            status_code: HTTP 状态码
            
        Returns:
            JSONResponse 错误响应
        """
        return JSONResponse(
            status_code=status_code,
            content={
                "error": {
                    "message": message,
                    "type": error_type,
                    "code": error_code,
                }
            },
        )
    
    def _create_master_key_info(self) -> APIKeyInfo:
        """创建 master key 的 APIKeyInfo 对象
        
        Returns:
            拥有所有权限的 APIKeyInfo
        """
        from datetime import datetime, timezone
        return APIKeyInfo(
            key_id="master",
            name="Master API Key",
            key_hash="",  # master key 不需要 hash
            permissions=["*"],  # 所有权限
            rate_limits=RateLimits(
                requests_per_minute=999999,
                requests_per_day=999999999,
                tokens_per_minute=999999999,
                tokens_per_day=999999999,
            ),
            created_at=datetime.now(timezone.utc),
            enabled=True,
        )
    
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
        # 检查是否排除认证
        if self._is_excluded_path(request.url.path):
            return await call_next(request)
        
        # 提取 API 密钥
        api_key = self._extract_api_key(request)
        
        if not api_key:
            logger.warning(f"Missing API key for request: {request.url.path}")
            return self._create_error_response(
                message="Missing API key. Please include your API key in the Authorization header using Bearer token format.",
                error_type="invalid_request_error",
                error_code="missing_api_key",
                status_code=401,
            )
        
        # 首先检查是否是 master key
        if self.master_api_key and api_key == self.master_api_key:
            # master key 拥有所有权限
            request.state.api_key_info = self._create_master_key_info()
            logger.debug("Authenticated request with master key")
            return await call_next(request)
        
        # 验证数据库中的 API 密钥
        key_info = self.key_manager.validate_key(api_key)
        
        if key_info is None:
            logger.warning(f"Invalid API key for request: {request.url.path}")
            return self._create_error_response(
                message="Invalid API key. Please check your API key and try again.",
                error_type="invalid_request_error",
                error_code="invalid_api_key",
                status_code=401,
            )
        
        # 检查密钥是否启用
        if not key_info.enabled:
            logger.warning(f"Disabled API key used: {key_info.key_id}")
            return self._create_error_response(
                message="API key has been disabled. Please contact support.",
                error_type="invalid_request_error",
                error_code="api_key_disabled",
                status_code=401,
            )
        
        # 注入 key_info 到 request.state
        request.state.api_key_info = key_info
        
        # 更新最后使用时间（异步更新，不阻塞请求）
        try:
            self.key_manager.update_last_used(key_info.key_id)
        except Exception as e:
            # 更新失败不影响请求处理
            logger.error(f"Failed to update last_used_at: {e}")
        
        logger.debug(f"Authenticated request with key: {key_info.key_id}")
        
        # 继续处理请求
        return await call_next(request)


def get_api_key_info(request: Request) -> Optional[APIKeyInfo]:
    """从请求中获取 API 密钥信息
    
    辅助函数，用于在路由处理器中获取认证信息。
    支持两种方式：
    1. 从 request.state.api_key_info 获取（如果使用了 AuthMiddleware）
    2. 直接从请求头验证（支持 master key 和数据库中的 key）
    
    Args:
        request: HTTP 请求
        
    Returns:
        APIKeyInfo 或 None
    """
    # 首先尝试从 request.state 获取（AuthMiddleware 设置的）
    key_info = getattr(request.state, "api_key_info", None)
    if key_info is not None:
        return key_info
    
    # 如果没有，尝试直接从请求头验证
    # 提取 API 密钥
    auth_header = request.headers.get("Authorization")
    api_key = None
    if auth_header:
        if auth_header.startswith("Bearer "):
            api_key = auth_header[7:]
        else:
            api_key = auth_header
    
    if not api_key:
        api_key = request.headers.get("X-API-Key")
    
    if not api_key:
        logger.debug("No API key found in request headers")
        return None
    
    logger.debug(f"Found API key in headers: {api_key[:8]}...")
    
    # 检查是否是 master key
    config = getattr(request.app.state, "config", None)
    if config:
        logger.debug(f"Config found, master_api_key: {config.master_api_key[:8] if config.master_api_key else 'None'}...")
        if config.master_api_key and api_key == config.master_api_key:
            logger.info("Authenticated with master API key")
            from datetime import datetime, timezone
            return APIKeyInfo(
                key_id="master",
                name="Master API Key",
                key_hash="",
                permissions=["*"],
                rate_limits=RateLimits(
                    requests_per_minute=999999,
                    requests_per_day=999999999,
                    tokens_per_minute=999999999,
                    tokens_per_day=999999999,
                ),
                created_at=datetime.now(timezone.utc),
                enabled=True,
            )
    else:
        logger.warning("No config found in app.state")
    
    # 尝试从数据库验证
    key_manager = getattr(request.app.state, "api_key_manager", None)
    if key_manager:
        key_info = key_manager.validate_key(api_key)
        if key_info and key_info.enabled:
            return key_info
    
    return None


def require_permission(permission: str):
    """权限检查装饰器
    
    用于检查 API 密钥是否具有指定权限。
    
    Args:
        permission: 所需权限
        
    Returns:
        装饰器函数
    """
    def decorator(func: Callable) -> Callable:
        async def wrapper(request: Request, *args, **kwargs):
            key_info = get_api_key_info(request)
            
            if key_info is None:
                return JSONResponse(
                    status_code=401,
                    content={
                        "error": {
                            "message": "Authentication required",
                            "type": "invalid_request_error",
                            "code": "authentication_required",
                        }
                    },
                )
            
            # 检查权限（"*" 表示所有权限）
            if "*" not in key_info.permissions and permission not in key_info.permissions:
                return JSONResponse(
                    status_code=403,
                    content={
                        "error": {
                            "message": f"Permission denied. Required permission: {permission}",
                            "type": "invalid_request_error",
                            "code": "permission_denied",
                        }
                    },
                )
            
            return await func(request, *args, **kwargs)
        
        return wrapper
    
    return decorator
