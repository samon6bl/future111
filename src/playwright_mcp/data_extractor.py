"""
Data Extractor for Playwright Automation MCP Server

实现数据提取器，支持从网页中提取结构化数据。
包括文本、属性、表格、列表提取，以及 LLM 辅助的非结构化内容解析。
"""

from __future__ import annotations

import json
import re
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Union

import httpx

from playwright_mcp.models import ExtractionSchema, ExtractedData


# JSON Schema 验证相关类型
JsonSchemaType = Dict[str, Any]


@dataclass
class FieldConfig:
    """字段提取配置"""
    selector: str
    type: str = "text"  # text, attribute, html, list, table
    attribute: Optional[str] = None  # 当 type=attribute 时使用
    multiple: bool = False  # 是否提取多个元素
    default: Optional[Any] = None  # 默认值
    transform: Optional[str] = None  # 转换函数名称
    nested: Optional[Dict[str, "FieldConfig"]] = None  # 嵌套字段


@dataclass
class PaginationConfig:
    """分页配置"""
    next_selector: str  # 下一页按钮选择器
    max_pages: int = 10  # 最大页数
    wait_time: int = 1000  # 翻页后等待时间（毫秒）
    stop_selector: Optional[str] = None  # 停止条件选择器


@dataclass
class LLMExtractionConfig:
    """LLM 提取配置"""
    gateway_url: str = "http://localhost:8000"
    model: str = "deepseek-chat"
    max_content_length: int = 50000
    timeout: int = 60


class IDataExtractor(ABC):
    """数据提取器接口"""
    
    @abstractmethod
    async def extract(
        self, 
        page: Any, 
        schema: ExtractionSchema
    ) -> ExtractedData:
        """
        根据 schema 提取数据
        
        Args:
            page: Playwright page 对象
            schema: 提取 schema
            
        Returns:
            提取结果
        """
        ...
    
    @abstractmethod
    async def extract_with_llm(
        self, 
        page: Any, 
        prompt: str, 
        output_schema: Dict[str, Any]
    ) -> ExtractedData:
        """
        使用 LLM 提取非结构化内容
        
        Args:
            page: Playwright page 对象
            prompt: 提取提示
            output_schema: 输出 JSON Schema
            
        Returns:
            提取结果
        """
        ...


