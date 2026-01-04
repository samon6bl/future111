"""
LiteLLM Gateway 核心数据模型

使用 dataclass 和 Enum 定义配置和数据结构。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Dict, List, Optional
import uuid


class LoadBalanceStrategy(Enum):
    """负载均衡策略"""
    ROUND_ROBIN = "round_robin"
    LEAST_CONNECTIONS = "least_connections"
    RANDOM = "random"


class ProxyType(Enum):
    """代理类型"""
    SOCKS5 = "socks5"
    HTTP = "http"
    HTTPS = "https"


@dataclass
class ProxyConfig:
    """代理配置
    
    Attributes:
        enabled: 是否启用代理
        type: 代理类型（SOCKS5/HTTP/HTTPS）
        host: 代理主机地址
        port: 代理端口
        username: 代理认证用户名（可选）
        password: 代理认证密码（可选）
    """
    enabled: bool = False
    type: ProxyType = ProxyType.SOCKS5
    host: str = "127.0.0.1"
    port: int = 1080
    username: Optional[str] = None
    password: Optional[str] = None
    
    @property
    def url(self) -> str:
        """获取代理 URL"""
        if self.username and self.password:
            return f"{self.type.value}://{self.username}:{self.password}@{self.host}:{self.port}"
        return f"{self.type.value}://{self.host}:{self.port}"


@dataclass
class BackendConfig:
    """后端配置
    
    Attributes:
        name: 后端名称（唯一标识）
        provider: LLM 服务提供商（openai, anthropic, deepseek 等）
        api_key: API 密钥
        api_base: API 基础 URL（可选）
        models: 支持的模型列表
        weight: 负载均衡权重
        enabled: 是否启用
        proxy: 后端专用代理配置（可选）
    """
    name: str
    provider: str
    api_key: str
    api_base: Optional[str] = None
    models: List[str] = field(default_factory=list)
    weight: int = 1
    enabled: bool = True
    proxy: Optional[ProxyConfig] = None


@dataclass
class ModelAlias:
    """模型别名
    
    Attributes:
        alias: 别名（客户端使用的名称）
        target_model: 目标模型名称
        target_backend: 目标后端名称
    """
    alias: str
    target_model: str
    target_backend: str


@dataclass
class RateLimits:
    """速率限制配置
    
    Attributes:
        requests_per_minute: 每分钟请求数限制
        requests_per_day: 每天请求数限制
        tokens_per_minute: 每分钟 token 数限制
        tokens_per_day: 每天 token 数限制
    """
    requests_per_minute: int = 60
    requests_per_day: int = 10000
    tokens_per_minute: int = 100000
    tokens_per_day: int = 1000000


@dataclass
class APIKeyInfo:
    """API 密钥信息
    
    Attributes:
        key_id: 密钥唯一标识
        name: 密钥名称（描述性名称）
        key_hash: 密钥哈希值（存储用）
        permissions: 权限列表
        rate_limits: 速率限制配置
        created_at: 创建时间
        last_used_at: 最后使用时间
        enabled: 是否启用
    """
    key_id: str
    name: str
    key_hash: str
    permissions: List[str]
    rate_limits: RateLimits
    created_at: datetime
    last_used_at: Optional[datetime] = None
    enabled: bool = True
    
    @staticmethod
    def generate_key_id() -> str:
        """生成唯一密钥 ID"""
        return str(uuid.uuid4())


@dataclass
class UsageRecord:
    """使用量记录
    
    Attributes:
        id: 记录唯一标识
        api_key_id: API 密钥 ID
        model: 使用的模型名称
        input_tokens: 输入 token 数
        output_tokens: 输出 token 数
        total_tokens: 总 token 数
        latency_ms: 请求延迟（毫秒）
        timestamp: 记录时间戳
        success: 请求是否成功
        error_message: 错误信息（如果失败）
    """
    id: str
    api_key_id: str
    model: str
    input_tokens: int
    output_tokens: int
    total_tokens: int
    latency_ms: float
    timestamp: datetime
    success: bool
    error_message: Optional[str] = None
    
    @staticmethod
    def generate_id() -> str:
        """生成唯一记录 ID"""
        return str(uuid.uuid4())


@dataclass
class GatewayConfig:
    """网关总配置
    
    Attributes:
        host: 服务监听地址
        port: 服务监听端口
        backends: 后端配置列表
        model_aliases: 模型别名列表
        load_balance_strategy: 负载均衡策略
        default_rate_limits: 默认速率限制
        proxy: 全局代理配置
        db_path: 数据库文件路径
        log_level: 日志级别
        master_api_key: 主 API 密钥（可选，用于管理端点认证）
    """
    host: str = "0.0.0.0"
    port: int = 8000
    backends: List[BackendConfig] = field(default_factory=list)
    model_aliases: List[ModelAlias] = field(default_factory=list)
    load_balance_strategy: LoadBalanceStrategy = LoadBalanceStrategy.ROUND_ROBIN
    default_rate_limits: RateLimits = field(default_factory=RateLimits)
    proxy: ProxyConfig = field(default_factory=ProxyConfig)
    db_path: str = "gateway.db"
    log_level: str = "INFO"
    master_api_key: Optional[str] = None
    
    def get_backend_by_name(self, name: str) -> Optional[BackendConfig]:
        """根据名称获取后端配置"""
        for backend in self.backends:
            if backend.name == name:
                return backend
        return None
    
    def get_backends_for_model(self, model: str) -> List[BackendConfig]:
        """获取支持指定模型的所有后端"""
        return [
            backend for backend in self.backends
            if backend.enabled and model in backend.models
        ]
    
    def resolve_alias(self, model: str) -> tuple[str, Optional[str]]:
        """解析模型别名
        
        Returns:
            (target_model, target_backend) 元组
            如果没有别名，返回 (model, None)
        """
        for alias in self.model_aliases:
            if alias.alias == model:
                return alias.target_model, alias.target_backend
        return model, None
