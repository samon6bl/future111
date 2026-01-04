"""
ConfigManager 单元测试

测试配置加载、环境变量覆盖和验证功能。
"""

import os
from pathlib import Path

import pytest

from llm_gateway.config import (
    ConfigManager,
    ConfigError,
    ConfigValidationError,
)
from llm_gateway.models import (
    LoadBalanceStrategy,
    ProxyType,
)


class TestConfigManagerLoad:
    """测试配置加载功能"""
    
    def test_load_from_yaml_file(self, sample_config_file: Path):
        """测试从 YAML 文件加载配置"""
        manager = ConfigManager()
        config = manager.load(sample_config_file)
        
        assert config.host == "0.0.0.0"
        assert config.port == 8080
        assert config.db_path == "test_gateway.db"
        assert config.log_level == "DEBUG"
    
    def test_load_proxy_config(self, sample_config_file: Path):
        """测试加载代理配置"""
        manager = ConfigManager()
        config = manager.load(sample_config_file)
        
        assert config.proxy.enabled is True
        assert config.proxy.type == ProxyType.SOCKS5
        assert config.proxy.host == "127.0.0.1"
        assert config.proxy.port == 1080
    
    def test_load_backends(self, sample_config_file: Path):
        """测试加载后端配置"""
        manager = ConfigManager()
        config = manager.load(sample_config_file)
        
        assert len(config.backends) == 2
        
        deepseek = config.get_backend_by_name("deepseek")
        assert deepseek is not None
        assert deepseek.provider == "deepseek"
        assert deepseek.api_key == "sk-test-key-123"
        assert "deepseek-chat" in deepseek.models
        assert deepseek.weight == 2
    
    def test_load_model_aliases(self, sample_config_file: Path):
        """测试加载模型别名"""
        manager = ConfigManager()
        config = manager.load(sample_config_file)
        
        assert len(config.model_aliases) == 1
        alias = config.model_aliases[0]
        assert alias.alias == "gpt-4"
        assert alias.target_model == "deepseek-chat"
        assert alias.target_backend == "deepseek"
    
    def test_load_rate_limits(self, sample_config_file: Path):
        """测试加载速率限制配置"""
        manager = ConfigManager()
        config = manager.load(sample_config_file)
        
        assert config.default_rate_limits.requests_per_minute == 100
        assert config.default_rate_limits.requests_per_day == 5000
        assert config.default_rate_limits.tokens_per_minute == 50000
        assert config.default_rate_limits.tokens_per_day == 500000
    
    def test_load_balance_strategy(self, sample_config_file: Path):
        """测试加载负载均衡策略"""
        manager = ConfigManager()
        config = manager.load(sample_config_file)
        
        assert config.load_balance_strategy == LoadBalanceStrategy.ROUND_ROBIN


class TestConfigManagerDefaults:
    """测试默认配置"""
    
    def test_default_config(self):
        """测试默认配置值"""
        manager = ConfigManager.default()
        config = manager.config
        
        assert config.host == "0.0.0.0"
        assert config.port == 8000
        assert config.db_path == "gateway.db"
        assert config.log_level == "INFO"
        assert config.proxy.enabled is False
        assert config.proxy.port == 1080
        assert len(config.backends) == 0
    
    def test_minimal_config_uses_defaults(self, minimal_config_file: Path):
        """测试最小配置使用默认值"""
        manager = ConfigManager()
        config = manager.load(minimal_config_file)
        
        # 应该使用默认值
        assert config.host == "0.0.0.0"
        assert config.port == 8000
        assert config.log_level == "INFO"
        assert config.proxy.enabled is False
        
        # 后端应该被加载
        assert len(config.backends) == 1


