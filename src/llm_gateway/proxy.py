"""
LiteLLM Gateway 代理管理

管理 SOCKS5 代理配置，支持全局代理和按 Provider 代理，
创建带代理的 httpx 客户端。
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Dict, Optional

import httpx

from llm_gateway.models import (
    BackendConfig,
    GatewayConfig,
    ProxyConfig,
    ProxyType,
)


class ProxyError(Exception):
    """代理错误异常"""
    pass


class ProxyConnectionError(ProxyError):
    """代理连接错误"""
    
    def __init__(self, proxy_url: str, original_error: Exception):
        self.proxy_url = proxy_url
        self.original_error = original_error
        message = f"Failed to connect through proxy {proxy_url}: {original_error}"
        super().__init__(message)


@dataclass
class ProxyManager:
    """代理管理器
    
    管理 SOCKS5 代理配置，支持全局代理和按 Provider 代理。
    
    Attributes:
        config: 网关配置
        _clients: 缓存的 httpx 客户端（按 provider 名称）
    """
    config: GatewayConfig
    _clients: Dict[str, httpx.AsyncClient] = field(default_factory=dict, repr=False)
    
    # 环境变量名称
    ENV_HTTPS_PROXY = "HTTPS_PROXY"
    ENV_ALL_PROXY = "ALL_PROXY"
    ENV_HTTP_PROXY = "HTTP_PROXY"
    
    def __post_init__(self):
        """初始化后处理"""
        # 确保 _clients 是空字典
        if not isinstance(self._clients, dict):
            self._clients = {}
    
    @property
    def global_proxy(self) -> Optional[ProxyConfig]:
        """获取全局代理配置"""
        if self.config.proxy.enabled:
            return self.config.proxy
        return None
    
    @property
    def global_proxy_url(self) -> Optional[str]:
        """获取全局代理 URL"""
        proxy = self.global_proxy
        return proxy.url if proxy else None
    
    def get_proxy_for_provider(self, provider: str) -> Optional[str]:
        """获取指定 provider 的代理配置
        
        优先级：
        1. Provider 专用代理（在 backend 配置中）
        2. 全局代理（在 gateway 配置中）
        3. 环境变量代理（HTTPS_PROXY, ALL_PROXY）
        
        Args:
            provider: Provider 名称（如 "openai", "anthropic", "deepseek"）
            
        Returns:
            代理 URL，如果没有配置则返回 None
        """
        # 1. 查找 provider 专用代理
        backend = self._find_backend_by_provider(provider)
        if backend and backend.proxy and backend.proxy.enabled:
            return backend.proxy.url
        
        # 2. 使用全局代理
        if self.global_proxy:
            return self.global_proxy_url
        
        # 3. 检查环境变量
        return self._get_env_proxy()
    
    def get_proxy_for_backend(self, backend_name: str) -> Optional[str]:
        """获取指定后端的代理配置
        
        优先级：
        1. Backend 专用代理
        2. 全局代理
        3. 环境变量代理
        
        Args:
            backend_name: 后端名称
            
        Returns:
            代理 URL，如果没有配置则返回 None
        """
        # 1. 查找 backend 专用代理
        backend = self.config.get_backend_by_name(backend_name)
        if backend and backend.proxy and backend.proxy.enabled:
            return backend.proxy.url
        
        # 2. 使用全局代理
        if self.global_proxy:
            return self.global_proxy_url
        
        # 3. 检查环境变量
        return self._get_env_proxy()
    
    def _find_backend_by_provider(self, provider: str) -> Optional[BackendConfig]:
        """根据 provider 名称查找后端配置"""
        for backend in self.config.backends:
            if backend.provider == provider and backend.enabled:
                return backend
        return None
    
    def _get_env_proxy(self) -> Optional[str]:
        """从环境变量获取代理配置
        
        优先级：HTTPS_PROXY > ALL_PROXY > HTTP_PROXY
        """
        for env_var in [self.ENV_HTTPS_PROXY, self.ENV_ALL_PROXY, self.ENV_HTTP_PROXY]:
            proxy = os.environ.get(env_var) or os.environ.get(env_var.lower())
            if proxy:
                return proxy
        return None
    
    def create_httpx_client(
        self,
        provider: Optional[str] = None,
        backend_name: Optional[str] = None,
        timeout: float = 60.0,
    ) -> httpx.AsyncClient:
        """创建带代理的 httpx 异步客户端
        
        Args:
            provider: Provider 名称（用于查找代理配置）
            backend_name: 后端名称（优先于 provider）
            timeout: 请求超时时间（秒）
            
        Returns:
            配置了代理的 httpx.AsyncClient
        """
        # 确定代理 URL
        proxy_url: Optional[str] = None
        
        if backend_name:
            proxy_url = self.get_proxy_for_backend(backend_name)
        elif provider:
            proxy_url = self.get_proxy_for_provider(provider)
        else:
            # 使用全局代理或环境变量
            proxy_url = self.global_proxy_url or self._get_env_proxy()
        
        # 创建客户端
        return httpx.AsyncClient(
            proxy=proxy_url,
            timeout=httpx.Timeout(timeout),
            follow_redirects=True,
        )
    
    def create_sync_httpx_client(
        self,
        provider: Optional[str] = None,
        backend_name: Optional[str] = None,
        timeout: float = 60.0,
    ) -> httpx.Client:
        """创建带代理的 httpx 同步客户端
        
        Args:
            provider: Provider 名称（用于查找代理配置）
            backend_name: 后端名称（优先于 provider）
            timeout: 请求超时时间（秒）
            
        Returns:
            配置了代理的 httpx.Client
        """
        # 确定代理 URL
        proxy_url: Optional[str] = None
        
        if backend_name:
            proxy_url = self.get_proxy_for_backend(backend_name)
        elif provider:
            proxy_url = self.get_proxy_for_provider(provider)
        else:
            proxy_url = self.global_proxy_url or self._get_env_proxy()
        
        return httpx.Client(
            proxy=proxy_url,
            timeout=httpx.Timeout(timeout),
            follow_redirects=True,
        )
    
    async def get_or_create_client(
        self,
        backend_name: str,
        timeout: float = 60.0,
    ) -> httpx.AsyncClient:
        """获取或创建指定后端的 httpx 客户端（带缓存）
        
        Args:
            backend_name: 后端名称
            timeout: 请求超时时间（秒）
            
        Returns:
            配置了代理的 httpx.AsyncClient
        """
        if backend_name not in self._clients:
            self._clients[backend_name] = self.create_httpx_client(
                backend_name=backend_name,
                timeout=timeout,
            )
        return self._clients[backend_name]
    
    async def close_all_clients(self) -> None:
        """关闭所有缓存的客户端"""
        for client in self._clients.values():
            await client.aclose()
        self._clients.clear()
    
    async def close_client(self, backend_name: str) -> None:
        """关闭指定后端的客户端
        
        Args:
            backend_name: 后端名称
        """
        if backend_name in self._clients:
            await self._clients[backend_name].aclose()
            del self._clients[backend_name]
    
    def is_proxy_enabled(self) -> bool:
        """检查是否启用了任何代理
        
        Returns:
            如果全局代理、任何后端代理或环境变量代理启用，返回 True
        """
        # 检查全局代理
        if self.config.proxy.enabled:
            return True
        
        # 检查后端专用代理
        for backend in self.config.backends:
            if backend.proxy and backend.proxy.enabled:
                return True
        
        # 检查环境变量
        if self._get_env_proxy():
            return True
        
        return False
    
    def get_proxy_info(self) -> Dict[str, Optional[str]]:
        """获取所有代理配置信息
        
        Returns:
            包含全局代理和各后端代理的字典
        """
        info: Dict[str, Optional[str]] = {
            "global": self.global_proxy_url,
            "env": self._get_env_proxy(),
        }
        
        for backend in self.config.backends:
            if backend.proxy and backend.proxy.enabled:
                info[f"backend:{backend.name}"] = backend.proxy.url
            else:
                info[f"backend:{backend.name}"] = None
        
        return info
    
    @classmethod
    def from_config(cls, config: GatewayConfig) -> "ProxyManager":
        """从网关配置创建代理管理器
        
        Args:
            config: 网关配置
            
        Returns:
            代理管理器实例
        """
        return cls(config=config)
    
    @classmethod
    def with_default_proxy(
        cls,
        host: str = "127.0.0.1",
        port: int = 1080,
        proxy_type: ProxyType = ProxyType.SOCKS5,
    ) -> "ProxyManager":
        """创建使用默认代理配置的管理器
        
        Args:
            host: 代理主机地址
            port: 代理端口
            proxy_type: 代理类型
            
        Returns:
            代理管理器实例
        """
        proxy_config = ProxyConfig(
            enabled=True,
            type=proxy_type,
            host=host,
            port=port,
        )
        gateway_config = GatewayConfig(proxy=proxy_config)
        return cls(config=gateway_config)
