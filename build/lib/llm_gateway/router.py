"""
LiteLLM Gateway 模型路由器

根据配置将请求路由到不同的后端 LLM 提供商，
支持模型别名解析、负载均衡和故障转移。
"""

from __future__ import annotations

import asyncio
import random
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set
from enum import Enum

from llm_gateway.models import (
    BackendConfig,
    GatewayConfig,
    LoadBalanceStrategy,
    ModelAlias,
)


class RouterError(Exception):
    """路由器错误异常"""
    pass


class NoBackendAvailableError(RouterError):
    """没有可用后端错误"""
    
    def __init__(self, model: str, reason: str = ""):
        self.model = model
        self.reason = reason
        message = f"No backend available for model '{model}'"
        if reason:
            message += f": {reason}"
        super().__init__(message)


class BackendNotFoundError(RouterError):
    """后端不存在错误"""
    
    def __init__(self, backend_name: str):
        self.backend_name = backend_name
        super().__init__(f"Backend '{backend_name}' not found")


class ModelNotFoundError(RouterError):
    """模型不存在错误"""
    
    def __init__(self, model: str):
        self.model = model
        super().__init__(f"Model '{model}' not found in any backend")


class BackendHealthStatus(Enum):
    """后端健康状态"""
    HEALTHY = "healthy"
    UNHEALTHY = "unhealthy"
    UNKNOWN = "unknown"


@dataclass
class BackendState:
    """后端状态
    
    Attributes:
        name: 后端名称
        health_status: 健康状态
        active_connections: 当前活跃连接数
        total_requests: 总请求数
        failed_requests: 失败请求数
        last_check_time: 最后健康检查时间
        last_failure_time: 最后失败时间
        consecutive_failures: 连续失败次数
    """
    name: str
    health_status: BackendHealthStatus = BackendHealthStatus.UNKNOWN
    active_connections: int = 0
    total_requests: int = 0
    failed_requests: int = 0
    last_check_time: float = 0.0
    last_failure_time: float = 0.0
    consecutive_failures: int = 0
    
    # 健康检查配置
    MAX_CONSECUTIVE_FAILURES: int = 3
    RECOVERY_TIME_SECONDS: float = 60.0
    
    def is_available(self) -> bool:
        """检查后端是否可用"""
        if self.health_status == BackendHealthStatus.UNHEALTHY:
            # 检查是否已过恢复时间
            if time.time() - self.last_failure_time > self.RECOVERY_TIME_SECONDS:
                return True  # 允许重试
            return False
        return True
    
    def record_success(self) -> None:
        """记录成功请求"""
        self.total_requests += 1
        self.consecutive_failures = 0
        self.health_status = BackendHealthStatus.HEALTHY
    
    def record_failure(self) -> None:
        """记录失败请求"""
        self.total_requests += 1
        self.failed_requests += 1
        self.consecutive_failures += 1
        self.last_failure_time = time.time()
        
        if self.consecutive_failures >= self.MAX_CONSECUTIVE_FAILURES:
            self.health_status = BackendHealthStatus.UNHEALTHY
    
    def increment_connections(self) -> None:
        """增加活跃连接数"""
        self.active_connections += 1
    
    def decrement_connections(self) -> None:
        """减少活跃连接数"""
        if self.active_connections > 0:
            self.active_connections -= 1


@dataclass
class RouteResult:
    """路由结果
    
    Attributes:
        backend: 选中的后端配置
        model: 实际使用的模型名称（别名解析后）
        original_model: 原始请求的模型名称
        is_alias: 是否使用了别名
        is_failover: 是否是故障转移
    """
    backend: BackendConfig
    model: str
    original_model: str
    is_alias: bool = False
    is_failover: bool = False



