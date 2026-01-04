"""
LLM Parser for the Factor Management System.

使用LLM从Markdown文档中提取因子信息，支持OpenAI兼容的API格式。
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, Protocol

import httpx

from factor_management.models.extraction import FactorExtraction, LLMConfig


class LLMAPIError(Exception):
    """LLM API调用失败异常"""
    pass


class SchemaValidationError(Exception):
    """JSON Schema验证失败异常"""
    pass


class ILLMParser(Protocol):
    """LLM解析器接口"""
    
    def extract_factor_info(self, markdown_content: str) -> FactorExtraction:
        """提取因子信息"""
        ...
    
    def refine_extraction(
        self, 
        current: FactorExtraction, 
        user_feedback: str
    ) -> FactorExtraction:
        """对话式优化提取结果"""
        ...


# Factor Schema定义
FACTOR_SCHEMA: Dict[str, Any] = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "type": "object",
    "properties": {
        "name": {"type": "string", "description": "因子名称"},
        "description": {"type": "string", "description": "因子描述"},
        "category_suggestion": {
            "type": "string",
            "description": "建议分类",
            "enum": ["momentum", "value", "technical", "fundamental", "sentiment", "other"],
        },
        "formula": {"type": "string", "description": "因子计算公式"},
        "parameters": {
            "type": "object",
            "description": "因子参数",
            "additionalProperties": True,
        },
        "data_requirements": {
            "type": "array",
            "items": {"type": "string"},
            "description": "数据需求列表",
        },
        "expected_performance": {"type": "string", "description": "预期表现描述"},
    },
    "required": ["name"],
}

# 有效的分类值
VALID_CATEGORIES = ["momentum", "value", "technical", "fundamental", "sentiment", "other"]


class LLMParser:
    """
    LLM解析器实现
    
    使用LLM从Markdown文档中提取因子信息，支持OpenAI兼容的API格式。
    支持对话式优化提取结果。
    """
    
    def __init__(self, config: Optional[LLMConfig] = None):
        """
        初始化LLM解析器
        
        Args:
            config: LLM配置，如果为None则使用默认配置
        """
        self.config = config or LLMConfig()
        # 对话历史，用于支持对话式优化
        self._conversation_history: List[Dict[str, str]] = []

    def _get_system_prompt(self) -> str:
        """获取系统提示词"""
        return """You are a quantitative finance expert assistant. Your task is to extract factor information from documents and return it as structured JSON.

Extract the following information if available:
- name: The factor name (REQUIRED)
- description: A description of what the factor measures
- category_suggestion: One of: momentum, value, technical, fundamental, sentiment, other
- formula: The mathematical formula for calculating the factor
- parameters: Any configurable parameters as key-value pairs
- data_requirements: List of data fields needed (e.g., "close", "volume", "high", "low")
- expected_performance: Description of expected performance characteristics

