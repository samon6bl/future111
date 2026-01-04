"""
Application Configuration Module

应用配置模块，提供：
- AppConfig 数据类：应用全局配置
- 配置加载和保存函数
- API密钥验证函数
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Optional, Dict, Any, Union


@dataclass
class AppConfig:
    """应用配置

    Attributes:
        factor_db_path: 因子数据库路径
        default_init_cash: 默认初始资金
        default_fees: 默认手续费率
        default_slippage: 默认滑点
        default_max_lag: 默认最大滞后阶数（因果分析）
        default_significance_level: 默认显著性水平（因果分析）
        default_export_path: 默认导出路径
        default_export_format: 默认导出格式
        table_page_size: 表格每页行数
        chart_height: 图表高度（像素）
        host: 应用主机地址
        port: 应用端口号
        ocr_config: OCR配置(可选)
        llm_config: LLM配置(可选)
    """
    # 数据库路径
    factor_db_path: str = "factors.db"

    # 默认回测配置
    default_init_cash: float = 100000.0
    default_fees: float = 0.001
    default_slippage: float = 0.001

    # 默认因果分析配置
    default_max_lag: int = 10
    default_significance_level: float = 0.05

    # 导出配置
    default_export_path: str = "./exports"
    default_export_format: str = "csv"

    # UI 配置
    table_page_size: int = 20
    chart_height: int = 400

    # 服务器配置
    host: str = "127.0.0.1"
    port: int = 2718

    # AI提取配置
    ocr_config: Optional[Dict[str, Any]] = None
    llm_config: Optional[Dict[str, Any]] = None


# 默认配置文件路径
DEFAULT_CONFIG_PATH = Path("gui_config.json")


def load_config(config_path: Optional[Path] = None) -> AppConfig:
    """加载应用配置
    
    从 JSON 文件加载配置，如果文件不存在则返回默认配置。
    
    Args:
        config_path: 配置文件路径，默认为 gui_config.json
        
    Returns:
        AppConfig 实例
    """
    path = config_path or DEFAULT_CONFIG_PATH
    
    if not path.exists():
        return AppConfig()
    
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return AppConfig(**data)
    except (json.JSONDecodeError, TypeError, KeyError):
        # 配置文件损坏或格式不正确，返回默认配置
        return AppConfig()


def save_config(config: AppConfig, config_path: Optional[Path] = None) -> bool:
    """保存应用配置
    
    将配置保存为 JSON 文件。
    
    Args:
        config: AppConfig 实例
        config_path: 配置文件路径，默认为 gui_config.json
        
    Returns:
        保存是否成功
    """
    path = config_path or DEFAULT_CONFIG_PATH
    
    try:
        # 确保父目录存在
        path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(path, "w", encoding="utf-8") as f:
            json.dump(asdict(config), f, indent=2, ensure_ascii=False)
        return True
    except (OSError, IOError):
        return False


def get_config_value(config: AppConfig, key: str, default: Any = None) -> Any:
    """获取配置值
    
    Args:
        config: AppConfig 实例
        key: 配置键名
        default: 默认值
        
    Returns:
        配置值，如果键不存在则返回默认值
    """
    return getattr(config, key, default)


def update_config(config: AppConfig, updates: Dict[str, Any]) -> AppConfig:
    """更新配置

    创建一个新的 AppConfig 实例，应用更新的值。

    Args:
        config: 原始 AppConfig 实例
        updates: 要更新的键值对

    Returns:
        新的 AppConfig 实例
    """
    current = asdict(config)
    current.update(updates)
    return AppConfig(**current)


def validate_api_key(api_key: Optional[str]) -> bool:
    """验证API密钥有效性

    验证API密钥非空且长度合理(>10字符)。

    Args:
        api_key: API密钥字符串

    Returns:
        bool: 密钥是否有效
    """
    # 检查非空
    if not api_key:
        return False

    # 检查是否为字符串
    if not isinstance(api_key, str):
        return False

    # 去除首尾空白
    api_key = api_key.strip()

    # 检查非空
    if len(api_key) == 0:
        return False

    # 检查最小长度(>10字符)
    if len(api_key) <= 10:
        return False

    # 检查格式(不允许换行符和空格)
    if '\n' in api_key or '\r' in api_key or ' ' in api_key:
        return False

    return True
