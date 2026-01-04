"""
LiteLLM Gateway 配置管理

从 YAML 文件加载配置，支持环境变量覆盖敏感值，
提供配置验证和默认值。
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import yaml

from llm_gateway.models import (
    BackendConfig,
    GatewayConfig,
    LoadBalanceStrategy,
    ModelAlias,
    ProxyConfig,
    ProxyType,
    RateLimits,
)


class ConfigError(Exception):
    """配置错误异常"""
    pass


class ConfigValidationError(ConfigError):
    """配置验证错误"""
    
    def __init__(self, errors: List[str]):
        self.errors = errors
        message = "Configuration validation failed:\n" + "\n".join(f"  - {e}" for e in errors)
        super().__init__(message)


@dataclass
class ConfigManager:
    """配置管理器
    
    从 YAML 文件加载配置，支持环境变量覆盖。
    
    Attributes:
        config_path: 配置文件路径
        config: 加载的网关配置
    """
    config_path: Optional[Path] = None
    config: GatewayConfig = field(default_factory=GatewayConfig)
    
    # 环境变量前缀
    ENV_PREFIX = "LLM_GATEWAY_"
    
    # 环境变量映射（支持覆盖的配置项）
    ENV_MAPPINGS = {
        "HOST": "host",
        "PORT": "port",
        "DB_PATH": "db_path",
        "LOG_LEVEL": "log_level",
        "PROXY_HOST": "proxy.host",
        "PROXY_PORT": "proxy.port",
        "PROXY_ENABLED": "proxy.enabled",
    }
    
    def load(self, config_path: Optional[Union[str, Path]] = None) -> GatewayConfig:
        """加载配置
        
        Args:
            config_path: 配置文件路径，如果为 None 则使用默认配置
            
        Returns:
            加载的网关配置
            
        Raises:
            ConfigError: 配置文件不存在或格式错误
            ConfigValidationError: 配置验证失败
        """
        if config_path:
            self.config_path = Path(config_path)
            raw_config = self._load_yaml()
            self.config = self._parse_config(raw_config)
        else:
            # 使用默认配置
            self.config = GatewayConfig()
        
        # 应用环境变量覆盖
        self._apply_env_overrides()
        
        # 验证配置
        self._validate()
        
        return self.config
    
    def _load_yaml(self) -> Dict[str, Any]:
        """从 YAML 文件加载原始配置"""
        if not self.config_path or not self.config_path.exists():
            raise ConfigError(f"Configuration file not found: {self.config_path}")
        
        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                content = f.read()
                # 替换环境变量占位符 ${VAR_NAME} 或 ${VAR_NAME:default}
                content = self._substitute_env_vars(content)
                return yaml.safe_load(content) or {}
        except yaml.YAMLError as e:
            raise ConfigError(f"Invalid YAML format in {self.config_path}: {e}")
    
    def _substitute_env_vars(self, content: str) -> str:
        """替换配置内容中的环境变量占位符
        
        支持格式:
        - ${VAR_NAME} - 必须存在的环境变量
        - ${VAR_NAME:default} - 带默认值的环境变量
        """
        pattern = r'\$\{([^}:]+)(?::([^}]*))?\}'
        
        def replace(match):
            var_name = match.group(1)
            default_value = match.group(2)
            value = os.environ.get(var_name)
            
            if value is not None:
                return value
            elif default_value is not None:
                return default_value
            else:
                # 保留原始占位符，后续验证会报错
                return match.group(0)
        
        return re.sub(pattern, replace, content)
    
    def _parse_config(self, raw: Dict[str, Any]) -> GatewayConfig:
        """解析原始配置字典为 GatewayConfig"""
        # 解析代理配置
        proxy_raw = raw.get("proxy", {})
        proxy = self._parse_proxy_config(proxy_raw)
        
        # 解析后端配置
        backends_raw = raw.get("backends", [])
        backends = [self._parse_backend_config(b) for b in backends_raw]
        
        # 解析模型别名
        aliases_raw = raw.get("model_aliases", [])
        model_aliases = [self._parse_model_alias(a) for a in aliases_raw]
        
        # 解析默认速率限制
        rate_limits_raw = raw.get("default_rate_limits", {})
        default_rate_limits = self._parse_rate_limits(rate_limits_raw)
        
        # 解析负载均衡策略
        lb_strategy_str = raw.get("load_balance_strategy", "round_robin")
        try:
            load_balance_strategy = LoadBalanceStrategy(lb_strategy_str)
        except ValueError:
            load_balance_strategy = LoadBalanceStrategy.ROUND_ROBIN
        
        return GatewayConfig(
            host=raw.get("host", "0.0.0.0"),
            port=int(raw.get("port", 8000)),
            backends=backends,
            model_aliases=model_aliases,
            load_balance_strategy=load_balance_strategy,
            default_rate_limits=default_rate_limits,
            proxy=proxy,
            db_path=raw.get("db_path", "gateway.db"),
            log_level=raw.get("log_level", "INFO"),
            master_api_key=raw.get("api_key"),
        )
    
    def _parse_proxy_config(self, raw: Dict[str, Any]) -> ProxyConfig:
        """解析代理配置"""
        if not raw:
            return ProxyConfig()
        
        proxy_type_str = raw.get("type", "socks5")
        try:
            proxy_type = ProxyType(proxy_type_str)
        except ValueError:
            proxy_type = ProxyType.SOCKS5
        
        return ProxyConfig(
            enabled=bool(raw.get("enabled", False)),
            type=proxy_type,
            host=raw.get("host", "127.0.0.1"),
            port=int(raw.get("port", 1080)),
            username=raw.get("username"),
            password=raw.get("password"),
        )
    
    def _parse_backend_config(self, raw: Dict[str, Any]) -> BackendConfig:
        """解析后端配置"""
        proxy_raw = raw.get("proxy")
        proxy = self._parse_proxy_config(proxy_raw) if proxy_raw else None
        
        return BackendConfig(
            name=raw.get("name", ""),
            provider=raw.get("provider", ""),
            api_key=raw.get("api_key", ""),
            api_base=raw.get("api_base"),
            models=raw.get("models", []),
            weight=int(raw.get("weight", 1)),
            enabled=bool(raw.get("enabled", True)),
            proxy=proxy,
        )
    
    def _parse_model_alias(self, raw: Dict[str, Any]) -> ModelAlias:
        """解析模型别名"""
        return ModelAlias(
            alias=raw.get("alias", ""),
            target_model=raw.get("target_model", ""),
            target_backend=raw.get("target_backend", ""),
        )
    
    def _parse_rate_limits(self, raw: Dict[str, Any]) -> RateLimits:
        """解析速率限制配置"""
        if not raw:
            return RateLimits()
        
        return RateLimits(
            requests_per_minute=int(raw.get("requests_per_minute", 60)),
            requests_per_day=int(raw.get("requests_per_day", 10000)),
            tokens_per_minute=int(raw.get("tokens_per_minute", 100000)),
            tokens_per_day=int(raw.get("tokens_per_day", 1000000)),
        )
    
    def _apply_env_overrides(self) -> None:
        """应用环境变量覆盖"""
        for env_suffix, config_path in self.ENV_MAPPINGS.items():
            env_var = f"{self.ENV_PREFIX}{env_suffix}"
            value = os.environ.get(env_var)
            
            if value is not None:
                self._set_config_value(config_path, value)
        
        # 处理后端 API 密钥的环境变量覆盖
        # 格式: LLM_GATEWAY_BACKEND_{NAME}_API_KEY
        for backend in self.config.backends:
            env_var = f"{self.ENV_PREFIX}BACKEND_{backend.name.upper()}_API_KEY"
            value = os.environ.get(env_var)
            if value:
                backend.api_key = value
    
    def _set_config_value(self, path: str, value: str) -> None:
        """设置配置值
        
        Args:
            path: 配置路径，如 "host" 或 "proxy.host"
            value: 配置值
        """
        parts = path.split(".")
        
        if len(parts) == 1:
            # 顶级配置
            attr = parts[0]
            if hasattr(self.config, attr):
                current_value = getattr(self.config, attr)
                converted = self._convert_value(value, type(current_value))
                setattr(self.config, attr, converted)
        elif len(parts) == 2 and parts[0] == "proxy":
            # 代理配置
            attr = parts[1]
            if hasattr(self.config.proxy, attr):
                current_value = getattr(self.config.proxy, attr)
                converted = self._convert_value(value, type(current_value))
                setattr(self.config.proxy, attr, converted)
    
    def _convert_value(self, value: str, target_type: type) -> Any:
        """转换字符串值为目标类型"""
        if target_type == bool:
            return value.lower() in ("true", "1", "yes", "on")
        elif target_type == int:
            return int(value)
        elif target_type == float:
            return float(value)
        else:
            return value
    
    def _validate(self) -> None:
        """验证配置
        
        Raises:
            ConfigValidationError: 配置验证失败
        """
        errors: List[str] = []
        
        # 验证端口范围
        if not (1 <= self.config.port <= 65535):
            errors.append(f"Invalid port number: {self.config.port} (must be 1-65535)")
        
        # 验证日志级别
        valid_log_levels = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        if self.config.log_level.upper() not in valid_log_levels:
            errors.append(
                f"Invalid log level: {self.config.log_level} "
                f"(must be one of {', '.join(valid_log_levels)})"
            )
        
        # 验证后端配置
        backend_names = set()
        for i, backend in enumerate(self.config.backends):
            prefix = f"backends[{i}]"
            
            if not backend.name:
                errors.append(f"{prefix}: name is required")
            elif backend.name in backend_names:
                errors.append(f"{prefix}: duplicate backend name '{backend.name}'")
            else:
                backend_names.add(backend.name)
            
            if not backend.provider:
                errors.append(f"{prefix}: provider is required")
            
            if not backend.api_key:
                errors.append(f"{prefix}: api_key is required")
            elif backend.api_key.startswith("${"):
                # 环境变量未替换
                errors.append(
                    f"{prefix}: api_key contains unresolved environment variable: "
                    f"{backend.api_key}"
                )
            
            if backend.weight < 1:
                errors.append(f"{prefix}: weight must be >= 1")
        
        # 验证模型别名
        for i, alias in enumerate(self.config.model_aliases):
            prefix = f"model_aliases[{i}]"
            
            if not alias.alias:
                errors.append(f"{prefix}: alias is required")
            
            if not alias.target_model:
                errors.append(f"{prefix}: target_model is required")
            
            if not alias.target_backend:
                errors.append(f"{prefix}: target_backend is required")
            elif alias.target_backend not in backend_names:
                errors.append(
                    f"{prefix}: target_backend '{alias.target_backend}' "
                    f"does not exist in backends"
                )
        
        # 验证代理配置
        if self.config.proxy.enabled:
            if not (1 <= self.config.proxy.port <= 65535):
                errors.append(
                    f"Invalid proxy port: {self.config.proxy.port} (must be 1-65535)"
                )
        
        # 验证速率限制
        rl = self.config.default_rate_limits
        if rl.requests_per_minute < 1:
            errors.append("default_rate_limits.requests_per_minute must be >= 1")
        if rl.requests_per_day < 1:
            errors.append("default_rate_limits.requests_per_day must be >= 1")
        if rl.tokens_per_minute < 1:
            errors.append("default_rate_limits.tokens_per_minute must be >= 1")
        if rl.tokens_per_day < 1:
            errors.append("default_rate_limits.tokens_per_day must be >= 1")
        
        if errors:
            raise ConfigValidationError(errors)
    
    def reload(self) -> GatewayConfig:
        """重新加载配置
        
        Returns:
            重新加载的网关配置
        """
        return self.load(self.config_path)
    
    @classmethod
    def from_yaml(cls, config_path: Union[str, Path]) -> "ConfigManager":
        """从 YAML 文件创建配置管理器
        
        Args:
            config_path: 配置文件路径
            
        Returns:
            配置管理器实例
        """
        manager = cls()
        manager.load(config_path)
        return manager
    
    @classmethod
    def from_dict(cls, config_dict: Dict[str, Any]) -> "ConfigManager":
        """从字典创建配置管理器
        
        Args:
            config_dict: 配置字典
            
        Returns:
            配置管理器实例
        """
        manager = cls()
        manager.config = manager._parse_config(config_dict)
        manager._apply_env_overrides()
        manager._validate()
        return manager
    
    @classmethod
    def default(cls) -> "ConfigManager":
        """创建使用默认配置的管理器
        
        Returns:
            配置管理器实例
        """
        manager = cls()
        manager.config = GatewayConfig()
        return manager