@dataclass
class ModelRouter:
    """模型路由器
    
    根据配置将请求路由到适当的后端，支持：
    - 模型别名解析
    - 负载均衡（round-robin, least-connections, random）
    - 故障转移
    - 后端健康状态追踪
    
    Attributes:
        config: 网关配置
        _backend_states: 后端状态字典
        _round_robin_counters: Round-robin 计数器（按模型）
        _lock: 异步锁（用于线程安全）
    """
    config: GatewayConfig
    _backend_states: Dict[str, BackendState] = field(default_factory=dict, repr=False)
    _round_robin_counters: Dict[str, int] = field(default_factory=dict, repr=False)
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock, repr=False)
    
    def __post_init__(self):
        """初始化后端状态"""
        for backend in self.config.backends:
            if backend.name not in self._backend_states:
                self._backend_states[backend.name] = BackendState(name=backend.name)
    
    def resolve_model(self, model: str) -> tuple[str, Optional[str], bool]:
        """解析模型别名
        
        Args:
            model: 请求的模型名称（可能是别名）
            
        Returns:
            (target_model, target_backend, is_alias) 元组
            - target_model: 实际模型名称
            - target_backend: 指定的后端名称（如果有）
            - is_alias: 是否使用了别名
        """
        for alias in self.config.model_aliases:
            if alias.alias == model:
                return alias.target_model, alias.target_backend, True
        return model, None, False
    
    def get_backends_for_model(self, model: str) -> List[BackendConfig]:
        """获取支持指定模型的所有可用后端
        
        Args:
            model: 模型名称
            
        Returns:
            支持该模型的后端列表（已过滤禁用和不健康的后端）
        """
        backends = []
        for backend in self.config.backends:
            if not backend.enabled:
                continue
            if model not in backend.models:
                continue
            
            # 检查后端健康状态
            state = self._backend_states.get(backend.name)
            if state and not state.is_available():
                continue
            
            backends.append(backend)
        
        return backends
    
    def _select_backend_round_robin(
        self,
        backends: List[BackendConfig],
        model: str,
    ) -> BackendConfig:
        """Round-robin 负载均衡选择后端
        
        Args:
            backends: 可用后端列表
            model: 模型名称（用于计数器）
            
        Returns:
            选中的后端
        """
        if model not in self._round_robin_counters:
            self._round_robin_counters[model] = 0
        
        # 考虑权重的 round-robin
        weighted_backends = []
        for backend in backends:
            weighted_backends.extend([backend] * backend.weight)
        
        if not weighted_backends:
            weighted_backends = backends
        
        index = self._round_robin_counters[model] % len(weighted_backends)
        self._round_robin_counters[model] += 1
        
        return weighted_backends[index]
    
    def _select_backend_least_connections(
        self,
        backends: List[BackendConfig],
    ) -> BackendConfig:
        """Least-connections 负载均衡选择后端
        
        选择当前活跃连接数最少的后端，考虑权重。
        
        Args:
            backends: 可用后端列表
            
        Returns:
            选中的后端
        """
        min_score = float('inf')
        selected = backends[0]
        
        for backend in backends:
            state = self._backend_states.get(backend.name)
            connections = state.active_connections if state else 0
            # 分数 = 连接数 / 权重（权重越高，分数越低）
            score = connections / backend.weight
            
            if score < min_score:
                min_score = score
                selected = backend
        
        return selected
    
    def _select_backend_random(
        self,
        backends: List[BackendConfig],
    ) -> BackendConfig:
        """随机负载均衡选择后端
        
        根据权重随机选择后端。
        
        Args:
            backends: 可用后端列表
            
        Returns:
            选中的后端
        """
        # 构建权重列表
        weights = [backend.weight for backend in backends]
        total_weight = sum(weights)
        
        # 随机选择
        r = random.uniform(0, total_weight)
        cumulative = 0
        
        for backend, weight in zip(backends, weights):
            cumulative += weight
            if r <= cumulative:
                return backend
        
        return backends[-1]
    
    def _select_backend(
        self,
        backends: List[BackendConfig],
        model: str,
    ) -> BackendConfig:
        """根据负载均衡策略选择后端
        
        Args:
            backends: 可用后端列表
            model: 模型名称
            
        Returns:
            选中的后端
        """
        if len(backends) == 1:
            return backends[0]
        
        strategy = self.config.load_balance_strategy
        
        if strategy == LoadBalanceStrategy.ROUND_ROBIN:
            return self._select_backend_round_robin(backends, model)
        elif strategy == LoadBalanceStrategy.LEAST_CONNECTIONS:
            return self._select_backend_least_connections(backends)
        elif strategy == LoadBalanceStrategy.RANDOM:
            return self._select_backend_random(backends)
        else:
            # 默认使用 round-robin
            return self._select_backend_round_robin(backends, model)
    
    async def route(self, model: str) -> RouteResult:
        """路由请求到适当的后端
        
        Args:
            model: 请求的模型名称
            
        Returns:
            路由结果
            
        Raises:
            NoBackendAvailableError: 没有可用后端
            ModelNotFoundError: 模型不存在
        """
        async with self._lock:
            # 1. 解析模型别名
            target_model, target_backend, is_alias = self.resolve_model(model)
            
            # 2. 如果指定了目标后端，直接使用
            if target_backend:
                backend = self.config.get_backend_by_name(target_backend)
                if not backend:
                    raise BackendNotFoundError(target_backend)
                if not backend.enabled:
                    raise NoBackendAvailableError(
                        model,
                        f"Target backend '{target_backend}' is disabled"
                    )
                
                # 检查后端健康状态
                state = self._backend_states.get(backend.name)
                if state and not state.is_available():
                    raise NoBackendAvailableError(
                        model,
                        f"Target backend '{target_backend}' is unhealthy"
                    )
                
                return RouteResult(
                    backend=backend,
                    model=target_model,
                    original_model=model,
                    is_alias=is_alias,
                )
            
            # 3. 获取支持该模型的所有可用后端
            backends = self.get_backends_for_model(target_model)
            
            if not backends:
                # 检查是否有后端支持该模型但不可用
                all_backends = [
                    b for b in self.config.backends
                    if target_model in b.models
                ]
                if all_backends:
                    raise NoBackendAvailableError(
                        model,
                        "All backends supporting this model are unavailable"
                    )
                raise ModelNotFoundError(model)
            
            # 4. 使用负载均衡策略选择后端
            selected = self._select_backend(backends, target_model)
            
            return RouteResult(
                backend=selected,
                model=target_model,
                original_model=model,
                is_alias=is_alias,
            )
    
    async def route_with_failover(
        self,
        model: str,
        excluded_backends: Optional[Set[str]] = None,
    ) -> RouteResult:
        """路由请求，支持故障转移
        
        如果首选后端不可用，尝试其他后端。
        
        Args:
            model: 请求的模型名称
            excluded_backends: 要排除的后端名称集合
            
        Returns:
            路由结果
            
        Raises:
            NoBackendAvailableError: 所有后端都不可用
        """
        excluded = excluded_backends or set()
        
        async with self._lock:
            # 解析模型别名
            target_model, target_backend, is_alias = self.resolve_model(model)
            
            # 获取所有可用后端
            all_backends = self.get_backends_for_model(target_model)
            
            # 过滤已排除的后端
            available_backends = [
                b for b in all_backends
                if b.name not in excluded
            ]
            
            if not available_backends:
                if excluded:
                    raise NoBackendAvailableError(
                        model,
                        f"All backends exhausted after failover (tried: {', '.join(excluded)})"
                    )
                raise NoBackendAvailableError(model, "No backends available")
            
            # 如果指定了目标后端且可用，优先使用
            if target_backend and target_backend not in excluded:
                backend = self.config.get_backend_by_name(target_backend)
                if backend and backend.enabled:
                    state = self._backend_states.get(backend.name)
                    if state and state.is_available():
                        return RouteResult(
                            backend=backend,
                            model=target_model,
                            original_model=model,
                            is_alias=is_alias,
                            is_failover=len(excluded) > 0,
                        )
            
            # 使用负载均衡选择后端
            selected = self._select_backend(available_backends, target_model)
            
            return RouteResult(
                backend=selected,
                model=target_model,
                original_model=model,
                is_alias=is_alias,
                is_failover=len(excluded) > 0,
            )
    
    def record_success(self, backend_name: str) -> None:
        """记录后端请求成功
        
        Args:
            backend_name: 后端名称
        """
        state = self._backend_states.get(backend_name)
        if state:
            state.record_success()
    
    def record_failure(self, backend_name: str) -> None:
        """记录后端请求失败
        
        Args:
            backend_name: 后端名称
        """
        state = self._backend_states.get(backend_name)
        if state:
            state.record_failure()
    
    def increment_connections(self, backend_name: str) -> None:
        """增加后端活跃连接数
        
        Args:
            backend_name: 后端名称
        """
        state = self._backend_states.get(backend_name)
        if state:
            state.increment_connections()
    
    def decrement_connections(self, backend_name: str) -> None:
        """减少后端活跃连接数
        
        Args:
            backend_name: 后端名称
        """
        state = self._backend_states.get(backend_name)
        if state:
            state.decrement_connections()
    
    def get_backend_state(self, backend_name: str) -> Optional[BackendState]:
        """获取后端状态
        
        Args:
            backend_name: 后端名称
            
        Returns:
            后端状态，如果不存在返回 None
        """
        return self._backend_states.get(backend_name)
    
    def get_all_backend_states(self) -> Dict[str, BackendState]:
        """获取所有后端状态
        
        Returns:
            后端状态字典
        """
        return dict(self._backend_states)
    
    def mark_backend_unhealthy(self, backend_name: str) -> None:
        """标记后端为不健康
        
        Args:
            backend_name: 后端名称
        """
        state = self._backend_states.get(backend_name)
        if state:
            state.health_status = BackendHealthStatus.UNHEALTHY
            state.last_failure_time = time.time()
    
    def mark_backend_healthy(self, backend_name: str) -> None:
        """标记后端为健康
        
        Args:
            backend_name: 后端名称
        """
        state = self._backend_states.get(backend_name)
        if state:
            state.health_status = BackendHealthStatus.HEALTHY
            state.consecutive_failures = 0
    
    def reset_backend_state(self, backend_name: str) -> None:
        """重置后端状态
        
        Args:
            backend_name: 后端名称
        """
        if backend_name in self._backend_states:
            self._backend_states[backend_name] = BackendState(name=backend_name)
    
    def reset_all_states(self) -> None:
        """重置所有后端状态"""
        for backend in self.config.backends:
            self._backend_states[backend.name] = BackendState(name=backend.name)
        self._round_robin_counters.clear()
    
    def list_available_models(self) -> List[str]:
        """列出所有可用模型
        
        Returns:
            可用模型列表（包括别名）
        """
        models: Set[str] = set()
        
        # 添加所有后端支持的模型
        for backend in self.config.backends:
            if backend.enabled:
                models.update(backend.models)
        
        # 添加所有别名
        for alias in self.config.model_aliases:
            models.add(alias.alias)
        
        return sorted(models)
    
    def get_model_info(self, model: str) -> Dict[str, Any]:
        """获取模型信息
        
        Args:
            model: 模型名称
            
        Returns:
            模型信息字典
        """
        target_model, target_backend, is_alias = self.resolve_model(model)
        backends = self.get_backends_for_model(target_model)
        
        return {
            "model": model,
            "target_model": target_model,
            "is_alias": is_alias,
            "target_backend": target_backend,
            "available_backends": [b.name for b in backends],
            "backend_count": len(backends),
        }
    
    @classmethod
    def from_config(cls, config: GatewayConfig) -> "ModelRouter":
        """从网关配置创建路由器
        
        Args:
            config: 网关配置
            
        Returns:
            路由器实例
        """
        return cls(config=config)
