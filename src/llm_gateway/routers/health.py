"""
LiteLLM Gateway 健康检查端点

提供健康检查和监控端点：
- GET /health - 健康检查
- GET /metrics - Prometheus 指标
"""

from __future__ import annotations

import logging
import time
from typing import Dict, List, Optional

from fastapi import APIRouter, Request
from pydantic import BaseModel

from llm_gateway.router import ModelRouter, BackendHealthStatus


logger = logging.getLogger(__name__)


# 创建路由器（不需要认证）
router = APIRouter(tags=["Health"])


# =============================================================================
# 响应模型
# =============================================================================

class BackendHealth(BaseModel):
    """后端健康状态"""
    name: str
    provider: str
    healthy: bool
    status: str
    active_connections: int
    total_requests: int
    failed_requests: int
    error_rate: float
    latency_ms: Optional[float] = None
    error: Optional[str] = None


class HealthResponse(BaseModel):
    """健康检查响应"""
    status: str  # healthy, degraded, unhealthy
    version: str
    uptime_seconds: float
    backends: List[BackendHealth]
    total_backends: int
    healthy_backends: int


class MetricsResponse(BaseModel):
    """指标响应"""
    gateway_requests_total: int
    gateway_requests_success: int
    gateway_requests_failed: int
    gateway_latency_avg_ms: float
    backends: Dict[str, Dict[str, float]]


# =============================================================================
# 辅助函数
# =============================================================================

def get_model_router(request: Request) -> Optional[ModelRouter]:
    """获取模型路由器"""
    llm_service = getattr(request.app.state, "llm_service", None)
    if llm_service:
        return llm_service.router
    return None


def get_start_time(request: Request) -> float:
    """获取服务启动时间"""
    return getattr(request.app.state, "start_time", time.time())


def get_version(request: Request) -> str:
    """获取服务版本"""
    return getattr(request.app.state, "version", "0.1.0")


# =============================================================================
# 健康检查端点
# =============================================================================

@router.get(
    "/health",
    response_model=HealthResponse,
)
async def health_check(request: Request):
    """健康检查端点
    
    返回网关和所有后端的健康状态。
    不需要认证。
    
    Args:
        request: HTTP 请求
        
    Returns:
        HealthResponse
    """
    model_router = get_model_router(request)
    start_time = get_start_time(request)
    version = get_version(request)
    
    uptime_seconds = time.time() - start_time
    
    backends: List[BackendHealth] = []
    healthy_count = 0
    
    if model_router:
        # 获取所有后端状态
        backend_states = model_router.get_all_backend_states()
        
        for backend in model_router.config.backends:
            state = backend_states.get(backend.name)
            
            if state:
                is_healthy = state.health_status != BackendHealthStatus.UNHEALTHY
                error_rate = (
                    state.failed_requests / state.total_requests * 100
                    if state.total_requests > 0
                    else 0.0
                )
                
                if is_healthy:
                    healthy_count += 1
                
                backends.append(BackendHealth(
                    name=backend.name,
                    provider=backend.provider,
                    healthy=is_healthy,
                    status=state.health_status.value,
                    active_connections=state.active_connections,
                    total_requests=state.total_requests,
                    failed_requests=state.failed_requests,
                    error_rate=round(error_rate, 2),
                ))
            else:
                # 没有状态信息，假设健康
                healthy_count += 1
                backends.append(BackendHealth(
                    name=backend.name,
                    provider=backend.provider,
                    healthy=True,
                    status="unknown",
                    active_connections=0,
                    total_requests=0,
                    failed_requests=0,
                    error_rate=0.0,
                ))
    
    total_backends = len(backends)
    
    # 确定整体状态
    if total_backends == 0:
        overall_status = "unhealthy"
    elif healthy_count == total_backends:
        overall_status = "healthy"
    elif healthy_count > 0:
        overall_status = "degraded"
    else:
        overall_status = "unhealthy"
    
    return HealthResponse(
        status=overall_status,
        version=version,
        uptime_seconds=round(uptime_seconds, 2),
        backends=backends,
        total_backends=total_backends,
        healthy_backends=healthy_count,
    )


@router.get(
    "/health/live",
)
async def liveness_check():
    """存活检查端点
    
    简单的存活检查，用于 Kubernetes liveness probe。
    
    Returns:
        简单的 OK 响应
    """
    return {"status": "ok"}


@router.get(
    "/health/ready",
)
async def readiness_check(request: Request):
    """就绪检查端点
    
    检查服务是否准备好接收请求，用于 Kubernetes readiness probe。
    
    Args:
        request: HTTP 请求
        
    Returns:
        就绪状态
    """
    model_router = get_model_router(request)
    
    if model_router is None:
        return {"status": "not_ready", "reason": "Router not initialized"}
    
    # 检查是否有可用后端
    backend_states = model_router.get_all_backend_states()
    healthy_backends = sum(
        1 for state in backend_states.values()
        if state.health_status != BackendHealthStatus.UNHEALTHY
    )
    
    if healthy_backends == 0 and len(model_router.config.backends) > 0:
        return {"status": "not_ready", "reason": "No healthy backends"}
    
    return {"status": "ready"}


