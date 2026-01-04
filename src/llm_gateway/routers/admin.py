"""
LiteLLM Gateway Admin 端点

提供管理 API 端点：
- GET /admin/usage - 获取使用量统计
- POST /admin/keys - 创建 API 密钥
- GET /admin/keys - 列出 API 密钥
- DELETE /admin/keys/{key_id} - 删除 API 密钥
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from llm_gateway.auth import APIKeyManager
from llm_gateway.middleware.auth import get_api_key_info
from llm_gateway.models import APIKeyInfo, RateLimits
from llm_gateway.schemas import (
    CreateKeyRequest,
    CreateKeyResponse,
    UsageResponse,
    UsageStats,
    OpenAIErrorResponse,
)
from llm_gateway.usage import UsageTracker, UsageQuery


logger = logging.getLogger(__name__)


# 创建路由器
router = APIRouter(prefix="/admin", tags=["Admin"])


# =============================================================================
# Bootstrap 端点（无需认证）
# =============================================================================

@router.post(
    "/bootstrap",
    response_model=CreateKeyResponse,
    responses={
        400: {"model": OpenAIErrorResponse},
    },
)
async def bootstrap_admin_key(
    request: Request,
    request_data: CreateKeyRequest,
):
    """创建初始管理员 API 密钥（仅当没有任何密钥时可用）
    
    这个端点用于首次启动时创建管理员密钥，无需认证。
    一旦存在任何 API 密钥，此端点将返回 400 错误。
    
    Args:
        request: HTTP 请求
        request_data: 创建密钥请求数据
        
    Returns:
        CreateKeyResponse 包含新创建的密钥
    """
    key_manager = get_api_key_manager(request)
    
    # 检查是否已有密钥
    existing_keys = key_manager.list_keys(include_disabled=True)
    if len(existing_keys) > 0:
        raise create_error_response(
            message="Bootstrap is only available when no API keys exist. Use POST /admin/keys with authentication instead.",
            error_type="invalid_request_error",
            error_code="bootstrap_not_available",
            status_code=400,
        )
    
    try:
        # 构建速率限制配置
        rate_limits = RateLimits(
            requests_per_minute=request_data.requests_per_minute or 60,
            requests_per_day=request_data.requests_per_day or 10000,
            tokens_per_minute=request_data.tokens_per_minute or 100000,
            tokens_per_day=request_data.tokens_per_day or 1000000,
        )
        
        # 确保有 admin 权限
        permissions = request_data.permissions or ["*"]
        if "*" not in permissions and "admin" not in permissions:
            permissions.append("admin")
        
        # 创建密钥
        api_key, key_info = key_manager.create_key(
            name=request_data.name,
            permissions=permissions,
            rate_limits=rate_limits,
        )
        
        logger.info(f"Bootstrap: Created admin API key: {key_info.key_id} ({key_info.name})")
        
        return CreateKeyResponse(
            key_id=key_info.key_id,
            api_key=api_key,
            name=key_info.name,
            created_at=key_info.created_at.isoformat(),
        )
        
    except Exception as e:
        logger.exception(f"Error creating bootstrap API key: {e}")
        raise create_error_response(
            message=str(e),
            error_type="server_error",
            error_code="internal_error",
            status_code=500,
        )


# =============================================================================
# 请求/响应模型
# =============================================================================

class APIKeyListItem(BaseModel):
    """API 密钥列表项"""
    key_id: str
    name: str
    permissions: List[str]
    enabled: bool
    created_at: str
    last_used_at: Optional[str] = None
    rate_limits: Dict[str, int]


class APIKeyListResponse(BaseModel):
    """API 密钥列表响应"""
    keys: List[APIKeyListItem]
    total: int


class UpdateKeyRequest(BaseModel):
    """更新 API 密钥请求"""
    name: Optional[str] = None
    permissions: Optional[List[str]] = None
    enabled: Optional[bool] = None
    requests_per_minute: Optional[int] = None
    requests_per_day: Optional[int] = None
    tokens_per_minute: Optional[int] = None
    tokens_per_day: Optional[int] = None


class DeleteKeyResponse(BaseModel):
    """删除 API 密钥响应"""
    success: bool
    message: str


class UsageExportResponse(BaseModel):
    """使用量导出响应"""
    format: str
    data: str


# =============================================================================
# 辅助函数
# =============================================================================

def get_api_key_manager(request: Request) -> APIKeyManager:
    """获取 API 密钥管理器"""
    return request.app.state.api_key_manager


def get_usage_tracker(request: Request) -> Optional[UsageTracker]:
    """获取使用量追踪器"""
    return getattr(request.app.state, "usage_tracker", None)


def create_error_response(
    message: str,
    error_type: str = "invalid_request_error",
    error_code: Optional[str] = None,
    status_code: int = 400,
) -> HTTPException:
    """创建错误响应"""
    return HTTPException(
        status_code=status_code,
        detail={
            "error": {
                "message": message,
                "type": error_type,
                "code": error_code,
            }
        },
    )


def check_admin_permission(api_key_info: Optional[APIKeyInfo]) -> None:
    """检查管理员权限
    
    Args:
        api_key_info: API 密钥信息
        
    Raises:
        HTTPException: 如果没有权限
    """
    if api_key_info is None:
        raise create_error_response(
            message="Authentication required",
            error_type="invalid_request_error",
            error_code="authentication_required",
            status_code=401,
        )
    
    # 检查是否有 admin 权限
    if "*" not in api_key_info.permissions and "admin" not in api_key_info.permissions:
        raise create_error_response(
            message="Admin permission required",
            error_type="invalid_request_error",
            error_code="permission_denied",
            status_code=403,
        )


# =============================================================================
# API 密钥管理端点
# =============================================================================

@router.post(
    "/keys",
    response_model=CreateKeyResponse,
    responses={
        400: {"model": OpenAIErrorResponse},
        401: {"model": OpenAIErrorResponse},
        403: {"model": OpenAIErrorResponse},
    },
)
async def create_api_key(
    request: Request,
    request_data: CreateKeyRequest,
):
    """创建新的 API 密钥
    
    Args:
        request: HTTP 请求
        request_data: 创建密钥请求数据
        
    Returns:
        CreateKeyResponse 包含新创建的密钥
    """
    api_key_info = get_api_key_info(request)
    check_admin_permission(api_key_info)
    
    key_manager = get_api_key_manager(request)
    
    try:
        # 构建速率限制配置
        rate_limits = RateLimits(
            requests_per_minute=request_data.requests_per_minute or 60,
            requests_per_day=request_data.requests_per_day or 10000,
            tokens_per_minute=request_data.tokens_per_minute or 100000,
            tokens_per_day=request_data.tokens_per_day or 1000000,
        )
        
        # 创建密钥
        api_key, key_info = key_manager.create_key(
            name=request_data.name,
            permissions=request_data.permissions,
            rate_limits=rate_limits,
        )
        
        logger.info(f"Created API key: {key_info.key_id} ({key_info.name})")
        
        return CreateKeyResponse(
            key_id=key_info.key_id,
            api_key=api_key,  # 仅在创建时返回明文密钥
            name=key_info.name,
            created_at=key_info.created_at.isoformat(),
        )
        
    except Exception as e:
        logger.exception(f"Error creating API key: {e}")
        raise create_error_response(
            message=str(e),
            error_type="server_error",
            error_code="internal_error",
            status_code=500,
        )


@router.get(
    "/keys",
    response_model=APIKeyListResponse,
    responses={
        401: {"model": OpenAIErrorResponse},
        403: {"model": OpenAIErrorResponse},
    },
)
async def list_api_keys(
    request: Request,
    include_disabled: bool = Query(default=False, description="是否包含已禁用的密钥"),
):
    """列出所有 API 密钥
    
    Args:
        request: HTTP 请求
        include_disabled: 是否包含已禁用的密钥
        
    Returns:
        APIKeyListResponse
    """
    api_key_info = get_api_key_info(request)
    check_admin_permission(api_key_info)
    
    key_manager = get_api_key_manager(request)
    
    try:
        keys = key_manager.list_keys(include_disabled=include_disabled)
        
        key_items = [
            APIKeyListItem(
                key_id=key.key_id,
                name=key.name,
                permissions=key.permissions,
                enabled=key.enabled,
                created_at=key.created_at.isoformat(),
                last_used_at=key.last_used_at.isoformat() if key.last_used_at else None,
                rate_limits={
                    "requests_per_minute": key.rate_limits.requests_per_minute,
                    "requests_per_day": key.rate_limits.requests_per_day,
                    "tokens_per_minute": key.rate_limits.tokens_per_minute,
                    "tokens_per_day": key.rate_limits.tokens_per_day,
                },
            )
            for key in keys
        ]
        
        return APIKeyListResponse(
            keys=key_items,
            total=len(key_items),
        )
        
    except Exception as e:
        logger.exception(f"Error listing API keys: {e}")
        raise create_error_response(
            message=str(e),
            error_type="server_error",
            error_code="internal_error",
            status_code=500,
        )


@router.get(
    "/keys/{key_id}",
    response_model=APIKeyListItem,
    responses={
        401: {"model": OpenAIErrorResponse},
        403: {"model": OpenAIErrorResponse},
        404: {"model": OpenAIErrorResponse},
    },
)
async def get_api_key(
    request: Request,
    key_id: str,
):
    """获取 API 密钥详情
    
    Args:
        request: HTTP 请求
        key_id: 密钥 ID
        
    Returns:
        APIKeyListItem
    """
    api_key_info = get_api_key_info(request)
    check_admin_permission(api_key_info)
    
    key_manager = get_api_key_manager(request)
    
    try:
        key = key_manager.get_key_by_id(key_id)
        
        if key is None:
            raise create_error_response(
                message=f"API key '{key_id}' not found",
                error_type="invalid_request_error",
                error_code="key_not_found",
                status_code=404,
            )
        
        return APIKeyListItem(
            key_id=key.key_id,
            name=key.name,
            permissions=key.permissions,
            enabled=key.enabled,
            created_at=key.created_at.isoformat(),
            last_used_at=key.last_used_at.isoformat() if key.last_used_at else None,
            rate_limits={
                "requests_per_minute": key.rate_limits.requests_per_minute,
                "requests_per_day": key.rate_limits.requests_per_day,
                "tokens_per_minute": key.rate_limits.tokens_per_minute,
                "tokens_per_day": key.rate_limits.tokens_per_day,
            },
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Error getting API key: {e}")
        raise create_error_response(
            message=str(e),
            error_type="server_error",
            error_code="internal_error",
            status_code=500,
        )


@router.patch(
    "/keys/{key_id}",
    response_model=APIKeyListItem,
    responses={
        401: {"model": OpenAIErrorResponse},
        403: {"model": OpenAIErrorResponse},
        404: {"model": OpenAIErrorResponse},
    },
)
async def update_api_key(
    request: Request,
    key_id: str,
    request_data: UpdateKeyRequest,
):
    """更新 API 密钥
    
    Args:
        request: HTTP 请求
        key_id: 密钥 ID
        request_data: 更新请求数据
        
    Returns:
        APIKeyListItem
    """
    api_key_info = get_api_key_info(request)
    check_admin_permission(api_key_info)
    
    key_manager = get_api_key_manager(request)
    
    try:
        # 构建速率限制（如果有更新）
        rate_limits = None
        if any([
            request_data.requests_per_minute is not None,
            request_data.requests_per_day is not None,
            request_data.tokens_per_minute is not None,
            request_data.tokens_per_day is not None,
        ]):
            # 获取现有密钥的速率限制
            existing = key_manager.get_key_by_id(key_id)
            if existing is None:
                raise create_error_response(
                    message=f"API key '{key_id}' not found",
                    error_type="invalid_request_error",
                    error_code="key_not_found",
                    status_code=404,
                )
            
            rate_limits = RateLimits(
                requests_per_minute=request_data.requests_per_minute or existing.rate_limits.requests_per_minute,
                requests_per_day=request_data.requests_per_day or existing.rate_limits.requests_per_day,
                tokens_per_minute=request_data.tokens_per_minute or existing.rate_limits.tokens_per_minute,
                tokens_per_day=request_data.tokens_per_day or existing.rate_limits.tokens_per_day,
            )
        
        # 更新密钥
        key = key_manager.update_key(
            key_id=key_id,
            name=request_data.name,
            permissions=request_data.permissions,
            rate_limits=rate_limits,
            enabled=request_data.enabled,
        )
        
        logger.info(f"Updated API key: {key_id}")
        
        return APIKeyListItem(
            key_id=key.key_id,
            name=key.name,
            permissions=key.permissions,
            enabled=key.enabled,
            created_at=key.created_at.isoformat(),
            last_used_at=key.last_used_at.isoformat() if key.last_used_at else None,
            rate_limits={
                "requests_per_minute": key.rate_limits.requests_per_minute,
                "requests_per_day": key.rate_limits.requests_per_day,
                "tokens_per_minute": key.rate_limits.tokens_per_minute,
                "tokens_per_day": key.rate_limits.tokens_per_day,
            },
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Error updating API key: {e}")
        raise create_error_response(
            message=str(e),
            error_type="server_error",
            error_code="internal_error",
            status_code=500,
        )


@router.delete(
    "/keys/{key_id}",
    response_model=DeleteKeyResponse,
    responses={
        401: {"model": OpenAIErrorResponse},
        403: {"model": OpenAIErrorResponse},
        404: {"model": OpenAIErrorResponse},
    },
)
async def delete_api_key(
    request: Request,
    key_id: str,
):
    """删除 API 密钥
    
    Args:
        request: HTTP 请求
        key_id: 密钥 ID
        
    Returns:
        DeleteKeyResponse
    """
    api_key_info = get_api_key_info(request)
    check_admin_permission(api_key_info)
    
    key_manager = get_api_key_manager(request)
    
    try:
        success = key_manager.delete_key(key_id)
        
        if not success:
            raise create_error_response(
                message=f"API key '{key_id}' not found",
                error_type="invalid_request_error",
                error_code="key_not_found",
                status_code=404,
            )
        
        logger.info(f"Deleted API key: {key_id}")
        
        return DeleteKeyResponse(
            success=True,
            message=f"API key '{key_id}' deleted successfully",
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Error deleting API key: {e}")
        raise create_error_response(
            message=str(e),
            error_type="server_error",
            error_code="internal_error",
            status_code=500,
        )


# =============================================================================
# 使用量统计端点
# =============================================================================

@router.get(
    "/usage",
    response_model=UsageResponse,
    responses={
        401: {"model": OpenAIErrorResponse},
        403: {"model": OpenAIErrorResponse},
    },
)
async def get_usage(
    request: Request,
    api_key_id: Optional[str] = Query(default=None, description="按 API 密钥 ID 过滤"),
    model: Optional[str] = Query(default=None, description="按模型过滤"),
    start_date: Optional[str] = Query(default=None, description="开始日期 (ISO 格式)"),
    end_date: Optional[str] = Query(default=None, description="结束日期 (ISO 格式)"),
    days: int = Query(default=7, description="查询最近 N 天（如果未指定日期）"),
):
    """获取使用量统计
    
    Args:
        request: HTTP 请求
        api_key_id: 按 API 密钥 ID 过滤
        model: 按模型过滤
        start_date: 开始日期
        end_date: 结束日期
        days: 查询最近 N 天
        
    Returns:
        UsageResponse
    """
    current_api_key_info = get_api_key_info(request)
    check_admin_permission(current_api_key_info)
    
    usage_tracker = get_usage_tracker(request)
    
    if usage_tracker is None:
        raise create_error_response(
            message="Usage tracking is not enabled",
            error_type="invalid_request_error",
            error_code="usage_tracking_disabled",
            status_code=400,
        )
    
    try:
        # 解析日期范围
        if end_date:
            end_dt = datetime.fromisoformat(end_date.replace("Z", "+00:00"))
        else:
            end_dt = datetime.now(timezone.utc)
        
        if start_date:
            start_dt = datetime.fromisoformat(start_date.replace("Z", "+00:00"))
        else:
            start_dt = end_dt - timedelta(days=days)
        
        # 构建查询
        query = UsageQuery(
            start_date=start_dt,
            end_date=end_dt,
            api_key_id=api_key_id,
            model=model,
        )
        
        # 获取总体统计
        stats = usage_tracker.get_usage_stats(query)
        
        # 按模型聚合
        by_model_agg = usage_tracker.aggregate_by_model(start_dt, end_dt, api_key_id)
        by_model = {
            agg.group_key: UsageStats(
                total_requests=agg.stats.total_requests,
                successful_requests=agg.stats.successful_requests,
                failed_requests=agg.stats.failed_requests,
                total_input_tokens=agg.stats.total_input_tokens,
                total_output_tokens=agg.stats.total_output_tokens,
                total_tokens=agg.stats.total_tokens,
                avg_latency_ms=agg.stats.avg_latency_ms,
            )
            for agg in by_model_agg
        }
        
        # 按天聚合
        by_day_agg = usage_tracker.aggregate_by_time(start_dt, end_dt, "day", api_key_id, model)
        by_day = {
            agg.group_key: UsageStats(
                total_requests=agg.stats.total_requests,
                successful_requests=agg.stats.successful_requests,
                failed_requests=agg.stats.failed_requests,
                total_input_tokens=agg.stats.total_input_tokens,
                total_output_tokens=agg.stats.total_output_tokens,
                total_tokens=agg.stats.total_tokens,
                avg_latency_ms=agg.stats.avg_latency_ms,
            )
            for agg in by_day_agg
        }
        
        return UsageResponse(
            stats=UsageStats(
                total_requests=stats.total_requests,
                successful_requests=stats.successful_requests,
                failed_requests=stats.failed_requests,
                total_input_tokens=stats.total_input_tokens,
                total_output_tokens=stats.total_output_tokens,
                total_tokens=stats.total_tokens,
                avg_latency_ms=stats.avg_latency_ms,
            ),
            by_model=by_model,
            by_day=by_day,
        )
        
    except Exception as e:
        logger.exception(f"Error getting usage: {e}")
        raise create_error_response(
            message=str(e),
            error_type="server_error",
            error_code="internal_error",
            status_code=500,
        )


@router.get(
    "/usage/export",
    response_model=UsageExportResponse,
    responses={
        401: {"model": OpenAIErrorResponse},
        403: {"model": OpenAIErrorResponse},
    },
)
async def export_usage(
    request: Request,
    format: str = Query(default="json", description="导出格式 (json/csv)"),
    api_key_id: Optional[str] = Query(default=None, description="按 API 密钥 ID 过滤"),
    model: Optional[str] = Query(default=None, description="按模型过滤"),
    start_date: Optional[str] = Query(default=None, description="开始日期 (ISO 格式)"),
    end_date: Optional[str] = Query(default=None, description="结束日期 (ISO 格式)"),
    days: int = Query(default=7, description="查询最近 N 天（如果未指定日期）"),
):
    """导出使用量数据
    
    Args:
        request: HTTP 请求
        format: 导出格式
        api_key_id: 按 API 密钥 ID 过滤
        model: 按模型过滤
        start_date: 开始日期
        end_date: 结束日期
        days: 查询最近 N 天
        
    Returns:
        UsageExportResponse
    """
    current_api_key_info = get_api_key_info(request)
    check_admin_permission(current_api_key_info)
    
    usage_tracker = get_usage_tracker(request)
    
    if usage_tracker is None:
        raise create_error_response(
            message="Usage tracking is not enabled",
            error_type="invalid_request_error",
            error_code="usage_tracking_disabled",
            status_code=400,
        )
    
    try:
        # 解析日期范围
        if end_date:
            end_dt = datetime.fromisoformat(end_date.replace("Z", "+00:00"))
        else:
            end_dt = datetime.now(timezone.utc)
        
        if start_date:
            start_dt = datetime.fromisoformat(start_date.replace("Z", "+00:00"))
        else:
            start_dt = end_dt - timedelta(days=days)
        
        # 构建查询
        query = UsageQuery(
            start_date=start_dt,
            end_date=end_dt,
            api_key_id=api_key_id,
            model=model,
        )
        
        # 导出数据
        if format.lower() == "csv":
            data = usage_tracker.export_csv(query)
        else:
            data = usage_tracker.export_json(query)
        
        return UsageExportResponse(
            format=format.lower(),
            data=data,
        )
        
    except Exception as e:
        logger.exception(f"Error exporting usage: {e}")
        raise create_error_response(
            message=str(e),
            error_type="server_error",
            error_code="internal_error",
            status_code=500,
        )
