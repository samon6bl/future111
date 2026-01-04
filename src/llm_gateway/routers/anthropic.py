"""
LiteLLM Gateway Anthropic 兼容端点

提供 Anthropic API 兼容的端点：
- POST /v1/messages
"""

from __future__ import annotations

import json
import logging
import time
from typing import AsyncGenerator, Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from llm_gateway.llm_service import (
    LLMService,
    LLMServiceError,
    BackendError,
    ProxyConnectionFailedError,
)
from llm_gateway.errors import (
    create_anthropic_error_response,
    AnthropicErrorType,
    ErrorCode,
)
from llm_gateway.middleware.auth import get_api_key_info
from llm_gateway.middleware.rate_limit import record_token_usage
from llm_gateway.models import APIKeyInfo
from llm_gateway.rate_limiter import RateLimiter
from llm_gateway.schemas import (
    AnthropicMessagesRequest,
    AnthropicMessagesResponse,
    AnthropicStreamEvent,
    AnthropicErrorResponse,
    AnthropicErrorDetail,
)
from llm_gateway.usage import UsageTracker


logger = logging.getLogger(__name__)


def should_record_usage(api_key_info: Optional[APIKeyInfo]) -> bool:
    """检查是否应该记录使用量
    
    Master key 不在数据库中，所以不能记录使用量（外键约束会失败）。
    
    Args:
        api_key_info: API 密钥信息
        
    Returns:
        是否应该记录使用量
    """
    if api_key_info is None:
        return False
    # master key 不在数据库中，跳过记录
    if api_key_info.key_id == "master":
        return False
    return True


# 创建路由器
router = APIRouter(prefix="/v1", tags=["Anthropic"])


def get_llm_service(request: Request) -> LLMService:
    """获取 LLM 服务实例"""
    return request.app.state.llm_service


def get_usage_tracker(request: Request) -> Optional[UsageTracker]:
    """获取使用量追踪器"""
    return getattr(request.app.state, "usage_tracker", None)


def get_rate_limiter(request: Request) -> Optional[RateLimiter]:
    """获取速率限制器"""
    return getattr(request.app.state, "rate_limiter", None)


# 使用 errors 模块中的 create_anthropic_error_response 函数


async def stream_anthropic_messages(
    llm_service: LLMService,
    request_data: AnthropicMessagesRequest,
    api_key_info: APIKeyInfo,
    usage_tracker: Optional[UsageTracker],
    rate_limiter: Optional[RateLimiter],
) -> AsyncGenerator[str, None]:
    """流式 Anthropic Messages 生成器
    
    Args:
        llm_service: LLM 服务
        request_data: 请求数据
        api_key_info: API 密钥信息
        usage_tracker: 使用量追踪器
        rate_limiter: 速率限制器
        
    Yields:
        SSE 格式的响应事件
    """
    start_time = time.time()
    model_used = request_data.model
    total_input_tokens = 0
    total_output_tokens = 0
    
    try:
        async for event in llm_service.anthropic_messages_stream(request_data):
            # Anthropic SSE 格式
            event_data = event.model_dump(exclude_none=True)
            event_type = event.type
            
            # 发送事件类型
            yield f"event: {event_type}\n"
            yield f"data: {json.dumps(event_data)}\n\n"
            
            # 提取使用量信息
            if event.usage:
                total_input_tokens = event.usage.input_tokens
                total_output_tokens = event.usage.output_tokens
        
        # 记录使用量（跳过 master key）
        latency_ms = (time.time() - start_time) * 1000
        
        if usage_tracker and should_record_usage(api_key_info):
            usage_tracker.record(
                api_key_id=api_key_info.key_id,
                model=model_used,
                input_tokens=total_input_tokens,
                output_tokens=total_output_tokens,
                latency_ms=latency_ms,
                success=True,
            )
        
    except BackendError as e:
        error_event = {
            "type": "error",
            "error": {
                "type": "backend_error",
                "message": str(e),
            }
        }
        yield f"event: error\n"
        yield f"data: {json.dumps(error_event)}\n\n"
        
    except ProxyConnectionFailedError as e:
        error_event = {
            "type": "error",
            "error": {
                "type": "proxy_error",
                "message": f"Proxy connection failed: {e.proxy_url}",
            }
        }
        yield f"event: error\n"
        yield f"data: {json.dumps(error_event)}\n\n"
        
    except Exception as e:
        logger.exception(f"Stream error: {e}")
        error_event = {
            "type": "error",
            "error": {
                "type": "api_error",
                "message": str(e),
            }
        }
        yield f"event: error\n"
        yield f"data: {json.dumps(error_event)}\n\n"


