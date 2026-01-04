"""
Output Transformer Module for Playwright Automation MCP Server

输出格式转换器，支持多种输出格式：
- RAW: 原始数据（Dict/List）
- JSON: JSON 字符串
- OPENAI_CHAT: OpenAI Chat Completion 格式
- OPENAI_EMBEDDING: OpenAI Embedding 格式
- ANTHROPIC: Anthropic 格式
- MARKDOWN: Markdown 文档
- CSV: CSV 格式
- WEBHOOK: 发送到 Webhook
- CUSTOM: 自定义转换器
"""

from __future__ import annotations

import csv
import io
import json
import time
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Type, Union

import httpx

from .models import OutputConfig, TaskOutputType


class IOutputTransformer(ABC):
    """输出转换器接口（可扩展）"""
    
    @abstractmethod
    def transform(self, data: Any, config: OutputConfig) -> Any:
        """
        转换数据为目标格式
        
        Args:
            data: 原始数据
            config: 输出配置
            
        Returns:
            转换后的数据
        """
        ...
    
    @abstractmethod
    def get_content_type(self) -> str:
        """获取内容类型（MIME type）"""
        ...


class TemplateRenderer:
    """Jinja2 模板渲染器"""
    
    _jinja_env = None
    
    @classmethod
    def _get_env(cls):
        """延迟加载 Jinja2 环境"""
        if cls._jinja_env is None:
            try:
                from jinja2 import Environment, BaseLoader
                cls._jinja_env = Environment(loader=BaseLoader())
            except ImportError:
                cls._jinja_env = False  # Mark as unavailable
        return cls._jinja_env
    
    @classmethod
    def render(cls, template: str, data: Any) -> str:
        """
        渲染 Jinja2 模板
        
        Args:
            template: Jinja2 模板字符串
            data: 数据上下文
            
        Returns:
            渲染后的字符串
        """
        env = cls._get_env()
        if env is False:
            # Jinja2 not available, do simple string substitution
            return cls._simple_render(template, data)
        
        try:
            tpl = env.from_string(template)
            if isinstance(data, dict):
                return tpl.render(**data)
            else:
                return tpl.render(data=data)
        except Exception:
            # Fallback to simple rendering
            return cls._simple_render(template, data)
    
    @classmethod
    def _simple_render(cls, template: str, data: Any) -> str:
        """简单的字符串替换（当 Jinja2 不可用时）"""
        result = template
        if isinstance(data, dict):
            for key, value in data.items():
                result = result.replace(f"{{{{ {key} }}}}", str(value))
                result = result.replace(f"{{{{{key}}}}}", str(value))
        return result


class RawTransformer(IOutputTransformer):
    """原始数据转换器 - 直接返回原始数据"""
    
    def transform(self, data: Any, config: OutputConfig) -> Any:
        """直接返回原始数据"""
        return data
    
    def get_content_type(self) -> str:
        return "application/json"


class JSONTransformer(IOutputTransformer):
    """JSON 字符串转换器"""
    
    def transform(self, data: Any, config: OutputConfig) -> str:
        """转换为 JSON 字符串"""
        if config.template:
            rendered = TemplateRenderer.render(config.template, data)
            return rendered
        return json.dumps(data, ensure_ascii=False, indent=2)
    
    def get_content_type(self) -> str:
        return "application/json"


class OpenAIChatTransformer(IOutputTransformer):
    """转换为 OpenAI Chat Completion 格式"""
    
    def transform(self, data: Any, config: OutputConfig) -> Dict[str, Any]:
        """转换为 OpenAI Chat Completion 响应格式"""
        content = self._format_content(data, config)
        
        return {
            "id": f"chatcmpl-{uuid.uuid4().hex[:8]}",
            "object": "chat.completion",
            "created": int(time.time()),
            "model": config.openai_model or "gpt-4",
            "choices": [{
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": content
                },
                "finish_reason": "stop"
            }],
            "usage": {
                "prompt_tokens": 0,
                "completion_tokens": len(content.split()),
                "total_tokens": len(content.split())
            }
        }
    
    def _format_content(self, data: Any, config: OutputConfig) -> str:
        """格式化内容"""
        if config.template:
            return TemplateRenderer.render(config.template, data)
        return json.dumps(data, ensure_ascii=False, indent=2)
    
    def get_content_type(self) -> str:
        return "application/json"


