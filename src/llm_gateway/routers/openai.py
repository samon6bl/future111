"""
LiteLLM Gateway OpenAI 兼容端点

提供 OpenAI API 兼容的端点：
- POST /v1/chat/completions
- POST /v1/completions
- GET /v1/models
"""

from __future__ import annotations

import json
import logging
import time
from typing import AsyncGenerator, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse

from llm_gateway.llm_service import (
    LLMService,
    LLMServiceError,
    BackendError,
    ProxyConnectionFailedError,
)
from llm_gateway.errors import (
    create_openai_error_response,
    OpenAIErrorType,
    ErrorCode,
)
from llm_gateway.middleware.auth import get_api_key_info
from llm_gateway.middleware.rate_limit import record_token_usage
from llm_gateway.models import APIKeyInfo
from llm_gateway.rate_limiter import RateLimiter
from llm_gateway.router import ModelRouter
from llm_gateway.schemas import (
    ChatCompletionRequest,
    ChatCompletionResponse,
    ChatCompletionStreamResponse,
    CompletionRequest,
    CompletionResponse,
    ModelInfo,
    ModelsResponse,
    OpenAIErrorResponse,
    OpenAIErrorDetail,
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
router = APIRouter(prefix="/v1", tags=["OpenAI"])


def get_llm_service(request: Request) -> LLMService:
    """获取 LLM 服务实例
    
    Args:
        request: HTTP 请求
        
    Returns:
        LLMService 实例
    """
    return request.app.state.llm_service


def get_usage_tracker(request: Request) -> Optional[UsageTracker]:
    """获取使用量追踪器
    
    Args:
        request: HTTP 请求
        
    Returns:
        UsageTracker 实例或 None
    """
    return getattr(request.app.state, "usage_tracker", None)


def get_rate_limiter(request: Request) -> Optional[RateLimiter]:
    """获取速率限制器
    
    Args:
        request: HTTP 请求
        
    Returns:
        RateLimiter 实例或 None
    """
    return getattr(request.app.state, "rate_limiter", None)


def get_model_router(request: Request) -> ModelRouter:
    """获取模型路由器
    
    Args:
        request: HTTP 请求
        
    Returns:
        ModelRouter 实例
    """
    return request.app.state.llm_service.router


# 使用 errors 模块中的 create_openai_error_response 函数
# 为了保持向后兼容，创建别名
create_error_response = create_openai_error_response


async def stream_chat_completion(
    llm_service: LLMService,
    request_data: ChatCompletionRequest,
    api_key_info: APIKeyInfo,
    usage_tracker: Optional[UsageTracker],
    rate_limiter: Optional[RateLimiter],
) -> AsyncGenerator[str, None]:
    """流式 Chat Completion 生成器
    
    Args:
        llm_service: LLM 服务
        request_data: 请求数据
        api_key_info: API 密钥信息
        usage_tracker: 使用量追踪器
        rate_limiter: 速率限制器
        
    Yields:
        SSE 格式的响应块
    """
    start_time = time.time()
    total_tokens = 0
    model_used = request_data.model
    
    try:
        async for chunk in llm_service.chat_completion_stream(request_data):
            # 转换为 SSE 格式
            chunk_data = chunk.model_dump(exclude_none=True)
            yield f"data: {json.dumps(chunk_data)}\n\n"
            model_used = chunk.model
        
        # 发送结束标记
        yield "data: [DONE]\n\n"
        
        # 记录使用量（流式响应无法准确获取 token 数，使用估算）
        latency_ms = (time.time() - start_time) * 1000
        
        if usage_tracker and should_record_usage(api_key_info):
            # 流式响应的 token 数需要从最后一个 chunk 获取或估算
            usage_tracker.record(
                api_key_id=api_key_info.key_id,
                model=model_used,
                input_tokens=0,  # 流式响应无法准确获取
                output_tokens=0,
                latency_ms=latency_ms,
                success=True,
            )
        
    except BackendError as e:
        error_response = {
            "error": {
                "message": str(e),
                "type": "backend_error",
                "code": "backend_error",
            }
        }
        yield f"data: {json.dumps(error_response)}\n\n"
        
    except ProxyConnectionFailedError as e:
        error_response = {
            "error": {
                "message": f"Proxy connection failed: {e.proxy_url}",
                "type": "proxy_error",
                "code": "proxy_connection_failed",
            }
        }
        yield f"data: {json.dumps(error_response)}\n\n"
        
    except Exception as e:
        logger.exception(f"Stream error: {e}")
        error_response = {
            "error": {
                "message": str(e),
                "type": "server_error",
                "code": "internal_error",
            }
        }
        yield f"data: {json.dumps(error_response)}\n\n"


@router.post(
    "/chat/completions",
    response_model=ChatCompletionResponse,
    responses={
        400: {"model": OpenAIErrorResponse},
        401: {"model": OpenAIErrorResponse},
        429: {"model": OpenAIErrorResponse},
        500: {"model": OpenAIErrorResponse},
        502: {"model": OpenAIErrorResponse},
    },
)
async def chat_completions(
    request: Request,
    request_data: ChatCompletionRequest,
):
    """OpenAI Chat Completion 端点
    
    兼容 OpenAI /v1/chat/completions API。
    支持流式和非流式响应。
    
    Args:
        request: HTTP 请求
        request_data: Chat Completion 请求数据
        
    Returns:
        ChatCompletionResponse 或 StreamingResponse
    """
    llm_service = get_llm_service(request)
    api_key_info = get_api_key_info(request)
    usage_tracker = get_usage_tracker(request)
    rate_limiter = get_rate_limiter(request)
    
    if api_key_info is None:
        raise create_error_response(
            message="Authentication required",
            error_type="invalid_request_error",
            error_code="authentication_required",
            status_code=401,
        )
    
    # 流式响应
    if request_data.stream:
        return StreamingResponse(
            stream_chat_completion(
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
        result = await llm_service.chat_completion(request_data)
        
        # 记录使用量（跳过 master key，因为它不在数据库中）
        if usage_tracker and api_key_info.key_id != "master":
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
        
        # 记录失败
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
        raise create_error_response(
            message=str(e),
            error_type="backend_error",
            error_code="backend_error",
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
        
        raise create_error_response(
            message=f"Proxy connection failed: {e.proxy_url}",
            error_type="proxy_error",
            error_code="proxy_connection_failed",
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
        
        raise create_error_response(
            message=str(e),
            error_type="server_error",
            error_code="internal_error",
            status_code=500,
        )


@router.post(
    "/completions",
    response_model=CompletionResponse,
    responses={
        400: {"model": OpenAIErrorResponse},
        401: {"model": OpenAIErrorResponse},
        429: {"model": OpenAIErrorResponse},
        500: {"model": OpenAIErrorResponse},
        502: {"model": OpenAIErrorResponse},
    },
)
async def completions(
    request: Request,
    request_data: CompletionRequest,
):
    """OpenAI Completion 端点（旧版 API）
    
    兼容 OpenAI /v1/completions API。
    
    Args:
        request: HTTP 请求
        request_data: Completion 请求数据
        
    Returns:
        CompletionResponse
    """
    llm_service = get_llm_service(request)
    api_key_info = get_api_key_info(request)
    usage_tracker = get_usage_tracker(request)
    rate_limiter = get_rate_limiter(request)
    
    if api_key_info is None:
        raise create_error_response(
            message="Authentication required",
            error_type="invalid_request_error",
            error_code="authentication_required",
            status_code=401,
        )
    
    start_time = time.time()
    
    try:
        result = await llm_service.completion(request_data)
        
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
        raise create_error_response(
            message=str(e),
            error_type="backend_error",
            error_code="backend_error",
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
        
        raise create_error_response(
            message=f"Proxy connection failed: {e.proxy_url}",
            error_type="proxy_error",
            error_code="proxy_connection_failed",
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
        
        raise create_error_response(
            message=str(e),
            error_type="server_error",
            error_code="internal_error",
            status_code=500,
        )


@router.get(
    "/models",
    response_model=ModelsResponse,
    responses={
        401: {"model": OpenAIErrorResponse},
        500: {"model": OpenAIErrorResponse},
    },
)
async def list_models(request: Request):
    """列出可用模型
    
    兼容 OpenAI /v1/models API。
    返回所有配置的可用模型列表。
    
    Args:
        request: HTTP 请求
        
    Returns:
        ModelsResponse
    """
    api_key_info = get_api_key_info(request)
    
    if api_key_info is None:
        raise create_error_response(
            message="Authentication required",
            error_type="invalid_request_error",
            error_code="authentication_required",
            status_code=401,
        )
    
    try:
        model_router = get_model_router(request)
        available_models = model_router.list_available_models()
        
        models = [
            ModelInfo(
                id=model,
                owned_by="organization",
            )
            for model in available_models
        ]
        
        return ModelsResponse(data=models)
        
    except Exception as e:
        logger.exception(f"Error listing models: {e}")
        raise create_error_response(
            message=str(e),
            error_type="server_error",
            error_code="internal_error",
            status_code=500,
        )


@router.get(
    "/models/{model_id}",
    response_model=ModelInfo,
    responses={
        401: {"model": OpenAIErrorResponse},
        404: {"model": OpenAIErrorResponse},
        500: {"model": OpenAIErrorResponse},
    },
)
async def get_model(request: Request, model_id: str):
    """获取模型信息
    
    兼容 OpenAI /v1/models/{model_id} API。
    
    Args:
        request: HTTP 请求
        model_id: 模型 ID
        
    Returns:
        ModelInfo
    """
    api_key_info = get_api_key_info(request)
    
    if api_key_info is None:
        raise create_error_response(
            message="Authentication required",
            error_type="invalid_request_error",
            error_code="authentication_required",
            status_code=401,
        )
    
    try:
        model_router = get_model_router(request)
        available_models = model_router.list_available_models()
        
        if model_id not in available_models:
            raise create_error_response(
                message=f"Model '{model_id}' not found",
                error_type="invalid_request_error",
                error_code="model_not_found",
                status_code=404,
            )
        
        return ModelInfo(
            id=model_id,
            owned_by="organization",
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Error getting model: {e}")
        raise create_error_response(
            message=str(e),
            error_type="server_error",
            error_code="internal_error",
            status_code=500,
        )