# =============================================================================
# 指标端点
# =============================================================================

@router.get(
    "/metrics",
    response_model=MetricsResponse,
)
async def get_metrics(request: Request):
    """获取指标
    
    返回 Prometheus 格式的指标数据。
    不需要认证。
    
    Args:
        request: HTTP 请求
        
    Returns:
        MetricsResponse
    """
    model_router = get_model_router(request)
    
    total_requests = 0
    total_success = 0
    total_failed = 0
    total_latency = 0.0
    latency_count = 0
    
    backends_metrics: Dict[str, Dict[str, float]] = {}
    
    if model_router:
        backend_states = model_router.get_all_backend_states()
        
        for backend_name, state in backend_states.items():
            total_requests += state.total_requests
            total_failed += state.failed_requests
            total_success += state.total_requests - state.failed_requests
            
            backends_metrics[backend_name] = {
                "requests_total": float(state.total_requests),
                "requests_failed": float(state.failed_requests),
                "requests_success": float(state.total_requests - state.failed_requests),
                "active_connections": float(state.active_connections),
                "error_rate": (
                    state.failed_requests / state.total_requests * 100
                    if state.total_requests > 0
                    else 0.0
                ),
                "healthy": 1.0 if state.health_status != BackendHealthStatus.UNHEALTHY else 0.0,
            }
    
    avg_latency = total_latency / latency_count if latency_count > 0 else 0.0
    
    return MetricsResponse(
        gateway_requests_total=total_requests,
        gateway_requests_success=total_success,
        gateway_requests_failed=total_failed,
        gateway_latency_avg_ms=round(avg_latency, 2),
        backends=backends_metrics,
    )


@router.get(
    "/metrics/prometheus",
)
async def get_prometheus_metrics(request: Request):
    """获取 Prometheus 格式的指标
    
    返回 Prometheus 文本格式的指标，可直接被 Prometheus 抓取。
    
    Args:
        request: HTTP 请求
        
    Returns:
        Prometheus 格式的指标文本
    """
    from fastapi.responses import PlainTextResponse
    
    model_router = get_model_router(request)
    start_time = get_start_time(request)
    version = get_version(request)
    
    lines = []
    
    # 网关信息
    lines.append(f'# HELP llm_gateway_info Gateway information')
    lines.append(f'# TYPE llm_gateway_info gauge')
    lines.append(f'llm_gateway_info{{version="{version}"}} 1')
    
    # 运行时间
    uptime = time.time() - start_time
    lines.append(f'# HELP llm_gateway_uptime_seconds Gateway uptime in seconds')
    lines.append(f'# TYPE llm_gateway_uptime_seconds counter')
    lines.append(f'llm_gateway_uptime_seconds {uptime:.2f}')
    
    if model_router:
        backend_states = model_router.get_all_backend_states()
        
        # 后端请求总数
        lines.append(f'# HELP llm_gateway_backend_requests_total Total requests per backend')
        lines.append(f'# TYPE llm_gateway_backend_requests_total counter')
        for backend_name, state in backend_states.items():
            lines.append(f'llm_gateway_backend_requests_total{{backend="{backend_name}"}} {state.total_requests}')
        
        # 后端失败请求数
        lines.append(f'# HELP llm_gateway_backend_requests_failed_total Failed requests per backend')
        lines.append(f'# TYPE llm_gateway_backend_requests_failed_total counter')
        for backend_name, state in backend_states.items():
            lines.append(f'llm_gateway_backend_requests_failed_total{{backend="{backend_name}"}} {state.failed_requests}')
        
        # 后端活跃连接数
        lines.append(f'# HELP llm_gateway_backend_active_connections Active connections per backend')
        lines.append(f'# TYPE llm_gateway_backend_active_connections gauge')
        for backend_name, state in backend_states.items():
            lines.append(f'llm_gateway_backend_active_connections{{backend="{backend_name}"}} {state.active_connections}')
        
        # 后端健康状态
        lines.append(f'# HELP llm_gateway_backend_healthy Backend health status (1=healthy, 0=unhealthy)')
        lines.append(f'# TYPE llm_gateway_backend_healthy gauge')
        for backend_name, state in backend_states.items():
            healthy = 1 if state.health_status != BackendHealthStatus.UNHEALTHY else 0
            lines.append(f'llm_gateway_backend_healthy{{backend="{backend_name}"}} {healthy}')
        
        # 后端错误率
        lines.append(f'# HELP llm_gateway_backend_error_rate Backend error rate percentage')
        lines.append(f'# TYPE llm_gateway_backend_error_rate gauge')
        for backend_name, state in backend_states.items():
            error_rate = (
                state.failed_requests / state.total_requests * 100
                if state.total_requests > 0
                else 0.0
            )
            lines.append(f'llm_gateway_backend_error_rate{{backend="{backend_name}"}} {error_rate:.2f}')
    
    return PlainTextResponse(
        content="\n".join(lines) + "\n",
        media_type="text/plain; version=0.0.4; charset=utf-8",
    )