class OpenAIEmbeddingTransformer(IOutputTransformer):
    """转换为 OpenAI Embedding 格式"""
    
    def transform(self, data: Any, config: OutputConfig) -> Dict[str, Any]:
        """转换为 OpenAI Embedding 响应格式"""
        # 将数据转换为文本列表
        if isinstance(data, list):
            texts = data
        elif isinstance(data, dict):
            texts = [json.dumps(data, ensure_ascii=False)]
        else:
            texts = [str(data)]
        
        return {
            "object": "list",
            "data": [
                {
                    "object": "embedding",
                    "index": i,
                    "embedding": []  # 实际 embedding 需要调用模型生成
                }
                for i, _ in enumerate(texts)
            ],
            "model": config.openai_model or "text-embedding-ada-002",
            "usage": {
                "prompt_tokens": sum(len(str(t).split()) for t in texts),
                "total_tokens": sum(len(str(t).split()) for t in texts)
            }
        }
    
    def get_content_type(self) -> str:
        return "application/json"


class AnthropicTransformer(IOutputTransformer):
    """转换为 Anthropic API 格式"""
    
    def transform(self, data: Any, config: OutputConfig) -> Dict[str, Any]:
        """转换为 Anthropic 响应格式"""
        content = self._format_content(data, config)
        
        return {
            "id": f"msg_{uuid.uuid4().hex[:24]}",
            "type": "message",
            "role": "assistant",
            "content": [{
                "type": "text",
                "text": content
            }],
            "model": config.openai_model or "claude-3-sonnet-20240229",
            "stop_reason": "end_turn",
            "stop_sequence": None,
            "usage": {
                "input_tokens": 0,
                "output_tokens": len(content.split())
            }
        }
    
    def _format_content(self, data: Any, config: OutputConfig) -> str:
        """格式化内容"""
        if config.template:
            return TemplateRenderer.render(config.template, data)
        return json.dumps(data, ensure_ascii=False, indent=2)
    
    def get_content_type(self) -> str:
        return "application/json"


class MarkdownTransformer(IOutputTransformer):
    """转换为 Markdown 格式"""
    
    def transform(self, data: Any, config: OutputConfig) -> str:
        """转换为 Markdown 文档"""
        if config.template:
            return TemplateRenderer.render(config.template, data)
        return self._auto_markdown(data)
    
    def _auto_markdown(self, data: Any) -> str:
        """自动将数据转换为 Markdown"""
        if isinstance(data, list) and len(data) > 0 and isinstance(data[0], dict):
            # 列表数据转换为表格
            return self._list_to_table(data)
        elif isinstance(data, dict):
            # 字典数据转换为键值对列表
            return self._dict_to_list(data)
        else:
            return str(data)
    
    def _list_to_table(self, data: List[Dict[str, Any]]) -> str:
        """将字典列表转换为 Markdown 表格"""
        if not data:
            return ""
        
        # 获取所有键作为表头
        headers = list(data[0].keys())
        
        # 构建表格
        lines = []
        # 表头
        lines.append("| " + " | ".join(str(h) for h in headers) + " |")
        # 分隔线
        lines.append("| " + " | ".join("---" for _ in headers) + " |")
        # 数据行
        for row in data:
            values = [str(row.get(h, "")) for h in headers]
            lines.append("| " + " | ".join(values) + " |")
        
        return "\n".join(lines)
    
    def _dict_to_list(self, data: Dict[str, Any]) -> str:
        """将字典转换为 Markdown 列表"""
        lines = []
        for key, value in data.items():
            if isinstance(value, (dict, list)):
                value = json.dumps(value, ensure_ascii=False)
            lines.append(f"- **{key}**: {value}")
        return "\n".join(lines)
    
    def get_content_type(self) -> str:
        return "text/markdown"


