"""
LiteLLM Gateway 速率限制器

提供基于滑动窗口的速率限制功能，支持请求数和 token 数限制。
支持按 API key 配置不同的限制。
"""

from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field
from threading import Lock
from typing import Deque, Dict, Optional, Tuple

from llm_gateway.models import RateLimits


class RateLimitExceededError(Exception):
    """速率限制超出错误"""
    
    def __init__(self, message: str, limit_type: str, retry_after: float):
        """初始化速率限制错误
        
        Args:
            message: 错误消息
            limit_type: 限制类型（requests_per_minute, tokens_per_day 等）
            retry_after: 建议重试等待时间（秒）
        """
        super().__init__(message)
        self.limit_type = limit_type
        self.retry_after = retry_after


@dataclass
class RateLimitInfo:
    """速率限制信息
    
    用于返回当前速率限制状态，包含在响应头中。
    
    Attributes:
        requests_remaining_minute: 本分钟剩余请求数
        requests_remaining_day: 今日剩余请求数
        tokens_remaining_minute: 本分钟剩余 token 数
        tokens_remaining_day: 今日剩余 token 数
        reset_minute: 分钟窗口重置时间（Unix 时间戳）
        reset_day: 日窗口重置时间（Unix 时间戳）
    """
    requests_remaining_minute: int
    requests_remaining_day: int
    tokens_remaining_minute: int
    tokens_remaining_day: int
    reset_minute: float
    reset_day: float


@dataclass
class RateLimitResult:
    """速率限制检查结果
    
    Attributes:
        allowed: 是否允许请求
        info: 速率限制信息
        exceeded_type: 如果被拒绝，超出的限制类型
        retry_after: 如果被拒绝，建议重试等待时间（秒）
    """
    allowed: bool
    info: RateLimitInfo
    exceeded_type: Optional[str] = None
    retry_after: float = 0.0


@dataclass
class SlidingWindowCounter:
    """滑动窗口计数器
    
    使用 deque 存储时间戳，实现滑动窗口计数。
    
    Attributes:
        window_seconds: 窗口大小（秒）
        timestamps: 时间戳队列
        lock: 线程锁
    """
    window_seconds: float
    timestamps: Deque[float] = field(default_factory=deque)
    lock: Lock = field(default_factory=Lock)
    
    def __post_init__(self):
        """确保 timestamps 是 deque"""
        if not isinstance(self.timestamps, deque):
            self.timestamps = deque(self.timestamps)
    
    def _cleanup(self, now: float) -> None:
        """清理过期的时间戳
        
        Args:
            now: 当前时间戳
        """
        cutoff = now - self.window_seconds
        while self.timestamps and self.timestamps[0] < cutoff:
            self.timestamps.popleft()
    
    def count(self, now: Optional[float] = None) -> int:
        """获取当前窗口内的计数
        
        Args:
            now: 当前时间戳，默认使用 time.time()
            
        Returns:
            窗口内的计数
        """
        if now is None:
            now = time.time()
        
        with self.lock:
            self._cleanup(now)
            return len(self.timestamps)
    
    def add(self, count: int = 1, now: Optional[float] = None) -> int:
        """添加计数
        
        Args:
            count: 要添加的数量
            now: 当前时间戳，默认使用 time.time()
            
        Returns:
            添加后窗口内的总计数
        """
        if now is None:
            now = time.time()
        
        with self.lock:
            self._cleanup(now)
            for _ in range(count):
                self.timestamps.append(now)
            return len(self.timestamps)
    
    def reset_time(self, now: Optional[float] = None) -> float:
        """获取窗口重置时间
        
        Args:
            now: 当前时间戳，默认使用 time.time()
            
        Returns:
            窗口重置的 Unix 时间戳
        """
        if now is None:
            now = time.time()
        
        with self.lock:
            if not self.timestamps:
                return now + self.window_seconds
            return self.timestamps[0] + self.window_seconds


