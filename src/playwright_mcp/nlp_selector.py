"""
NLP Selector for Playwright Automation MCP Server

自然语言转 CSS/XPath 选择器模块。
通过 LLM 将自然语言描述转换为可执行的选择器，并支持 SQLite 缓存。
"""

from __future__ import annotations

import json
import re
import time
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import httpx

from playwright_mcp.database import DatabaseManager
from playwright_mcp.models import (
    SelectorCandidate,
    SelectorCache,
    NLPSelectorConfig,
    ErrorCode,
)


# ============================================================================
# Exceptions
# ============================================================================

class NLPSelectorError(Exception):
    """NLP 选择器错误基类"""
    pass


class LLMConversionError(NLPSelectorError):
    """LLM 转换错误"""
    
    def __init__(self, message: str, error_code: ErrorCode = ErrorCode.NLP_CONVERSION_FAILED):
        self.error_code = error_code
        super().__init__(message)


class SelectorCacheError(NLPSelectorError):
    """选择器缓存错误"""
    pass


# ============================================================================
# Selector Version History
# ============================================================================

@dataclass
class SelectorVersion:
    """选择器版本历史记录"""
    id: str
    cache_id: str
    selector: str
    selector_type: str
    version: int
    created_at: float = field(default_factory=time.time)
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "id": self.id,
            "cache_id": self.cache_id,
            "selector": self.selector,
            "selector_type": self.selector_type,
            "version": self.version,
            "created_at": self.created_at,
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "SelectorVersion":
        """从字典创建"""
        return cls(
            id=data["id"],
            cache_id=data["cache_id"],
            selector=data["selector"],
            selector_type=data.get("selector_type", "css"),
            version=data["version"],
            created_at=data.get("created_at", time.time()),
        )


# ============================================================================
# NLP Selector Interface
# ============================================================================

class INLPSelector(ABC):
    """NLP 选择器接口"""
    
    @abstractmethod
    async def convert(
        self, 
        description: str, 
        page_url: str, 
        dom_snapshot: str,
        context_hints: Optional[Dict[str, Any]] = None,
    ) -> List[SelectorCandidate]:
        """
        将自然语言描述转换为选择器
        
        Args:
            description: 自然语言描述
            page_url: 页面 URL
            dom_snapshot: DOM 快照
            context_hints: 上下文提示（可选）
            
        Returns:
            选择器候选列表
        """
        ...
    
    @abstractmethod
    async def get_cached(
        self, 
        description: str, 
        url_pattern: str,
    ) -> Optional[SelectorCache]:
        """
        获取缓存的选择器
        
        Args:
            description: 自然语言描述
            url_pattern: URL 模式
            
        Returns:
            缓存的选择器，如果不存在返回 None
        """
        ...
    
    @abstractmethod
    async def update_cache(
        self, 
        cache_id: str, 
        new_selector: str,
        selector_type: str = "css",
    ) -> None:
        """
        更新缓存的选择器
        
        Args:
            cache_id: 缓存 ID
            new_selector: 新选择器
            selector_type: 选择器类型
        """
        ...
    
    @abstractmethod
    async def record_success(self, cache_id: str) -> None:
        """记录选择器使用成功"""
        ...
    
    @abstractmethod
    async def record_failure(self, cache_id: str) -> None:
        """记录选择器使用失败"""
        ...
    
    @abstractmethod
    async def get_version_history(
        self, 
        cache_id: str,
    ) -> List[SelectorVersion]:
        """
        获取选择器版本历史
        
        Args:
            cache_id: 缓存 ID
            
        Returns:
            版本历史列表
        """
        ...


# ============================================================================
# LLM Client for NLP Conversion
# ============================================================================