class TestConfigManagerEnvOverride:
    """测试环境变量覆盖"""
    
    def test_env_override_host(self, minimal_config_file: Path, env_cleanup):
        """测试环境变量覆盖 host"""
        os.environ["LLM_GATEWAY_HOST"] = "192.168.1.1"
        
        manager = ConfigManager()
        config = manager.load(minimal_config_file)
        
        assert config.host == "192.168.1.1"
    
    def test_env_override_port(self, minimal_config_file: Path, env_cleanup):
        """测试环境变量覆盖 port"""
        os.environ["LLM_GATEWAY_PORT"] = "9000"
        
        manager = ConfigManager()
        config = manager.load(minimal_config_file)
        
        assert config.port == 9000
    
    def test_env_override_proxy(self, minimal_config_file: Path, env_cleanup):
        """测试环境变量覆盖代理配置"""
        os.environ["LLM_GATEWAY_PROXY_ENABLED"] = "true"
        os.environ["LLM_GATEWAY_PROXY_HOST"] = "proxy.example.com"
        os.environ["LLM_GATEWAY_PROXY_PORT"] = "8888"
        
        manager = ConfigManager()
        config = manager.load(minimal_config_file)
        
        assert config.proxy.enabled is True
        assert config.proxy.host == "proxy.example.com"
        assert config.proxy.port == 8888
    
    def test_env_var_substitution_in_yaml(self, temp_config_dir: Path, env_cleanup):
        """测试 YAML 中的环境变量替换"""
        os.environ["MY_API_KEY"] = "sk-from-env"
        
        config_content = """
backends:
  - name: "test"
    provider: "openai"
    api_key: "${MY_API_KEY}"
    models:
      - "gpt-4"
"""
        config_path = temp_config_dir / "env_test.yaml"
        config_path.write_text(config_content, encoding="utf-8")
        
        manager = ConfigManager()
        config = manager.load(config_path)
        
        assert config.backends[0].api_key == "sk-from-env"
    
    def test_env_var_with_default(self, temp_config_dir: Path, env_cleanup):
        """测试带默认值的环境变量替换"""
        # 不设置环境变量，使用默认值
        config_content = """
backends:
  - name: "test"
    provider: "openai"
    api_key: "${MISSING_KEY:sk-default}"
    models:
      - "gpt-4"
"""
        config_path = temp_config_dir / "default_test.yaml"
        config_path.write_text(config_content, encoding="utf-8")
        
        manager = ConfigManager()
        config = manager.load(config_path)
        
        assert config.backends[0].api_key == "sk-default"


class TestConfigManagerValidation:
    """测试配置验证"""
    
    def test_invalid_port(self, temp_config_dir: Path):
        """测试无效端口号"""
        config_content = """
port: 99999
backends:
  - name: "test"
    provider: "openai"
    api_key: "sk-test"
    models: ["gpt-4"]
"""
        config_path = temp_config_dir / "invalid_port.yaml"
        config_path.write_text(config_content, encoding="utf-8")
        
        manager = ConfigManager()
        with pytest.raises(ConfigValidationError) as exc_info:
            manager.load(config_path)
        
        assert "Invalid port number" in str(exc_info.value)
    
    def test_invalid_log_level(self, temp_config_dir: Path):
        """测试无效日志级别"""
        config_content = """
log_level: "INVALID"
backends:
  - name: "test"
    provider: "openai"
    api_key: "sk-test"
    models: ["gpt-4"]
"""
        config_path = temp_config_dir / "invalid_log.yaml"
        config_path.write_text(config_content, encoding="utf-8")
        
        manager = ConfigManager()
        with pytest.raises(ConfigValidationError) as exc_info:
            manager.load(config_path)
        
        assert "Invalid log level" in str(exc_info.value)
    
    def test_missing_backend_name(self, temp_config_dir: Path):
        """测试缺少后端名称"""
        config_content = """
backends:
  - provider: "openai"
    api_key: "sk-test"
    models: ["gpt-4"]
"""
        config_path = temp_config_dir / "missing_name.yaml"
        config_path.write_text(config_content, encoding="utf-8")
        
        manager = ConfigManager()
        with pytest.raises(ConfigValidationError) as exc_info:
            manager.load(config_path)
        
        assert "name is required" in str(exc_info.value)
    
    def test_duplicate_backend_name(self, temp_config_dir: Path):
        """测试重复后端名称"""
        config_content = """
backends:
  - name: "test"
    provider: "openai"
    api_key: "sk-test1"
    models: ["gpt-4"]
  - name: "test"
    provider: "anthropic"
    api_key: "sk-test2"
    models: ["claude-3"]
"""
        config_path = temp_config_dir / "duplicate_name.yaml"
        config_path.write_text(config_content, encoding="utf-8")
        
        manager = ConfigManager()
        with pytest.raises(ConfigValidationError) as exc_info:
            manager.load(config_path)
        
        assert "duplicate backend name" in str(exc_info.value)
    
    def test_invalid_alias_target(self, temp_config_dir: Path):
        """测试无效的别名目标后端"""
        config_content = """
backends:
  - name: "test"
    provider: "openai"
    api_key: "sk-test"
    models: ["gpt-4"]

model_aliases:
  - alias: "my-model"
    target_model: "gpt-4"
    target_backend: "nonexistent"
"""
        config_path = temp_config_dir / "invalid_alias.yaml"
        config_path.write_text(config_content, encoding="utf-8")
        
        manager = ConfigManager()
        with pytest.raises(ConfigValidationError) as exc_info:
            manager.load(config_path)
        
        assert "does not exist in backends" in str(exc_info.value)
    
    def test_unresolved_env_var(self, temp_config_dir: Path, env_cleanup):
        """测试未解析的环境变量"""
        config_content = """
backends:
  - name: "test"
    provider: "openai"
    api_key: "${UNSET_VAR}"
    models: ["gpt-4"]
"""
        config_path = temp_config_dir / "unresolved_env.yaml"
        config_path.write_text(config_content, encoding="utf-8")
        
        manager = ConfigManager()
        with pytest.raises(ConfigValidationError) as exc_info:
            manager.load(config_path)
        
        assert "unresolved environment variable" in str(exc_info.value)