@dataclass
class TokenWindowCounter:
    """Token 滑动窗口计数器
    
    与 SlidingWindowCounter 类似，但存储 (timestamp, token_count) 元组。
    
    Attributes:
        window_seconds: 窗口大小（秒）
        records: (时间戳, token数) 记录队列
        lock: 线程锁
    """
    window_seconds: float
    records: Deque[Tuple[float, int]] = field(default_factory=deque)
    lock: Lock = field(default_factory=Lock)
    
    def __post_init__(self):
        """确保 records 是 deque"""
        if not isinstance(self.records, deque):
            self.records = deque(self.records)
    
    def _cleanup(self, now: float) -> None:
        """清理过期的记录
        
        Args:
            now: 当前时间戳
        """
        cutoff = now - self.window_seconds
        while self.records and self.records[0][0] < cutoff:
            self.records.popleft()
    
    def count(self, now: Optional[float] = None) -> int:
        """获取当前窗口内的 token 总数
        
        Args:
            now: 当前时间戳，默认使用 time.time()
            
        Returns:
            窗口内的 token 总数
        """
        if now is None:
            now = time.time()
        
        with self.lock:
            self._cleanup(now)
            return sum(tokens for _, tokens in self.records)
    
    def add(self, tokens: int, now: Optional[float] = None) -> int:
        """添加 token 计数
        
        Args:
            tokens: 要添加的 token 数
            now: 当前时间戳，默认使用 time.time()
            
        Returns:
            添加后窗口内的 token 总数
        """
        if now is None:
            now = time.time()
        
        with self.lock:
            self._cleanup(now)
            self.records.append((now, tokens))
            return sum(t for _, t in self.records)
    
    def reset_time(self, now: Optional[float] = None) -> float:
        """获取窗口重置时间
        
        Args:
            now: 当前时间戳，默认使用 time.time()
            
        Returns:
            窗口重置的 Unix 时间戳
        """
        if now is None:
            now = time.time()
        
        with self.lock:
            if not self.records:
                return now + self.window_seconds
            return self.records[0][0] + self.window_seconds



@dataclass
class KeyRateLimitState:
    """单个 API Key 的速率限制状态
    
    Attributes:
        requests_minute: 每分钟请求计数器
        requests_day: 每天请求计数器
        tokens_minute: 每分钟 token 计数器
        tokens_day: 每天 token 计数器
    """
    requests_minute: SlidingWindowCounter = field(
        default_factory=lambda: SlidingWindowCounter(window_seconds=60.0)
    )
    requests_day: SlidingWindowCounter = field(
        default_factory=lambda: SlidingWindowCounter(window_seconds=86400.0)
    )
    tokens_minute: TokenWindowCounter = field(
        default_factory=lambda: TokenWindowCounter(window_seconds=60.0)
    )
    tokens_day: TokenWindowCounter = field(
        default_factory=lambda: TokenWindowCounter(window_seconds=86400.0)
    )