class CSVTransformer(IOutputTransformer):
    """转换为 CSV 格式"""
    
    def transform(self, data: Any, config: OutputConfig) -> str:
        """转换为 CSV 字符串"""
        if not isinstance(data, list):
            data = [data] if isinstance(data, dict) else [{"value": data}]
        
        if not data:
            return ""
        
        # 收集所有行的所有键作为列名（处理不同行有不同键的情况）
        all_keys = set()
        for row in data:
            if isinstance(row, dict):
                all_keys.update(row.keys())
            else:
                all_keys.add("value")
        
        if not all_keys:
            return ""
        
        fieldnames = sorted(all_keys)  # 排序以保证一致性
        
        # 如果数据不是字典列表，转换为字典列表
        if data and not isinstance(data[0], dict):
            data = [{"value": item} for item in data]
        
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=fieldnames, extrasaction='ignore')
        writer.writeheader()
        
        for row in data:
            # 将复杂类型转换为 JSON 字符串，并填充缺失的键
            processed_row = {}
            for key in fieldnames:
                value = row.get(key, "")
                if isinstance(value, (dict, list)):
                    processed_row[key] = json.dumps(value, ensure_ascii=False)
                else:
                    processed_row[key] = value
            writer.writerow(processed_row)
        
        return output.getvalue()
    
    def get_content_type(self) -> str:
        return "text/csv"


class WebhookTransformer(IOutputTransformer):
    """发送到 Webhook"""
    
    def transform(self, data: Any, config: OutputConfig) -> Dict[str, Any]:
        """
        发送数据到 Webhook
        
        注意：这是同步版本，异步版本需要在调用时使用 asyncio
        """
        if not config.webhook_url:
            return {
                "webhook_status": 0,
                "webhook_error": "No webhook URL configured",
                "data": data
            }
        
        try:
            # 准备发送的数据
            payload = data
            if config.template:
                rendered = TemplateRenderer.render(config.template, data)
                try:
                    payload = json.loads(rendered)
                except json.JSONDecodeError:
                    payload = {"content": rendered}
            
            # 同步发送请求
            with httpx.Client(timeout=30.0) as client:
                response = client.post(
                    config.webhook_url,
                    json=payload,
                    headers={"Content-Type": "application/json"}
                )
                return {
                    "webhook_status": response.status_code,
                    "webhook_response": response.text[:1000],  # 限制响应长度
                    "success": 200 <= response.status_code < 300
                }
        except Exception as e:
            return {
                "webhook_status": 0,
                "webhook_error": str(e),
                "success": False
            }
    
    async def transform_async(self, data: Any, config: OutputConfig) -> Dict[str, Any]:
        """异步发送数据到 Webhook"""
        if not config.webhook_url:
            return {
                "webhook_status": 0,
                "webhook_error": "No webhook URL configured",
                "data": data
            }
        
        try:
            payload = data
            if config.template:
                rendered = TemplateRenderer.render(config.template, data)
                try:
                    payload = json.loads(rendered)
                except json.JSONDecodeError:
                    payload = {"content": rendered}
            
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    config.webhook_url,
                    json=payload,
                    headers={"Content-Type": "application/json"}
                )
                return {
                    "webhook_status": response.status_code,
                    "webhook_response": response.text[:1000],
                    "success": 200 <= response.status_code < 300
                }
        except Exception as e:
            return {
                "webhook_status": 0,
                "webhook_error": str(e),
                "success": False
            }
    
    def get_content_type(self) -> str:
        return "application/json"