IMPORTANT:
1. Always return valid JSON
2. The "name" field is required - if you cannot determine a name, use a descriptive placeholder
3. For category_suggestion, only use one of the allowed values
4. If a field cannot be determined, omit it from the response
5. Be precise and extract only information explicitly stated in the document"""

    def _call_api(self, messages: List[Dict[str, str]]) -> str:
        """
        调用LLM API
        
        Args:
            messages: 消息列表
            
        Returns:
            str: API响应内容
            
        Raises:
            LLMAPIError: API调用失败
        """
        if not self.config.api_key:
            raise LLMAPIError("API key is not configured")
        
        url = f"{self.config.api_base}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json",
        }
        
        payload = {
            "model": self.config.model,
            "messages": messages,
            "max_tokens": self.config.max_tokens,
            "temperature": self.config.temperature,
            "response_format": {"type": "json_object"},
        }
        
        try:
            with httpx.Client(timeout=60) as client:
                response = client.post(url, headers=headers, json=payload)
                response.raise_for_status()
                
                result = response.json()
                if "choices" not in result or len(result["choices"]) == 0:
                    raise LLMAPIError("Invalid API response: no choices returned")
                
                return result["choices"][0]["message"]["content"]
        except httpx.HTTPStatusError as e:
            raise LLMAPIError(f"API request failed with status {e.response.status_code}: {e.response.text}")
        except httpx.RequestError as e:
            raise LLMAPIError(f"API request failed: {str(e)}")
        except (KeyError, IndexError) as e:
            raise LLMAPIError(f"Invalid API response format: {str(e)}")

    def _parse_json_response(self, response: str) -> Dict[str, Any]:
        """
        解析JSON响应
        
        Args:
            response: API响应字符串
            
        Returns:
            Dict[str, Any]: 解析后的JSON对象
            
        Raises:
            SchemaValidationError: JSON解析失败
        """
        try:
            return json.loads(response)
        except json.JSONDecodeError as e:
            raise SchemaValidationError(f"Invalid JSON response: {str(e)}")
    
    def _validate_schema(self, data: Dict[str, Any]) -> List[str]:
        """
        验证JSON数据是否符合Factor Schema
        
        Args:
            data: 要验证的JSON数据
            
        Returns:
            List[str]: 缺失的必需字段列表
        """
        missing_fields = []
        
        # 检查必需字段 - name必须存在且非空（包括纯空白字符串）
        name_value = data.get("name")
        if name_value is None or (isinstance(name_value, str) and name_value.strip() == ""):
            missing_fields.append("name")
        
        # 验证category_suggestion的值
        if "category_suggestion" in data:
            if data["category_suggestion"] not in VALID_CATEGORIES:
                # 尝试修正为最接近的有效值
                data["category_suggestion"] = "other"
        
        # 验证parameters是否为字典
        if "parameters" in data and not isinstance(data["parameters"], dict):
            data["parameters"] = {}
        
        # 验证data_requirements是否为列表
        if "data_requirements" in data and not isinstance(data["data_requirements"], list):
            data["data_requirements"] = []
        
        return missing_fields
    
    def _json_to_extraction(self, data: Dict[str, Any], missing_fields: List[str]) -> FactorExtraction:
        """
        将JSON数据转换为FactorExtraction对象
        
        Args:
            data: JSON数据
            missing_fields: 缺失字段列表
            
        Returns:
            FactorExtraction: 提取结果对象
        """
        # 计算置信度（基于填充字段的数量）
        total_fields = 7  # name, description, category_suggestion, formula, parameters, data_requirements, expected_performance
        filled_fields = sum(1 for key in ["name", "description", "category_suggestion", "formula", 
                                          "parameters", "data_requirements", "expected_performance"]
                          if key in data and data[key])
        confidence = filled_fields / total_fields
        
        return FactorExtraction(
            name=data.get("name"),
            description=data.get("description"),
            category_suggestion=data.get("category_suggestion"),
            formula=data.get("formula"),
            parameters=data.get("parameters", {}),
            data_requirements=data.get("data_requirements", []),
            expected_performance=data.get("expected_performance"),
            confidence=confidence,
            missing_fields=missing_fields,
        )

    def extract_factor_info(self, markdown_content: str) -> FactorExtraction:
        """
        从Markdown内容中提取因子信息
        
        Args:
            markdown_content: Markdown格式的文档内容
            
        Returns:
            FactorExtraction: 提取的因子信息
            
        Raises:
            LLMAPIError: API调用失败
            SchemaValidationError: 响应格式无效
        """
        # 重置对话历史
        self._conversation_history = []
        
        # 构建消息
        messages = [
            {"role": "system", "content": self._get_system_prompt()},
            {
                "role": "user",
                "content": f"""Please extract factor information from the following document and return as JSON:

---
{markdown_content}
---

Return a JSON object with the extracted information.""",
            },
        ]
        
        # 调用API
        response = self._call_api(messages)
        
        # 保存对话历史
        self._conversation_history = messages.copy()
        self._conversation_history.append({"role": "assistant", "content": response})
        
        # 解析响应
        data = self._parse_json_response(response)
        
        # 验证schema
        missing_fields = self._validate_schema(data)
        
        # 转换为FactorExtraction对象
        return self._json_to_extraction(data, missing_fields)
    
    def refine_extraction(
        self, 
        current: FactorExtraction, 
        user_feedback: str
    ) -> FactorExtraction:
        """
        对话式优化提取结果
        
        基于用户反馈，继续对话以优化提取结果。
        
        Args:
            current: 当前的提取结果
            user_feedback: 用户反馈
            
        Returns:
            FactorExtraction: 优化后的提取结果
            
        Raises:
            LLMAPIError: API调用失败
            SchemaValidationError: 响应格式无效
        """
        # 如果没有对话历史，创建一个新的上下文
        if not self._conversation_history:
            self._conversation_history = [
                {"role": "system", "content": self._get_system_prompt()},
                {
                    "role": "assistant",
                    "content": json.dumps({
                        "name": current.name,
                        "description": current.description,
                        "category_suggestion": current.category_suggestion,
                        "formula": current.formula,
                        "parameters": current.parameters,
                        "data_requirements": current.data_requirements,
                        "expected_performance": current.expected_performance,
                    }, ensure_ascii=False),
                },
            ]
        
        # 添加用户反馈
        self._conversation_history.append({
            "role": "user",
            "content": f"""Based on your previous extraction, please refine the result with the following feedback:

{user_feedback}

Return the updated JSON with the refined information.""",
        })
        
        # 调用API
        response = self._call_api(self._conversation_history)
        
        # 保存响应到对话历史
        self._conversation_history.append({"role": "assistant", "content": response})
        
        # 解析响应
        data = self._parse_json_response(response)
        
        # 验证schema
        missing_fields = self._validate_schema(data)
        
        # 转换为FactorExtraction对象
        return self._json_to_extraction(data, missing_fields)
    
    def clear_conversation(self) -> None:
        """清除对话历史"""
        self._conversation_history = []
