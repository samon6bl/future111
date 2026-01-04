"""
LiteLLM Gateway 速率限制中间件

检查请求是否超过速率限制，并添加 rate limit headers。
"""

from __future__ import annotations

import logging
from typing import Callable, Dict, List, Optional

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from llm_gateway.models import APIKeyInfo
from llm_gateway.rate_limiter import RateLimiter, RateLimitInfo, RateLimitResult


logger = logging.getLogger(__name__)


class RateLimitMiddleware(BaseHTTPMiddleware):
    """速率限制中间件
    
    检查请求是否超过速率限制，并在响应中添加 rate limit headers。
    
    Attributes:
        rate_limiter: 速率限制器
        exclude_paths: 不需要速率限制的路径列表
    """
    
    def __init__(
        self,
        app,
        rate_limiter: RateLimiter,
        exclude_paths: Optional[List[str]] = None,
    ):
        """初始化速率限制中间件
        
        Args:
            app: ASGI 应用
            rate_limiter: 速率限制器
            exclude_paths: 不需要速率限制的路径列表
        """
        super().__init__(app)
        self.rate_limiter = rate_limiter
        self.exclude_paths = exclude_paths or ["/health", "/metrics", "/docs", "/openapi.json"]
    
    def _is_excluded_path(self, path: str) -> bool:
        """检查路径是否在排除列表中
        
        Args:
            path: 请求路径
            
        Returns:
            是否排除速率限制
        """
        for excluded in self.exclude_paths:
            if path == excluded or path.startswith(excluded + "/"):
                return True
        return False
    
    def _get_rate_limit_headers(
        self,
        info: RateLimitInfo,
        api_key_id: str,
    ) -> Dict[str, str]:
        """生成速率限制响应头
        
        Args:
            info: 速率限制信息
            api_key_id: API 密钥 ID
            
        Returns:
            响应头字典
        """
        limits = self.rate_limiter.get_limits(api_key_id)
        
        return {
            "X-RateLimit-Limit-Requests": str(limits.requests_per_minute),
            "X-RateLimit-Remaining-Requests": str(info.requests_remaining_minute),
            "X-RateLimit-Reset-Requests": str(int(info.reset_minute)),
            "X-RateLimit-Limit-Tokens": str(limits.tokens_per_minute),
            "X-RateLimit-Remaining-Tokens": str(info.tokens_remaining_minute),
            "X-RateLimit-Reset-Tokens": str(int(info.reset_minute)),
        }
    
    def _create_rate_limit_error_response(
        self,
        result: RateLimitResult,
        api_key_id: str,
    ) -> JSONResponse:
        """创建速率限制错误响应
        
        Args:
            result: 速率限制检查结果
            api_key_id: API 密钥 ID
            
        Returns:
            JSONResponse 错误响应
        """
        headers = self._get_rate_limit_headers(result.info, api_key_id)
        headers["Retry-After"] = str(int(result.retry_after) + 1)  # 向上取整
        
        # 根据超出类型生成消息
        if result.exceeded_type == "requests_per_minute":
            message = "Rate limit exceeded: too many requests per minute. Please slow down."
        elif result.exceeded_type == "requests_per_day":
            message = "Rate limit exceeded: daily request limit reached. Please try again tomorrow."
        elif result.exceeded_type == "tokens_per_minute":
            message = "Rate limit exceeded: too many tokens per minute. Please reduce request size."
        elif result.exceeded_type == "tokens_per_day":
            message = "Rate limit exceeded: daily token limit reached. Please try again tomorrow."
        else:
            message = "Rate limit exceeded. Please try again later."
        
        return JSONResponse(
            status_code=429,
            content={
                "error": {
                    "message": message,
                    "type": "rate_limit_error",
                    "code": result.exceeded_type or "rate_limit_exceeded",
                }
            },
            headers=headers,
        )
    
    def _add_rate_limit_headers(
        self,
        response: Response,
        info: RateLimitInfo,
        api_key_id: str,
    ) -> Response:
        """向响应添加速率限制头
        
        Args:
            response: 原始响应
            info: 速率限制信息
            api_key_id: API 密钥 ID
            
        Returns:
            添加了头的响应
        """
        headers = self._get_rate_limit_headers(info, api_key_id)
        for key, value in headers.items():
            response.headers[key] = value
        return response
    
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
        # 检查是否排除速率限制
        if self._is_excluded_path(request.url.path):
            return await call_next(request)
        
        # 获取 API 密钥信息（由 AuthMiddleware 注入）
        key_info: Optional[APIKeyInfo] = getattr(request.state, "api_key_info", None)
        
        if key_info is None:
            # 没有认证信息，跳过速率限制（由 AuthMiddleware 处理认证错误）
            return await call_next(request)
        
        api_key_id = key_info.key_id
        
        # 如果 API key 有自定义速率限制，设置到 rate_limiter
        if key_info.rate_limits:
            self.rate_limiter.set_key_limits(api_key_id, key_info.rate_limits)
        
        # 检查速率限制
        result = self.rate_limiter.check_limit(api_key_id)
        
        if not result.allowed:
            logger.warning(
                f"Rate limit exceeded for key {api_key_id}: {result.exceeded_type}"
            )
            return self._create_rate_limit_error_response(result, api_key_id)
        
        # 记录请求
        self.rate_limiter.record_request(api_key_id)
        
        # 将速率限制信息存储到 request.state，供后续使用
        request.state.rate_limit_info = result.info
        
        # 继续处理请求
        response = await call_next(request)
        
        # 添加速率限制头到响应
        # 重新获取最新的速率限制信息
        updated_info = self.rate_limiter.get_remaining(api_key_id)
        response = self._add_rate_limit_headers(response, updated_info, api_key_id)
        
        return response


def record_token_usage(
    request: Request,
    rate_limiter: RateLimiter,
    tokens: int,
) -> None:
    """记录 token 使用量
    
    在请求处理完成后调用，记录实际使用的 token 数。
    
    Args:
        request: HTTP 请求
        rate_limiter: 速率限制器
        tokens: 使用的 token 数
    """
    key_info: Optional[APIKeyInfo] = getattr(request.state, "api_key_info", None)
    
    if key_info is not None:
        rate_limiter.record_usage(key_info.key_id, tokens)
        logger.debug(f"Recorded {tokens} tokens for key {key_info.key_id}")
