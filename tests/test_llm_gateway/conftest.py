"""
LLM Gateway 测试 fixtures
"""

import os
import tempfile
from pathlib import Path
from typing import Generator

import pytest


@pytest.fixture
def temp_config_dir() -> Generator[Path, None, None]:
    """创建临时配置目录"""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


@pytest.fixture
def sample_config_yaml() -> str:
    """示例配置 YAML 内容"""
    return """
host: "0.0.0.0"
port: 8080
db_path: "test_gateway.db"
log_level: "DEBUG"

proxy:
  enabled: true
  type: "socks5"
  host: "127.0.0.1"
  port: 1080

backends:
  - name: "deepseek"
    provider: "deepseek"
    api_key: "sk-test-key-123"
    api_base: "https://api.deepseek.com/v1"
    models:
      - "deepseek-chat"
      - "deepseek-coder"
    weight: 2
    enabled: true

  - name: "openai"
    provider: "openai"
    api_key: "${OPENAI_API_KEY:sk-default-key}"
    models:
      - "gpt-4"
      - "gpt-3.5-turbo"
    weight: 1
    enabled: true

model_aliases:
  - alias: "gpt-4"
    target_model: "deepseek-chat"
    target_backend: "deepseek"

load_balance_strategy: "round_robin"

default_rate_limits:
  requests_per_minute: 100
  requests_per_day: 5000
  tokens_per_minute: 50000
  tokens_per_day: 500000
"""


@pytest.fixture
def sample_config_file(temp_config_dir: Path, sample_config_yaml: str) -> Path:
    """创建示例配置文件"""
    config_path = temp_config_dir / "config.yaml"
    config_path.write_text(sample_config_yaml, encoding="utf-8")
    return config_path


@pytest.fixture
def minimal_config_yaml() -> str:
    """最小配置 YAML 内容"""
    return """
backends:
  - name: "test"
    provider: "openai"
    api_key: "sk-test"
    models:
      - "gpt-4"
"""


@pytest.fixture
def minimal_config_file(temp_config_dir: Path, minimal_config_yaml: str) -> Path:
    """创建最小配置文件"""
    config_path = temp_config_dir / "minimal.yaml"
    config_path.write_text(minimal_config_yaml, encoding="utf-8")
    return config_path


@pytest.fixture
def env_cleanup() -> Generator[None, None, None]:
    """清理测试环境变量"""
    # 保存原始环境变量
    original_env = os.environ.copy()
    yield
    # 恢复原始环境变量
    os.environ.clear()
    os.environ.update(original_env)