class DataExtractor(IDataExtractor):
    """
    数据提取器实现
    
    支持多种提取方式：
    - 文本内容提取
    - 属性值提取
    - 表格数据提取
    - 列表项提取
    - LLM 辅助提取
    """
    
    def __init__(self, llm_config: Optional[LLMExtractionConfig] = None):
        """
        初始化数据提取器
        
        Args:
            llm_config: LLM 提取配置
        """
        self.llm_config = llm_config or LLMExtractionConfig()
    
    async def extract(
        self, 
        page: Any, 
        schema: ExtractionSchema
    ) -> ExtractedData:
        """
        根据 schema 提取数据
        
        Args:
            page: Playwright page 对象
            schema: 提取 schema
            
        Returns:
            提取结果
        """
        errors: List[str] = []
        
        try:
            if schema.is_list:
                # 提取列表数据
                data = await self._extract_list(page, schema.fields, errors)
            else:
                # 提取单个对象
                data = await self._extract_object(page, schema.fields, errors)
            
            # 处理分页
            page_count = 1
            if schema.pagination and schema.is_list:
                data, page_count = await self._handle_pagination(
                    page, schema, data, errors
                )
            
            return ExtractedData(
                success=len(errors) == 0,
                data=data,
                page_count=page_count,
                errors=errors,
            )
            
        except Exception as e:
            errors.append(f"Extraction failed: {str(e)}")
            return ExtractedData(
                success=False,
                data=None,
                page_count=1,
                errors=errors,
            )
    
    async def extract_with_llm(
        self, 
        page: Any, 
        prompt: str, 
        output_schema: Dict[str, Any]
    ) -> ExtractedData:
        """
        使用 LLM 提取非结构化内容
        
        Args:
            page: Playwright page 对象
            prompt: 提取提示
            output_schema: 输出 JSON Schema
            
        Returns:
            提取结果
        """
        errors: List[str] = []
        
        try:
            # 获取页面内容
            content = await self._get_page_content(page)
            
            # 截断过长内容
            if len(content) > self.llm_config.max_content_length:
                content = content[:self.llm_config.max_content_length]
            
            # 构建 LLM 请求
            system_prompt = self._build_extraction_system_prompt(output_schema)
            user_prompt = f"{prompt}\n\n页面内容:\n{content}"
            
            # 调用 LLM
            response = await self._call_llm(system_prompt, user_prompt)
            
            if response is None:
                errors.append("LLM extraction failed: no response")
                return ExtractedData(
                    success=False,
                    data=None,
                    errors=errors,
                )
            
            # 解析 JSON 响应
            data = self._parse_llm_response(response)
            
            # 验证 schema
            validation_errors = self._validate_schema(data, output_schema)
            errors.extend(validation_errors)
            
            return ExtractedData(
                success=len(validation_errors) == 0,
                data=data,
                errors=errors,
            )
            
        except Exception as e:
            errors.append(f"LLM extraction failed: {str(e)}")
            return ExtractedData(
                success=False,
                data=None,
                errors=errors,
            )
    
    async def extract_text(
        self, 
        page: Any, 
        selector: str,
        multiple: bool = False
    ) -> Union[str, List[str], None]:
        """
        提取文本内容
        
        Args:
            page: Playwright page 对象
            selector: CSS/XPath 选择器
            multiple: 是否提取多个元素
            
        Returns:
            文本内容或列表
        """
        try:
            if multiple:
                elements = await page.query_selector_all(selector)
                return [await el.text_content() or "" for el in elements]
            else:
                element = await page.query_selector(selector)
                if element:
                    return await element.text_content() or ""
                return None
        except Exception:
            return [] if multiple else None
    
    async def extract_attribute(
        self, 
        page: Any, 
        selector: str,
        attribute: str,
        multiple: bool = False
    ) -> Union[str, List[str], None]:
        """
        提取属性值
        
        Args:
            page: Playwright page 对象
            selector: CSS/XPath 选择器
            attribute: 属性名
            multiple: 是否提取多个元素
            
        Returns:
            属性值或列表
        """
        try:
            if multiple:
                elements = await page.query_selector_all(selector)
                return [await el.get_attribute(attribute) or "" for el in elements]
            else:
                element = await page.query_selector(selector)
                if element:
                    return await element.get_attribute(attribute)
                return None
        except Exception:
            return [] if multiple else None
    
    async def extract_table(
        self, 
        page: Any, 
        selector: str,
        header_selector: str = "thead th, thead td",
        row_selector: str = "tbody tr",
        cell_selector: str = "td"
    ) -> List[Dict[str, str]]:
        """
        提取表格数据
        
        Args:
            page: Playwright page 对象
            selector: 表格选择器
            header_selector: 表头选择器
            row_selector: 行选择器
            cell_selector: 单元格选择器
            
        Returns:
            表格数据列表（每行为一个字典）
        """
        try:
            table = await page.query_selector(selector)
            if not table:
                return []
            
            # 提取表头
            headers = []
            header_elements = await table.query_selector_all(header_selector)
            for header in header_elements:
                text = await header.text_content()
                headers.append((text or "").strip())
            
            # 如果没有表头，使用索引
            if not headers:
                # 尝试从第一行获取列数
                first_row = await table.query_selector(row_selector)
                if first_row:
                    cells = await first_row.query_selector_all(cell_selector)
                    headers = [f"col_{i}" for i in range(len(cells))]
            
            # 提取数据行
            rows = []
            row_elements = await table.query_selector_all(row_selector)
            
            for row_el in row_elements:
                cells = await row_el.query_selector_all(cell_selector)
                row_data = {}
                
                for i, cell in enumerate(cells):
                    text = await cell.text_content()
                    key = headers[i] if i < len(headers) else f"col_{i}"
                    row_data[key] = (text or "").strip()
                
                if row_data:
                    rows.append(row_data)
            
            return rows
            
        except Exception:
            return []
    
    async def extract_list(
        self, 
        page: Any, 
        container_selector: str,
        item_selector: str,
        fields: Dict[str, Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        提取列表数据
        
        Args:
            page: Playwright page 对象
            container_selector: 容器选择器
            item_selector: 列表项选择器
            fields: 字段配置
            
        Returns:
            列表数据
        """
        try:
            container = await page.query_selector(container_selector)
            if not container:
                return []
            
            items = await container.query_selector_all(item_selector)
            results = []
            
            for item in items:
                item_data = {}
                
                for field_name, field_config in fields.items():
                    value = await self._extract_field_from_element(
                        item, field_config
                    )
                    item_data[field_name] = value
                
                results.append(item_data)
            
            return results
            
        except Exception:
            return []
    
    async def _extract_object(
        self, 
        page: Any, 
        fields: Dict[str, Dict[str, Any]],
        errors: List[str]
    ) -> Dict[str, Any]:
        """提取单个对象"""
        result = {}
        
        for field_name, field_config in fields.items():
            try:
                value = await self._extract_field(page, field_config)
                result[field_name] = value
            except Exception as e:
                errors.append(f"Failed to extract field '{field_name}': {str(e)}")
                result[field_name] = field_config.get("default")
        
        return result
    
    async def _extract_list(
        self, 
        page: Any, 
        fields: Dict[str, Dict[str, Any]],
        errors: List[str]
    ) -> List[Dict[str, Any]]:
        """提取列表数据"""
        # 找到第一个字段的选择器作为基准
        if not fields:
            return []
        
        first_field = list(fields.values())[0]
        base_selector = first_field.get("selector", "")
        
        if not base_selector:
            errors.append("No selector found for list extraction")
            return []
        
        # 获取所有匹配元素的数量
        elements = await page.query_selector_all(base_selector)
        count = len(elements)
        
        results = []
        for i in range(count):
            item = {}
            for field_name, field_config in fields.items():
                try:
                    selector = field_config.get("selector", "")
                    # 使用 nth-child 或索引来获取对应元素
                    value = await self._extract_field_at_index(
                        page, field_config, i
                    )
                    item[field_name] = value
                except Exception as e:
                    errors.append(
                        f"Failed to extract field '{field_name}' at index {i}: {str(e)}"
                    )
                    item[field_name] = field_config.get("default")
            results.append(item)
        
        return results
    
    async def _extract_field(
        self, 
        page: Any, 
        field_config: Dict[str, Any]
    ) -> Any:
        """提取单个字段"""
        selector = field_config.get("selector", "")
        field_type = field_config.get("type", "text")
        multiple = field_config.get("multiple", False)
        default = field_config.get("default")
        
        if not selector:
            return default
        
        if field_type == "text":
            return await self.extract_text(page, selector, multiple) or default
        elif field_type == "attribute":
            attr = field_config.get("attribute", "")
            return await self.extract_attribute(page, selector, attr, multiple) or default
        elif field_type == "html":
            element = await page.query_selector(selector)
            if element:
                return await element.inner_html()
            return default
        elif field_type == "table":
            return await self.extract_table(page, selector)
        else:
            return await self.extract_text(page, selector, multiple) or default
    
    async def _extract_field_at_index(
        self, 
        page: Any, 
        field_config: Dict[str, Any],
        index: int
    ) -> Any:
        """提取指定索引的字段"""
        selector = field_config.get("selector", "")
        field_type = field_config.get("type", "text")
        default = field_config.get("default")
        
        if not selector:
            return default
        
        elements = await page.query_selector_all(selector)
        if index >= len(elements):
            return default
        
        element = elements[index]
        
        if field_type == "text":
            return await element.text_content() or default
        elif field_type == "attribute":
            attr = field_config.get("attribute", "")
            return await element.get_attribute(attr) or default
        elif field_type == "html":
            return await element.inner_html()
        else:
            return await element.text_content() or default
    
    async def _extract_field_from_element(
        self, 
        element: Any, 
        field_config: Dict[str, Any]
    ) -> Any:
        """从元素中提取字段"""
        selector = field_config.get("selector", "")
        field_type = field_config.get("type", "text")
        default = field_config.get("default")
        
        target = element
        if selector:
            target = await element.query_selector(selector)
            if not target:
                return default
        
        if field_type == "text":
            return await target.text_content() or default
        elif field_type == "attribute":
            attr = field_config.get("attribute", "")
            return await target.get_attribute(attr) or default
        elif field_type == "html":
            return await target.inner_html()
        else:
            return await target.text_content() or default
    
    async def _handle_pagination(
        self, 
        page: Any, 
        schema: ExtractionSchema,
        initial_data: List[Dict[str, Any]],
        errors: List[str]
    ) -> tuple[List[Dict[str, Any]], int]:
        """处理分页"""
        if not schema.pagination:
            return initial_data, 1
        
        pagination = schema.pagination
        next_selector = pagination.get("next_selector", "")
        max_pages = pagination.get("max_pages", 10)
        wait_time = pagination.get("wait_time", 1000)
        stop_selector = pagination.get("stop_selector")
        
        all_data = list(initial_data)
        page_count = 1
        
        while page_count < max_pages:
            # 检查停止条件
            if stop_selector:
                stop_element = await page.query_selector(stop_selector)
                if stop_element:
                    break
            
            # 查找下一页按钮
            next_button = await page.query_selector(next_selector)
            if not next_button:
                break
            
            # 检查按钮是否可点击
            is_disabled = await next_button.get_attribute("disabled")
            if is_disabled:
                break
            
            try:
                # 点击下一页
                await next_button.click()
                
                # 等待页面加载
                await page.wait_for_timeout(wait_time)
                
                # 提取当前页数据
                page_data = await self._extract_list(page, schema.fields, errors)
                
                if not page_data:
                    break
                
                all_data.extend(page_data)
                page_count += 1
                
            except Exception as e:
                errors.append(f"Pagination failed at page {page_count + 1}: {str(e)}")
                break
        
        return all_data, page_count
    
    async def _get_page_content(self, page: Any) -> str:
        """获取页面文本内容"""
        try:
            # 获取主要内容区域的文本
            content = await page.evaluate("""
                () => {
                    // 移除脚本和样式
                    const clone = document.body.cloneNode(true);
                    const scripts = clone.querySelectorAll('script, style, noscript');
                    scripts.forEach(el => el.remove());
                    
                    // 获取文本内容
                    return clone.innerText || clone.textContent || '';
                }
            """)
            return content
        except Exception:
            return ""
    
    def _build_extraction_system_prompt(self, output_schema: Dict[str, Any]) -> str:
        """构建 LLM 提取的系统提示"""
        schema_str = json.dumps(output_schema, ensure_ascii=False, indent=2)
        
        return f"""你是一个数据提取助手。你的任务是从给定的网页内容中提取结构化数据。

请严格按照以下 JSON Schema 格式输出提取的数据：
{schema_str}

注意事项：
1. 只输出 JSON 数据，不要包含任何其他文字说明
2. 如果某个字段无法提取，使用 null 或空字符串
3. 确保输出的 JSON 格式正确，可以被解析
4. 保持数据的原始格式，不要添加额外的处理"""
    
    async def _call_llm(
        self, 
        system_prompt: str, 
        user_prompt: str
    ) -> Optional[str]:
        """调用 LLM API"""
        try:
            async with httpx.AsyncClient(timeout=self.llm_config.timeout) as client:
                response = await client.post(
                    f"{self.llm_config.gateway_url}/v1/chat/completions",
                    json={
                        "model": self.llm_config.model,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                        "temperature": 0.1,
                    },
                    headers={"Content-Type": "application/json"},
                )
                
                if response.status_code == 200:
                    data = response.json()
                    return data["choices"][0]["message"]["content"]
                
                return None
                
        except Exception:
            return None
    
    def _parse_llm_response(self, response: str) -> Any:
        """解析 LLM 响应中的 JSON"""
        # 尝试直接解析
        try:
            return json.loads(response)
        except json.JSONDecodeError:
            pass
        
        # 尝试提取 JSON 代码块
        json_match = re.search(r'```(?:json)?\s*([\s\S]*?)\s*```', response)
        if json_match:
            try:
                return json.loads(json_match.group(1))
            except json.JSONDecodeError:
                pass
        
        # 尝试找到 JSON 对象或数组
        json_match = re.search(r'(\{[\s\S]*\}|\[[\s\S]*\])', response)
        if json_match:
            try:
                return json.loads(json_match.group(1))
            except json.JSONDecodeError:
                pass
        
        return None
    
    def _validate_schema(
        self, 
        data: Any, 
        schema: Dict[str, Any]
    ) -> List[str]:
        """
        验证数据是否符合 JSON Schema
        
        简化的 schema 验证，支持基本类型检查
        """
        errors = []
        
        if data is None:
            errors.append("Data is null")
            return errors
        
        schema_type = schema.get("type")
        
        if schema_type == "object":
            if not isinstance(data, dict):
                errors.append(f"Expected object, got {type(data).__name__}")
                return errors
            
            # 检查必需字段
            required = schema.get("required", [])
            for field in required:
                if field not in data:
                    errors.append(f"Missing required field: {field}")
            
            # 检查属性类型
            properties = schema.get("properties", {})
            for prop_name, prop_schema in properties.items():
                if prop_name in data:
                    prop_errors = self._validate_schema(data[prop_name], prop_schema)
                    errors.extend([f"{prop_name}: {e}" for e in prop_errors])
        
        elif schema_type == "array":
            if not isinstance(data, list):
                errors.append(f"Expected array, got {type(data).__name__}")
                return errors
            
            # 检查数组项
            items_schema = schema.get("items", {})
            for i, item in enumerate(data):
                item_errors = self._validate_schema(item, items_schema)
                errors.extend([f"[{i}]: {e}" for e in item_errors])
        
        elif schema_type == "string":
            if not isinstance(data, str):
                errors.append(f"Expected string, got {type(data).__name__}")
        
        elif schema_type == "number":
            if not isinstance(data, (int, float)):
                errors.append(f"Expected number, got {type(data).__name__}")
        
        elif schema_type == "integer":
            if not isinstance(data, int):
                errors.append(f"Expected integer, got {type(data).__name__}")
        
        elif schema_type == "boolean":
            if not isinstance(data, bool):
                errors.append(f"Expected boolean, got {type(data).__name__}")
        
        return errors


def create_extraction_schema(
    fields: Dict[str, Dict[str, Any]],
    is_list: bool = False,
    pagination: Optional[Dict[str, Any]] = None
) -> ExtractionSchema:
    """
    创建提取 schema 的便捷函数
    
    Args:
        fields: 字段配置
        is_list: 是否为列表提取
        pagination: 分页配置
        
    Returns:
        ExtractionSchema 对象
    """
    return ExtractionSchema(
        fields=fields,
        is_list=is_list,
        pagination=pagination,
    )