class TransformerRegistry:
    """
    转换器注册表（支持自定义扩展）
    
    使用单例模式管理所有转换器实例
    """
    
    _transformers: Dict[TaskOutputType, IOutputTransformer] = {}
    _custom_transformers: Dict[str, IOutputTransformer] = {}
    _initialized: bool = False
    
    @classmethod
    def _ensure_initialized(cls) -> None:
        """确保默认转换器已注册"""
        if not cls._initialized:
            cls._register_defaults()
            cls._initialized = True
    
    @classmethod
    def _register_defaults(cls) -> None:
        """注册默认转换器"""
        cls._transformers[TaskOutputType.RAW] = RawTransformer()
        cls._transformers[TaskOutputType.JSON] = JSONTransformer()
        cls._transformers[TaskOutputType.OPENAI_CHAT] = OpenAIChatTransformer()
        cls._transformers[TaskOutputType.OPENAI_EMBEDDING] = OpenAIEmbeddingTransformer()
        cls._transformers[TaskOutputType.ANTHROPIC] = AnthropicTransformer()
        cls._transformers[TaskOutputType.MARKDOWN] = MarkdownTransformer()
        cls._transformers[TaskOutputType.CSV] = CSVTransformer()
        cls._transformers[TaskOutputType.WEBHOOK] = WebhookTransformer()
    
    @classmethod
    def register(cls, output_type: TaskOutputType, transformer: IOutputTransformer) -> None:
        """
        注册内置转换器
        
        Args:
            output_type: 输出类型
            transformer: 转换器实例
        """
        cls._ensure_initialized()
        cls._transformers[output_type] = transformer
    
    @classmethod
    def register_custom(cls, name: str, transformer: IOutputTransformer) -> None:
        """
        注册自定义转换器
        
        Args:
            name: 转换器名称
            transformer: 转换器实例
        """
        cls._ensure_initialized()
        cls._custom_transformers[name] = transformer
    
    @classmethod
    def unregister_custom(cls, name: str) -> bool:
        """
        注销自定义转换器
        
        Args:
            name: 转换器名称
            
        Returns:
            是否成功注销
        """
        cls._ensure_initialized()
        if name in cls._custom_transformers:
            del cls._custom_transformers[name]
            return True
        return False
    
    @classmethod
    def get(cls, output_type: TaskOutputType, custom_name: Optional[str] = None) -> IOutputTransformer:
        """
        获取转换器
        
        Args:
            output_type: 输出类型
            custom_name: 自定义转换器名称（仅当 output_type 为 CUSTOM 时使用）
            
        Returns:
            转换器实例
        """
        cls._ensure_initialized()
        
        if output_type == TaskOutputType.CUSTOM and custom_name:
            return cls._custom_transformers.get(custom_name, RawTransformer())
        
        return cls._transformers.get(output_type, RawTransformer())
    
    @classmethod
    def list_custom(cls) -> List[str]:
        """
        列出所有自定义转换器名称
        
        Returns:
            自定义转换器名称列表
        """
        cls._ensure_initialized()
        return list(cls._custom_transformers.keys())
    
    @classmethod
    def has_custom(cls, name: str) -> bool:
        """
        检查自定义转换器是否存在
        
        Args:
            name: 转换器名称
            
        Returns:
            是否存在
        """
        cls._ensure_initialized()
        return name in cls._custom_transformers
    
    @classmethod
    def transform(cls, data: Any, config: OutputConfig) -> Any:
        """
        使用配置转换数据
        
        Args:
            data: 原始数据
            config: 输出配置
            
        Returns:
            转换后的数据
        """
        transformer = cls.get(config.type, config.custom_transformer)
        return transformer.transform(data, config)
    
    @classmethod
    def reset(cls) -> None:
        """重置注册表（主要用于测试）"""
        cls._transformers.clear()
        cls._custom_transformers.clear()
        cls._initialized = False