class TestConfigManagerErrors:
    """测试错误处理"""
    
    def test_file_not_found(self):
        """测试配置文件不存在"""
        manager = ConfigManager()
        with pytest.raises(ConfigError) as exc_info:
            manager.load("/nonexistent/path/config.yaml")
        
        assert "not found" in str(exc_info.value)
    
    def test_invalid_yaml(self, temp_config_dir: Path):
        """测试无效 YAML 格式"""
        config_path = temp_config_dir / "invalid.yaml"
        config_path.write_text("invalid: yaml: content:", encoding="utf-8")
        
        manager = ConfigManager()
        with pytest.raises(ConfigError) as exc_info:
            manager.load(config_path)
        
        assert "Invalid YAML format" in str(exc_info.value)


class TestConfigManagerFactoryMethods:
    """测试工厂方法"""
    
    def test_from_yaml(self, sample_config_file: Path):
        """测试 from_yaml 工厂方法"""
        manager = ConfigManager.from_yaml(sample_config_file)
        
        assert manager.config.port == 8080
        assert len(manager.config.backends) == 2
    
    def test_from_dict(self):
        """测试 from_dict 工厂方法"""
        config_dict = {
            "host": "localhost",
            "port": 9000,
            "backends": [
                {
                    "name": "test",
                    "provider": "openai",
                    "api_key": "sk-test",
                    "models": ["gpt-4"],
                }
            ],
        }
        
        manager = ConfigManager.from_dict(config_dict)
        
        assert manager.config.host == "localhost"
        assert manager.config.port == 9000
        assert len(manager.config.backends) == 1
    
    def test_reload(self, temp_config_dir: Path):
        """测试配置重新加载"""
        config_path = temp_config_dir / "reload_test.yaml"
        
        # 初始配置
        config_path.write_text("""
port: 8000
backends:
  - name: "test"
    provider: "openai"
    api_key: "sk-test"
    models: ["gpt-4"]
""", encoding="utf-8")
        
        manager = ConfigManager()
        config = manager.load(config_path)
        assert config.port == 8000
        
        # 修改配置文件
        config_path.write_text("""
port: 9000
backends:
  - name: "test"
    provider: "openai"
    api_key: "sk-test"
    models: ["gpt-4"]
""", encoding="utf-8")
        
        # 重新加载
        config = manager.reload()
        assert config.port == 9000