class RateLimiter:
    """速率限制器
    
    基于滑动窗口的速率限制实现，支持：
    - 每分钟/每天请求数限制
    - 每分钟/每天 token 数限制
    - 按 API key 配置不同限制
    
    Attributes:
        default_limits: 默认速率限制配置
        key_limits: 按 API key 的自定义限制配置
        _states: 各 API key 的速率限制状态
        _lock: 全局锁
    """
    
    # 窗口大小常量
    MINUTE_SECONDS = 60.0
    DAY_SECONDS = 86400.0
    
    def __init__(
        self,
        default_limits: Optional[RateLimits] = None,
        key_limits: Optional[Dict[str, RateLimits]] = None,
    ):
        """初始化速率限制器
        
        Args:
            default_limits: 默认速率限制配置
            key_limits: 按 API key 的自定义限制配置
        """
        self.default_limits = default_limits or RateLimits()
        self.key_limits: Dict[str, RateLimits] = key_limits or {}
        self._states: Dict[str, KeyRateLimitState] = {}
        self._lock = Lock()
    
    def _get_state(self, api_key_id: str) -> KeyRateLimitState:
        """获取或创建 API key 的速率限制状态
        
        Args:
            api_key_id: API 密钥 ID
            
        Returns:
            KeyRateLimitState 实例
        """
        with self._lock:
            if api_key_id not in self._states:
                self._states[api_key_id] = KeyRateLimitState()
            return self._states[api_key_id]
    
    def get_limits(self, api_key_id: str) -> RateLimits:
        """获取 API key 的速率限制配置
        
        Args:
            api_key_id: API 密钥 ID
            
        Returns:
            RateLimits 配置
        """
        return self.key_limits.get(api_key_id, self.default_limits)
    
    def set_key_limits(self, api_key_id: str, limits: RateLimits) -> None:
        """设置 API key 的自定义速率限制
        
        Args:
            api_key_id: API 密钥 ID
            limits: 速率限制配置
        """
        self.key_limits[api_key_id] = limits
    
    def remove_key_limits(self, api_key_id: str) -> bool:
        """移除 API key 的自定义速率限制，恢复使用默认限制
        
        Args:
            api_key_id: API 密钥 ID
            
        Returns:
            是否成功移除（如果不存在返回 False）
        """
        if api_key_id in self.key_limits:
            del self.key_limits[api_key_id]
            return True
        return False
    
    def check_limit(
        self,
        api_key_id: str,
        now: Optional[float] = None,
    ) -> RateLimitResult:
        """检查是否超过速率限制（仅检查请求数）
        
        Args:
            api_key_id: API 密钥 ID
            now: 当前时间戳，默认使用 time.time()
            
        Returns:
            RateLimitResult 检查结果
        """
        if now is None:
            now = time.time()
        
        state = self._get_state(api_key_id)
        limits = self.get_limits(api_key_id)
        
        # 获取当前计数
        requests_minute = state.requests_minute.count(now)
        requests_day = state.requests_day.count(now)
        tokens_minute = state.tokens_minute.count(now)
        tokens_day = state.tokens_day.count(now)
        
        # 计算剩余配额
        info = RateLimitInfo(
            requests_remaining_minute=max(0, limits.requests_per_minute - requests_minute),
            requests_remaining_day=max(0, limits.requests_per_day - requests_day),
            tokens_remaining_minute=max(0, limits.tokens_per_minute - tokens_minute),
            tokens_remaining_day=max(0, limits.tokens_per_day - tokens_day),
            reset_minute=state.requests_minute.reset_time(now),
            reset_day=state.requests_day.reset_time(now),
        )
        
        # 检查请求数限制
        if requests_minute >= limits.requests_per_minute:
            retry_after = state.requests_minute.reset_time(now) - now
            return RateLimitResult(
                allowed=False,
                info=info,
                exceeded_type="requests_per_minute",
                retry_after=max(0, retry_after),
            )
        
        if requests_day >= limits.requests_per_day:
            retry_after = state.requests_day.reset_time(now) - now
            return RateLimitResult(
                allowed=False,
                info=info,
                exceeded_type="requests_per_day",
                retry_after=max(0, retry_after),
            )
        
        return RateLimitResult(allowed=True, info=info)
    
    def check_token_limit(
        self,
        api_key_id: str,
        tokens: int,
        now: Optional[float] = None,
    ) -> RateLimitResult:
        """检查 token 数是否会超过限制
        
        Args:
            api_key_id: API 密钥 ID
            tokens: 预计使用的 token 数
            now: 当前时间戳，默认使用 time.time()
            
        Returns:
            RateLimitResult 检查结果
        """
        if now is None:
            now = time.time()
        
        state = self._get_state(api_key_id)
        limits = self.get_limits(api_key_id)
        
        # 获取当前计数
        requests_minute = state.requests_minute.count(now)
        requests_day = state.requests_day.count(now)
        tokens_minute = state.tokens_minute.count(now)
        tokens_day = state.tokens_day.count(now)
        
        # 计算剩余配额
        info = RateLimitInfo(
            requests_remaining_minute=max(0, limits.requests_per_minute - requests_minute),
            requests_remaining_day=max(0, limits.requests_per_day - requests_day),
            tokens_remaining_minute=max(0, limits.tokens_per_minute - tokens_minute),
            tokens_remaining_day=max(0, limits.tokens_per_day - tokens_day),
            reset_minute=state.tokens_minute.reset_time(now),
            reset_day=state.tokens_day.reset_time(now),
        )
        
        # 检查 token 限制
        if tokens_minute + tokens > limits.tokens_per_minute:
            retry_after = state.tokens_minute.reset_time(now) - now
            return RateLimitResult(
                allowed=False,
                info=info,
                exceeded_type="tokens_per_minute",
                retry_after=max(0, retry_after),
            )
        
        if tokens_day + tokens > limits.tokens_per_day:
            retry_after = state.tokens_day.reset_time(now) - now
            return RateLimitResult(
                allowed=False,
                info=info,
                exceeded_type="tokens_per_day",
                retry_after=max(0, retry_after),
            )
        
        return RateLimitResult(allowed=True, info=info)
    
    def record_request(
        self,
        api_key_id: str,
        now: Optional[float] = None,
    ) -> None:
        """记录一次请求
        
        Args:
            api_key_id: API 密钥 ID
            now: 当前时间戳，默认使用 time.time()
        """
        if now is None:
            now = time.time()
        
        state = self._get_state(api_key_id)
        state.requests_minute.add(1, now)
        state.requests_day.add(1, now)
    
    def record_usage(
        self,
        api_key_id: str,
        tokens: int,
        now: Optional[float] = None,
    ) -> None:
        """记录 token 使用量
        
        Args:
            api_key_id: API 密钥 ID
            tokens: 使用的 token 数
            now: 当前时间戳，默认使用 time.time()
        """
        if now is None:
            now = time.time()
        
        state = self._get_state(api_key_id)
        state.tokens_minute.add(tokens, now)
        state.tokens_day.add(tokens, now)
    
    def get_remaining(self, api_key_id: str, now: Optional[float] = None) -> RateLimitInfo:
        """获取剩余配额信息
        
        Args:
            api_key_id: API 密钥 ID
            now: 当前时间戳，默认使用 time.time()
            
        Returns:
            RateLimitInfo 剩余配额信息
        """
        if now is None:
            now = time.time()
        
        state = self._get_state(api_key_id)
        limits = self.get_limits(api_key_id)
        
        # 获取当前计数
        requests_minute = state.requests_minute.count(now)
        requests_day = state.requests_day.count(now)
        tokens_minute = state.tokens_minute.count(now)
        tokens_day = state.tokens_day.count(now)
        
        return RateLimitInfo(
            requests_remaining_minute=max(0, limits.requests_per_minute - requests_minute),
            requests_remaining_day=max(0, limits.requests_per_day - requests_day),
            tokens_remaining_minute=max(0, limits.tokens_per_minute - tokens_minute),
            tokens_remaining_day=max(0, limits.tokens_per_day - tokens_day),
            reset_minute=state.requests_minute.reset_time(now),
            reset_day=state.requests_day.reset_time(now),
        )
    
    def reset_key(self, api_key_id: str) -> bool:
        """重置 API key 的速率限制状态
        
        Args:
            api_key_id: API 密钥 ID
            
        Returns:
            是否成功重置（如果不存在返回 False）
        """
        with self._lock:
            if api_key_id in self._states:
                del self._states[api_key_id]
                return True
            return False
    
    def get_rate_limit_headers(self, info: RateLimitInfo) -> Dict[str, str]:
        """生成速率限制响应头
        
        Args:
            info: 速率限制信息
            
        Returns:
            响应头字典
        """
        return {
            "X-RateLimit-Limit-Requests-Minute": str(
                self.default_limits.requests_per_minute
            ),
            "X-RateLimit-Remaining-Requests-Minute": str(
                info.requests_remaining_minute
            ),
            "X-RateLimit-Limit-Requests-Day": str(
                self.default_limits.requests_per_day
            ),
            "X-RateLimit-Remaining-Requests-Day": str(
                info.requests_remaining_day
            ),
            "X-RateLimit-Limit-Tokens-Minute": str(
                self.default_limits.tokens_per_minute
            ),
            "X-RateLimit-Remaining-Tokens-Minute": str(
                info.tokens_remaining_minute
            ),
            "X-RateLimit-Limit-Tokens-Day": str(
                self.default_limits.tokens_per_day
            ),
            "X-RateLimit-Remaining-Tokens-Day": str(
                info.tokens_remaining_day
            ),
            "X-RateLimit-Reset-Minute": str(int(info.reset_minute)),
            "X-RateLimit-Reset-Day": str(int(info.reset_day)),
        }
