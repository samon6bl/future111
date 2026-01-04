"""
AI extraction related dataclasses for the Factor Management System.

包含因子提取结果、OCR配置、LLM配置等数据结构。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


# ============================================================================
# 异常类
# ============================================================================

class OCRAPIError(Exception):
    """OCR API调用异常"""
    pass


class LLMAPIError(Exception):
    """LLM API调用异常"""
    pass


@dataclass
class OCRConfig:
    """
    OCR配置
    
    用于配置DeepSeek OCR API调用参数。
    
    Attributes:
        api_base: API基础URL
        api_key: API密钥
        model: 模型名称
        timeout: 请求超时时间（秒）
    """
    api_base: str = "https://api.deepseek.com/v1"
    api_key: str = ""
    model: str = "deepseek-vision"
    timeout: int = 60


@dataclass
class LLMConfig:
    """
    LLM配置
    
    用于配置LLM API调用参数（OpenAI兼容接口）。
    
    Attributes:
        api_base: API基础URL
        api_key: API密钥
        model: 模型名称
        temperature: 生成温度（0-1）
        max_tokens: 最大生成token数
    """
    api_base: str = "https://api.deepseek.com/v1"
    api_key: str = ""
    model: str = "deepseek-chat"
    temperature: float = 0.1
    max_tokens: int = 4096


@dataclass
class FactorExtraction:
    """
    因子提取结果
    
    存储LLM从文档中提取的因子信息，包含置信度和缺失字段追踪。
    
    Attributes:
        name: 因子名称
        description: 因子描述
        category_suggestion: 建议分类
        formula: 因子计算公式
        parameters: 因子参数
        data_requirements: 数据需求列表
        expected_performance: 预期表现描述
        confidence: 提取置信度（0-1）
        missing_fields: 缺失字段列表
    """
    name: Optional[str] = None
    description: Optional[str] = None
    category_suggestion: Optional[str] = None
    formula: Optional[str] = None
    parameters: Dict[str, Any] = field(default_factory=dict)
    data_requirements: List[str] = field(default_factory=list)
    expected_performance: Optional[str] = None
    confidence: float = 0.0
    missing_fields: List[str] = field(default_factory=list)
    
    # 有效的分类建议值
    VALID_CATEGORIES: List[str] = field(
        default_factory=lambda: [
            "momentum",
            "value", 
            "technical",
            "fundamental",
            "sentiment",
            "other",
        ],
        repr=False,
    )
    
    def validate_category_suggestion(self) -> bool:
        """
        验证分类建议是否有效
        
        Returns:
            bool: 分类建议是否在有效列表中
        """
        if self.category_suggestion is None:
            return True
        return self.category_suggestion.lower() in self.VALID_CATEGORIES
    
    def get_missing_required_fields(self) -> List[str]:
        """
        获取缺失的必需字段
        
        根据Factor_Schema，name是唯一必需字段。
        
        Returns:
            List[str]: 缺失的必需字段列表
        """
        missing = []
        if self.name is None or self.name.strip() == "":
            missing.append("name")
        return missing
    
    def is_complete(self) -> bool:
        """
        检查提取结果是否完整（所有必需字段都存在）
        
        Returns:
            bool: 是否完整
        """
        return len(self.get_missing_required_fields()) == 0