class LLMClient:
    """LLM 客户端，用于调用 llm_gateway"""
    
    # 系统提示词
    SYSTEM_PROMPT = """You are an expert web automation assistant that converts natural language descriptions of web elements into CSS or XPath selectors.

Given a natural language description of a web element and the page's DOM structure, you should:
1. Analyze the DOM to find matching elements
2. Generate the most specific and reliable selector
3. Prefer CSS selectors over XPath when possible
4. Consider element attributes, text content, and position in the DOM
5. Return multiple candidates if there are ambiguous matches

Output format (JSON):
{
    "candidates": [
        {
            "selector": "CSS or XPath selector string",
            "selector_type": "css" or "xpath",
            "confidence": 0.0-1.0,
            "description": "Brief explanation of why this selector was chosen"
        }
    ]
}

Rules:
- Always return valid JSON
- Confidence should reflect how well the selector matches the description
- If no matching element is found, return an empty candidates array
- Prefer ID selectors (#id) when available
- Use data attributes (data-*) when they provide unique identification
- Avoid overly specific selectors that may break with minor DOM changes
- Consider accessibility attributes (aria-*, role) for better reliability"""

    def __init__(
        self, 
        gateway_url: str = "http://localhost:8000",
        model: str = "deepseek-chat",
        timeout: float = 30.0,
    ):
        """
        初始化 LLM 客户端
        
        Args:
            gateway_url: LLM Gateway URL
            model: 模型名称
            timeout: 请求超时时间
        """
        self.gateway_url = gateway_url.rstrip("/")
        self.model = model
        self.timeout = timeout
        self._client: Optional[httpx.AsyncClient] = None
    
    async def _get_client(self) -> httpx.AsyncClient:
        """获取 HTTP 客户端"""
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=httpx.Timeout(self.timeout),
                follow_redirects=True,
            )
        return self._client
    
    async def close(self) -> None:
        """关闭客户端"""
        if self._client is not None:
            await self._client.aclose()
            self._client = None
    
    async def convert_to_selector(
        self,
        description: str,
        dom_snapshot: str,
        page_url: str,
        context_hints: Optional[Dict[str, Any]] = None,
    ) -> List[SelectorCandidate]:
        """
        调用 LLM 将自然语言转换为选择器
        
        Args:
            description: 自然语言描述
            dom_snapshot: DOM 快照
            page_url: 页面 URL
            context_hints: 上下文提示
            
        Returns:
            选择器候选列表
            
        Raises:
            LLMConversionError: 转换失败
        """
        # 构建用户消息
        user_message = self._build_user_message(
            description, dom_snapshot, page_url, context_hints
        )
        
        # 调用 LLM
        try:
            client = await self._get_client()
            response = await client.post(
                f"{self.gateway_url}/v1/chat/completions",
                json={
                    "model": self.model,
                    "messages": [
                        {"role": "system", "content": self.SYSTEM_PROMPT},
                        {"role": "user", "content": user_message},
                    ],
                    "temperature": 0.1,  # 低温度以获得更确定的结果
                    "max_tokens": 2000,
                },
                headers={"Content-Type": "application/json"},
            )
            response.raise_for_status()
            
            data = response.json()
            content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
            
            # 解析响应
            return self._parse_llm_response(content)
            
        except httpx.HTTPStatusError as e:
            raise LLMConversionError(
                f"LLM Gateway returned error: {e.response.status_code}",
                ErrorCode.LLM_GATEWAY_ERROR,
            )
        except httpx.RequestError as e:
            raise LLMConversionError(
                f"Failed to connect to LLM Gateway: {e}",
                ErrorCode.LLM_GATEWAY_ERROR,
            )
        except Exception as e:
            raise LLMConversionError(
                f"LLM conversion failed: {e}",
                ErrorCode.NLP_CONVERSION_FAILED,
            )
    
    def _build_user_message(
        self,
        description: str,
        dom_snapshot: str,
        page_url: str,
        context_hints: Optional[Dict[str, Any]] = None,
    ) -> str:
        """构建用户消息"""
        parts = [
            f"Page URL: {page_url}",
            f"\nElement Description: {description}",
        ]
        
        if context_hints:
            parts.append(f"\nContext Hints: {json.dumps(context_hints, ensure_ascii=False)}")
        
        parts.append(f"\nDOM Structure:\n```html\n{dom_snapshot}\n```")
        parts.append("\nPlease provide CSS/XPath selectors for the described element.")
        
        return "\n".join(parts)
    
    def _parse_llm_response(self, content: str) -> List[SelectorCandidate]:
        """解析 LLM 响应"""
        # 尝试提取 JSON
        json_match = re.search(r'\{[\s\S]*\}', content)
        if not json_match:
            raise LLMConversionError(
                "LLM response does not contain valid JSON",
                ErrorCode.LLM_RESPONSE_INVALID,
            )
        
        try:
            data = json.loads(json_match.group())
        except json.JSONDecodeError as e:
            raise LLMConversionError(
                f"Failed to parse LLM response JSON: {e}",
                ErrorCode.LLM_RESPONSE_INVALID,
            )
        
        candidates = []
        for item in data.get("candidates", []):
            candidates.append(SelectorCandidate(
                selector=item.get("selector", ""),
                selector_type=item.get("selector_type", "css"),
                confidence=float(item.get("confidence", 0.0)),
                description=item.get("description", ""),
            ))
        
        return candidates