@router.post(
    "/messages",
    response_model=AnthropicMessagesResponse,
    responses={
        400: {"model": AnthropicErrorResponse},
        401: {"model": AnthropicErrorResponse},
        429: {"model": AnthropicErrorResponse},
        500: {"model": AnthropicErrorResponse},
        502: {"model": AnthropicErrorResponse},
    },
)
async def messages(
    request: Request,
    request_data: AnthropicMessagesRequest,
):
    """Anthropic Messages 端点
    
    兼容 Anthropic /v1/messages API。
    支持流式和非流式响应。
    
    Args:
        request: HTTP 请求
        request_data: Messages 请求数据
        
    Returns:
        AnthropicMessagesResponse 或 StreamingResponse
    """
    llm_service = get_llm_service(request)
    api_key_info = get_api_key_info(request)
    usage_tracker = get_usage_tracker(request)
    rate_limiter = get_rate_limiter(request)
    
    if api_key_info is None:
        raise create_anthropic_error_response(
            message="Authentication required",
            error_type="authentication_error",
            status_code=401,
        )
    
    # 流式响应
    if request_data.stream:
        return StreamingResponse(
            stream_anthropic_messages(
                llm_service=llm_service,
                request_data=request_data,
                api_key_info=api_key_info,
                usage_tracker=usage_tracker,
                rate_limiter=rate_limiter,
            ),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )
    
    # 非流式响应
    start_time = time.time()
    
    try:
        result = await llm_service.anthropic_messages(request_data)
        
        # 记录使用量（跳过 master key）
        if usage_tracker and should_record_usage(api_key_info):
            usage_tracker.record(
                api_key_id=api_key_info.key_id,
                model=result.model,
                input_tokens=result.input_tokens,
                output_tokens=result.output_tokens,
                latency_ms=result.latency_ms,
                success=True,
            )
        
        # 记录 token 使用到速率限制器
        if rate_limiter:
            record_token_usage(request, rate_limiter, result.total_tokens)
        
        return result.response
        
    except BackendError as e:
        logger.error(f"Backend error: {e}")
        
        # 记录失败（跳过 master key）
        if usage_tracker and should_record_usage(api_key_info):
            latency_ms = (time.time() - start_time) * 1000
            usage_tracker.record(
                api_key_id=api_key_info.key_id,
                model=request_data.model,
                input_tokens=0,
                output_tokens=0,
                latency_ms=latency_ms,
                success=False,
                error_message=str(e),
            )
        
        status_code = e.status_code or 502
        raise create_anthropic_error_response(
            message=str(e),
            error_type="api_error",
            status_code=status_code,
        )
        
    except ProxyConnectionFailedError as e:
        logger.error(f"Proxy error: {e}")
        
        if usage_tracker and should_record_usage(api_key_info):
            latency_ms = (time.time() - start_time) * 1000
            usage_tracker.record(
                api_key_id=api_key_info.key_id,
                model=request_data.model,
                input_tokens=0,
                output_tokens=0,
                latency_ms=latency_ms,
                success=False,
                error_message=str(e),
            )
        
        raise create_anthropic_error_response(
            message=f"Proxy connection failed: {e.proxy_url}",
            error_type="api_error",
            status_code=502,
        )
        
    except LLMServiceError as e:
        logger.error(f"LLM service error: {e}")
        
        if usage_tracker and should_record_usage(api_key_info):
            latency_ms = (time.time() - start_time) * 1000
            usage_tracker.record(
                api_key_id=api_key_info.key_id,
                model=request_data.model,
                input_tokens=0,
                output_tokens=0,
                latency_ms=latency_ms,
                success=False,
                error_message=str(e),
            )
        
        raise create_anthropic_error_response(
            message=str(e),
            error_type="api_error",
            status_code=500,
        )
