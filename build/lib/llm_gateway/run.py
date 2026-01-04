"""
LiteLLM Gateway 启动脚本

使用 uvicorn 启动 FastAPI 应用。
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path
from typing import Optional

import uvicorn

from llm_gateway.config import ConfigManager, ConfigError, ConfigValidationError


logger = logging.getLogger(__name__)


def find_config_file() -> Optional[Path]:
    """查找配置文件
    
    按以下顺序查找：
    1. 环境变量 LLM_GATEWAY_CONFIG
    2. 当前目录 config.yaml
    3. 当前目录 config.yml
    4. ~/.llm_gateway/config.yaml
    
    Returns:
        配置文件路径或 None
    """
    # 环境变量
    env_config = os.environ.get("LLM_GATEWAY_CONFIG")
    if env_config:
        path = Path(env_config)
        if path.exists():
            return path
    
    # 当前目录
    for name in ["config.yaml", "config.yml"]:
        path = Path(name)
        if path.exists():
            return path
    
    # 用户目录
    home_config = Path.home() / ".llm_gateway" / "config.yaml"
    if home_config.exists():
        return home_config
    
    return None


def run_server(
    host: str = "0.0.0.0",
    port: int = 8000,
    config_path: Optional[str] = None,
    reload: bool = False,
    workers: int = 1,
    log_level: str = "info",
) -> None:
    """运行服务器
    
    Args:
        host: 监听地址
        port: 监听端口
        config_path: 配置文件路径
        reload: 是否启用热重载（开发模式）
        workers: 工作进程数
        log_level: 日志级别
    """
    # 查找配置文件
    if config_path:
        config_file = Path(config_path)
        if not config_file.exists():
            print(f"Error: Configuration file not found: {config_path}", file=sys.stderr)
            sys.exit(1)
    else:
        config_file = find_config_file()
    
    # 验证配置
    if config_file:
        try:
            config_manager = ConfigManager()
            config = config_manager.load(config_file)
            
            # 使用配置文件中的 host/port（如果命令行未指定）
            if host == "0.0.0.0":
                host = config.host
            if port == 8000:
                port = config.port
            if log_level == "info":
                log_level = config.log_level.lower()
                
            print(f"Loaded configuration from: {config_file}")
            print(f"  Backends: {len(config.backends)}")
            print(f"  Proxy enabled: {config.proxy.enabled}")
            
        except ConfigValidationError as e:
            print(f"Configuration validation failed:", file=sys.stderr)
            for error in e.errors:
                print(f"  - {error}", file=sys.stderr)
            sys.exit(1)
        except ConfigError as e:
            print(f"Configuration error: {e}", file=sys.stderr)
            sys.exit(1)
    else:
        print("No configuration file found, using defaults")
        print("  Create config.yaml or set LLM_GATEWAY_CONFIG environment variable")
    
    # 设置环境变量供应用使用
    if config_file:
        os.environ["LLM_GATEWAY_CONFIG"] = str(config_file)
    
    print(f"\nStarting LiteLLM Gateway on {host}:{port}")
    print(f"  Log level: {log_level}")
    print(f"  Workers: {workers}")
    print(f"  Reload: {reload}")
    print()
    
    # 启动 uvicorn
    uvicorn.run(
        "llm_gateway.app:get_app",
        factory=True,
        host=host,
        port=port,
        reload=reload,
        workers=workers if not reload else 1,  # reload 模式只能单进程
        log_level=log_level,
        access_log=True,
    )


def main() -> None:
    """命令行入口"""
    parser = argparse.ArgumentParser(
        description="LiteLLM Gateway - LLM API 网关服务",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # 使用默认配置启动
  llm-gateway

  # 指定配置文件
  llm-gateway --config /path/to/config.yaml

  # 开发模式（热重载）
  llm-gateway --reload

  # 生产模式（多进程）
  llm-gateway --workers 4

  # 指定端口
  llm-gateway --port 8080
        """,
    )
    
    parser.add_argument(
        "--host",
        type=str,
        default="0.0.0.0",
        help="监听地址 (default: 0.0.0.0)",
    )
    
    parser.add_argument(
        "--port",
        type=int,
        default=8000,
        help="监听端口 (default: 8000)",
    )
    
    parser.add_argument(
        "--config", "-c",
        type=str,
        default=None,
        dest="config_path",
        help="配置文件路径",
    )
    
    parser.add_argument(
        "--reload",
        action="store_true",
        help="启用热重载（开发模式）",
    )
    
    parser.add_argument(
        "--workers", "-w",
        type=int,
        default=1,
        help="工作进程数 (default: 1)",
    )
    
    parser.add_argument(
        "--log-level",
        type=str,
        default="info",
        choices=["debug", "info", "warning", "error", "critical"],
        help="日志级别 (default: info)",
    )
    
    parser.add_argument(
        "--version", "-v",
        action="version",
        version="LiteLLM Gateway 0.1.0",
    )
    
    args = parser.parse_args()
    
    run_server(
        host=args.host,
        port=args.port,
        config_path=args.config_path,
        reload=args.reload,
        workers=args.workers,
        log_level=args.log_level,
    )


if __name__ == "__main__":
    main()