# ============================================================================
# URL Pattern Utilities
# ============================================================================

def extract_url_pattern(url: str) -> str:
    """
    从 URL 提取模式（用于缓存匹配）
    
    Args:
        url: 完整 URL
        
    Returns:
        URL 模式（域名 + 路径模式）
    """
    try:
        parsed = urlparse(url)
        # 提取域名和路径
        domain = parsed.netloc
        path = parsed.path
        
        # 将路径中的数字替换为通配符
        # 例如: /user/123/profile -> /user/*/profile
        path_pattern = re.sub(r'/\d+', '/*', path)
        
        # 移除查询参数和片段
        return f"{domain}{path_pattern}"
    except Exception:
        return url


def match_url_pattern(url: str, pattern: str) -> bool:
    """
    检查 URL 是否匹配模式
    
    Args:
        url: 完整 URL
        pattern: URL 模式
        
    Returns:
        是否匹配
    """
    url_pattern = extract_url_pattern(url)
    
    # 将模式中的 * 转换为正则表达式
    regex_pattern = pattern.replace("*", "[^/]+")
    regex_pattern = f"^{regex_pattern}$"
    
    return bool(re.match(regex_pattern, url_pattern))


# ============================================================================
# NLP Selector Implementation
# ============================================================================

class NLPSelector(INLPSelector):
    """
    NLP 选择器实现
    
    通过 LLM 将自然语言描述转换为 CSS/XPath 选择器，
    并使用 SQLite 缓存提高性能。
    """
    
    # 版本历史表 Schema
    VERSION_HISTORY_SCHEMA = """
    CREATE TABLE IF NOT EXISTS selector_version_history (
        id TEXT PRIMARY KEY,
        cache_id TEXT NOT NULL,
        selector TEXT NOT NULL,
        selector_type TEXT DEFAULT 'css',
        version INTEGER NOT NULL,
        created_at REAL,
        FOREIGN KEY (cache_id) REFERENCES selector_cache(id)
    );
    CREATE INDEX IF NOT EXISTS idx_version_history_cache_id 
        ON selector_version_history(cache_id);
    """
    
    def __init__(
        self,
        db_manager: DatabaseManager,
        config: Optional[NLPSelectorConfig] = None,
    ):
        """
        初始化 NLP 选择器
        
        Args:
            db_manager: 数据库管理器
            config: NLP 选择器配置
        """
        self.db_manager = db_manager
        self.config = config or NLPSelectorConfig()
        self._llm_client: Optional[LLMClient] = None
        self._initialized = False
    
    async def initialize(self) -> None:
        """初始化选择器（创建版本历史表）"""
        if self._initialized:
            return
        
        with self.db_manager.get_connection() as conn:
            conn.executescript(self.VERSION_HISTORY_SCHEMA)
        
        self._initialized = True
    
    def _get_llm_client(self) -> LLMClient:
        """获取 LLM 客户端"""
        if self._llm_client is None:
            self._llm_client = LLMClient(
                gateway_url=self.config.llm_gateway_url,
                model=self.config.llm_model,
            )
        return self._llm_client
    
    async def close(self) -> None:
        """关闭资源"""
        if self._llm_client is not None:
            await self._llm_client.close()
            self._llm_client = None
    
    async def convert(
        self,
        description: str,
        page_url: str,
        dom_snapshot: str,
        context_hints: Optional[Dict[str, Any]] = None,
    ) -> List[SelectorCandidate]:
        """
        将自然语言描述转换为选择器
        
        Args:
            description: 自然语言描述
            page_url: 页面 URL
            dom_snapshot: DOM 快照
            context_hints: 上下文提示
            
        Returns:
            选择器候选列表
        """
        await self.initialize()
        
        url_pattern = extract_url_pattern(page_url)
        
        # 如果启用缓存，先尝试从缓存获取
        if self.config.cache_enabled:
            cached = await self.get_cached(description, url_pattern)
            if cached is not None:
                # 返回缓存的选择器作为候选
                return [SelectorCandidate(
                    selector=cached.selector,
                    selector_type=cached.selector_type,
                    confidence=1.0,  # 缓存的选择器置信度为 1
                    description=f"Cached selector (version {cached.version})",
                )]
        
        # 截断 DOM 快照
        truncated_dom = dom_snapshot[:self.config.max_dom_length]
        if len(dom_snapshot) > self.config.max_dom_length:
            truncated_dom += "\n<!-- DOM truncated -->"
        
        # 调用 LLM 转换
        llm_client = self._get_llm_client()
        candidates = await llm_client.convert_to_selector(
            description=description,
            dom_snapshot=truncated_dom,
            page_url=page_url,
            context_hints=context_hints,
        )
        
        # 如果有结果且启用缓存，保存到缓存
        if candidates and self.config.cache_enabled:
            best_candidate = max(candidates, key=lambda c: c.confidence)
            await self._save_to_cache(
                url_pattern=url_pattern,
                description=description,
                selector=best_candidate.selector,
                selector_type=best_candidate.selector_type,
            )
        
        return candidates
    
    async def get_cached(
        self,
        description: str,
        url_pattern: str,
    ) -> Optional[SelectorCache]:
        """获取缓存的选择器"""
        await self.initialize()
        
        row = self.db_manager.fetch_one(
            """
            SELECT * FROM selector_cache 
            WHERE url_pattern = ? AND nlp_description = ?
            """,
            (url_pattern, description),
        )
        
        if row is None:
            return None
        
        return SelectorCache(
            id=row["id"],
            url_pattern=row["url_pattern"],
            nlp_description=row["nlp_description"],
            selector=row["selector"],
            selector_type=row["selector_type"],
            version=row["version"],
            success_count=row["success_count"],
            fail_count=row["fail_count"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )
    
    async def get_cached_by_id(self, cache_id: str) -> Optional[SelectorCache]:
        """通过 ID 获取缓存的选择器"""
        await self.initialize()
        
        row = self.db_manager.fetch_one(
            "SELECT * FROM selector_cache WHERE id = ?",
            (cache_id,),
        )
        
        if row is None:
            return None
        
        return SelectorCache(
            id=row["id"],
            url_pattern=row["url_pattern"],
            nlp_description=row["nlp_description"],
            selector=row["selector"],
            selector_type=row["selector_type"],
            version=row["version"],
            success_count=row["success_count"],
            fail_count=row["fail_count"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )
    
    async def update_cache(
        self,
        cache_id: str,
        new_selector: str,
        selector_type: str = "css",
    ) -> None:
        """更新缓存的选择器"""
        await self.initialize()
        
        # 获取当前缓存
        current = await self.get_cached_by_id(cache_id)
        if current is None:
            raise SelectorCacheError(f"Cache entry not found: {cache_id}")
        
        # 保存当前版本到历史
        await self._save_version_history(
            cache_id=cache_id,
            selector=current.selector,
            selector_type=current.selector_type,
            version=current.version,
        )
        
        # 更新缓存
        new_version = current.version + 1
        with self.db_manager.get_cursor() as cursor:
            cursor.execute(
                """
                UPDATE selector_cache 
                SET selector = ?, selector_type = ?, version = ?, updated_at = ?
                WHERE id = ?
                """,
                (new_selector, selector_type, new_version, time.time(), cache_id),
            )
    
    async def record_success(self, cache_id: str) -> None:
        """记录选择器使用成功"""
        await self.initialize()
        
        with self.db_manager.get_cursor() as cursor:
            cursor.execute(
                """
                UPDATE selector_cache 
                SET success_count = success_count + 1, updated_at = ?
                WHERE id = ?
                """,
                (time.time(), cache_id),
            )
    
    async def record_failure(self, cache_id: str) -> None:
        """记录选择器使用失败"""
        await self.initialize()
        
        with self.db_manager.get_cursor() as cursor:
            cursor.execute(
                """
                UPDATE selector_cache 
                SET fail_count = fail_count + 1, updated_at = ?
                WHERE id = ?
                """,
                (time.time(), cache_id),
            )
    
    async def get_version_history(self, cache_id: str) -> List[SelectorVersion]:
        """获取选择器版本历史"""
        await self.initialize()
        
        rows = self.db_manager.fetch_all(
            """
            SELECT * FROM selector_version_history 
            WHERE cache_id = ? 
            ORDER BY version DESC
            """,
            (cache_id,),
        )
        
        return [
            SelectorVersion(
                id=row["id"],
                cache_id=row["cache_id"],
                selector=row["selector"],
                selector_type=row["selector_type"],
                version=row["version"],
                created_at=row["created_at"],
            )
            for row in rows
        ]
    
    async def rollback_to_version(
        self, 
        cache_id: str, 
        version: int,
    ) -> Optional[SelectorCache]:
        """
        回滚到指定版本
        
        Args:
            cache_id: 缓存 ID
            version: 目标版本号
            
        Returns:
            更新后的缓存，如果版本不存在返回 None
        """
        await self.initialize()
        
        # 查找目标版本
        row = self.db_manager.fetch_one(
            """
            SELECT * FROM selector_version_history 
            WHERE cache_id = ? AND version = ?
            """,
            (cache_id, version),
        )
        
        if row is None:
            return None
        
        # 更新缓存到目标版本
        await self.update_cache(
            cache_id=cache_id,
            new_selector=row["selector"],
            selector_type=row["selector_type"],
        )
        
        return await self.get_cached_by_id(cache_id)
    
    async def delete_cache(self, cache_id: str) -> bool:
        """
        删除缓存条目
        
        Args:
            cache_id: 缓存 ID
            
        Returns:
            是否删除成功
        """
        await self.initialize()
        
        with self.db_manager.get_cursor() as cursor:
            # 先删除版本历史
            cursor.execute(
                "DELETE FROM selector_version_history WHERE cache_id = ?",
                (cache_id,),
            )
            # 再删除缓存
            cursor.execute(
                "DELETE FROM selector_cache WHERE id = ?",
                (cache_id,),
            )
            return cursor.rowcount > 0
    
    async def list_cached_selectors(
        self,
        url_pattern: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[SelectorCache]:
        """
        列出缓存的选择器
        
        Args:
            url_pattern: URL 模式过滤（可选）
            limit: 返回数量限制
            offset: 偏移量
            
        Returns:
            缓存列表
        """
        await self.initialize()
        
        if url_pattern:
            rows = self.db_manager.fetch_all(
                """
                SELECT * FROM selector_cache 
                WHERE url_pattern LIKE ?
                ORDER BY updated_at DESC
                LIMIT ? OFFSET ?
                """,
                (f"%{url_pattern}%", limit, offset),
            )
        else:
            rows = self.db_manager.fetch_all(
                """
                SELECT * FROM selector_cache 
                ORDER BY updated_at DESC
                LIMIT ? OFFSET ?
                """,
                (limit, offset),
            )
        
        return [
            SelectorCache(
                id=row["id"],
                url_pattern=row["url_pattern"],
                nlp_description=row["nlp_description"],
                selector=row["selector"],
                selector_type=row["selector_type"],
                version=row["version"],
                success_count=row["success_count"],
                fail_count=row["fail_count"],
                created_at=row["created_at"],
                updated_at=row["updated_at"],
            )
            for row in rows
        ]
    
    async def _save_to_cache(
        self,
        url_pattern: str,
        description: str,
        selector: str,
        selector_type: str,
    ) -> str:
        """保存到缓存"""
        cache_id = str(uuid.uuid4())
        now = time.time()
        
        with self.db_manager.get_cursor() as cursor:
            cursor.execute(
                """
                INSERT OR REPLACE INTO selector_cache 
                (id, url_pattern, nlp_description, selector, selector_type, 
                 version, success_count, fail_count, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, 1, 0, 0, ?, ?)
                """,
                (cache_id, url_pattern, description, selector, selector_type, now, now),
            )
        
        return cache_id
    
    async def _save_version_history(
        self,
        cache_id: str,
        selector: str,
        selector_type: str,
        version: int,
    ) -> None:
        """保存版本历史"""
        version_id = str(uuid.uuid4())
        
        with self.db_manager.get_cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO selector_version_history 
                (id, cache_id, selector, selector_type, version, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (version_id, cache_id, selector, selector_type, version, time.time()),
            )


# ============================================================================
# Factory Function
# ============================================================================

def create_nlp_selector(
    db_manager: DatabaseManager,
    llm_gateway_url: str = "http://localhost:8000",
    llm_model: str = "deepseek-chat",
    cache_enabled: bool = True,
    auto_update_on_fail: bool = True,
    max_dom_length: int = 50000,
) -> NLPSelector:
    """
    创建 NLP 选择器实例
    
    Args:
        db_manager: 数据库管理器
        llm_gateway_url: LLM Gateway URL
        llm_model: LLM 模型名称
        cache_enabled: 是否启用缓存
        auto_update_on_fail: 失败时是否自动更新
        max_dom_length: DOM 快照最大长度
        
    Returns:
        NLPSelector 实例
    """
    config = NLPSelectorConfig(
        llm_gateway_url=llm_gateway_url,
        llm_model=llm_model,
        cache_enabled=cache_enabled,
        auto_update_on_fail=auto_update_on_fail,
        max_dom_length=max_dom_length,
    )
    return NLPSelector(db_manager=db_manager, config=config)
