"""
Session Manager for Playwright Automation MCP Server

会话管理模块，负责创建、保存、加载和管理多账号会话。
支持 Cookie 导入/导出（JSON, Netscape 格式）、localStorage/sessionStorage 持久化、
Session 与 Fingerprint 绑定。
"""

from __future__ import annotations

import json
import time
import uuid
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

from playwright_mcp.database import DatabaseManager
from playwright_mcp.models import Cookie, Session


# ============================================================================
# Session Manager Interface
# ============================================================================

class ISessionManager(ABC):
    """会话管理器接口"""
    
    @abstractmethod
    async def create(
        self, 
        name: str, 
        fingerprint_id: Optional[str] = None,
        expires_at: Optional[float] = None,
    ) -> Session:
        """创建新会话"""
        ...
    
    @abstractmethod
    async def load(self, session_id: str) -> Optional[Session]:
        """按 ID 加载会话"""
        ...
    
    @abstractmethod
    async def load_by_name(self, name: str) -> Optional[Session]:
        """按名称加载会话"""
        ...
    
    @abstractmethod
    async def save(self, session: Session) -> None:
        """保存会话"""
        ...
    
    @abstractmethod
    async def delete(self, session_id: str) -> bool:
        """删除会话"""
        ...
    
    @abstractmethod
    async def list_all(self) -> List[Session]:
        """列出所有会话"""
        ...
    
    @abstractmethod
    async def export_cookies(self, session_id: str, format: str = "json") -> str:
        """导出会话 Cookie"""
        ...
    
    @abstractmethod
    async def import_cookies(
        self, 
        name: str, 
        data: str, 
        format: str = "json",
        fingerprint_id: Optional[str] = None,
    ) -> Session:
        """从数据导入 Cookie 创建会话"""
        ...
    
    @abstractmethod
    async def inject_cookies(self, session: Session, browser_context: Any) -> None:
        """将会话 Cookie 注入到浏览器上下文"""
        ...
    
    @abstractmethod
    async def extract_cookies(self, browser_context: Any) -> List[Cookie]:
        """从浏览器上下文提取 Cookie"""
        ...
    
    @abstractmethod
    async def inject_storage(self, session: Session, page: Any) -> None:
        """将 localStorage/sessionStorage 注入到页面"""
        ...
    
    @abstractmethod
    async def extract_storage(self, page: Any) -> Dict[str, Dict[str, str]]:
        """从页面提取 localStorage/sessionStorage"""
        ...


# ============================================================================
# Session Manager Implementation
# ============================================================================

class SessionManager(ISessionManager):
    """
    会话管理器实现
    
    负责创建、保存、加载和管理多账号会话。
    支持 Cookie 导入/导出、localStorage/sessionStorage 持久化、
    Session 与 Fingerprint 绑定。
    """
    
    def __init__(self, db_manager: DatabaseManager):
        """
        初始化会话管理器
        
        Args:
            db_manager: 数据库管理器实例
        """
        self.db_manager = db_manager
    
    async def create(
        self, 
        name: str, 
        fingerprint_id: Optional[str] = None,
        expires_at: Optional[float] = None,
    ) -> Session:
        """
        创建新会话
        
        Args:
            name: 会话名称
            fingerprint_id: 关联的指纹 ID（可选）
            expires_at: 过期时间戳（可选）
            
        Returns:
            Session: 创建的会话对象
        """
        current_time = time.time()
        
        session = Session(
            id=str(uuid.uuid4()),
            name=name,
            cookies=[],
            local_storage={},
            session_storage={},
            fingerprint_id=fingerprint_id,
            created_at=current_time,
            updated_at=current_time,
            expires_at=expires_at,
        )
        
        return session
    
    async def load(self, session_id: str) -> Optional[Session]:
        """
        按 ID 加载会话
        
        Args:
            session_id: 会话 ID
            
        Returns:
            Optional[Session]: 会话对象，不存在返回 None
        """
        row = self.db_manager.fetch_one(
            "SELECT * FROM sessions WHERE id = ?",
            (session_id,)
        )
        
        if row is None:
            return None
        
        return self._row_to_session(row)
    
    async def load_by_name(self, name: str) -> Optional[Session]:
        """
        按名称加载会话
        
        Args:
            name: 会话名称
            
        Returns:
            Optional[Session]: 会话对象，不存在返回 None
        """
        row = self.db_manager.fetch_one(
            "SELECT * FROM sessions WHERE name = ?",
            (name,)
        )
        
        if row is None:
            return None
        
        return self._row_to_session(row)
    
    async def save(self, session: Session) -> None:
        """
        保存会话到数据库
        
        Args:
            session: 会话对象
        """
        # 更新 updated_at 时间戳
        session.updated_at = time.time()
        
        with self.db_manager.get_cursor() as cursor:
            cursor.execute(
                """
                INSERT OR REPLACE INTO sessions 
                (id, name, cookies, local_storage, session_storage, fingerprint_id, 
                 created_at, updated_at, expires_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    session.id,
                    session.name,
                    json.dumps([c.to_dict() for c in session.cookies], ensure_ascii=False),
                    json.dumps(session.local_storage, ensure_ascii=False),
                    json.dumps(session.session_storage, ensure_ascii=False),
                    session.fingerprint_id,
                    session.created_at,
                    session.updated_at,
                    session.expires_at,
                )
            )
    
    async def delete(self, session_id: str) -> bool:
        """
        删除会话
        
        Args:
            session_id: 会话 ID
            
        Returns:
            bool: 是否删除成功
        """
        with self.db_manager.get_cursor() as cursor:
            cursor.execute(
                "DELETE FROM sessions WHERE id = ?",
                (session_id,)
            )
            return cursor.rowcount > 0
    
    async def list_all(self) -> List[Session]:
        """
        列出所有会话
        
        Returns:
            List[Session]: 会话列表
        """
        rows = self.db_manager.fetch_all(
            "SELECT * FROM sessions ORDER BY updated_at DESC"
        )
        
        return [self._row_to_session(row) for row in rows]
    
    async def list_active(self) -> List[Session]:
        """
        列出所有未过期的会话
        
        Returns:
            List[Session]: 未过期的会话列表
        """
        current_time = time.time()
        rows = self.db_manager.fetch_all(
            """
            SELECT * FROM sessions 
            WHERE expires_at IS NULL OR expires_at > ?
            ORDER BY updated_at DESC
            """,
            (current_time,)
        )
        
        return [self._row_to_session(row) for row in rows]
    
    async def export_cookies(self, session_id: str, format: str = "json") -> str:
        """
        导出会话 Cookie
        
        Args:
            session_id: 会话 ID
            format: 导出格式，支持 "json" 和 "netscape"
            
        Returns:
            str: 导出的 Cookie 数据
            
        Raises:
            ValueError: 会话不存在或格式不支持
        """
        session = await self.load(session_id)
        if session is None:
            raise ValueError(f"Session not found: {session_id}")
        
        if format == "json":
            return self._export_cookies_json(session.cookies)
        elif format == "netscape":
            return self._export_cookies_netscape(session.cookies)
        else:
            raise ValueError(f"Unsupported export format: {format}")
    
    async def import_cookies(
        self, 
        name: str, 
        data: str, 
        format: str = "json",
        fingerprint_id: Optional[str] = None,
    ) -> Session:
        """
        从数据导入 Cookie 创建会话
        
        Args:
            name: 会话名称
            data: Cookie 数据
            format: 数据格式，支持 "json" 和 "netscape"
            fingerprint_id: 关联的指纹 ID（可选）
            
        Returns:
            Session: 创建的会话对象
            
        Raises:
            ValueError: 格式不支持或数据解析失败
        """
        if format == "json":
            cookies = self._import_cookies_json(data)
        elif format == "netscape":
            cookies = self._import_cookies_netscape(data)
        else:
            raise ValueError(f"Unsupported import format: {format}")
        
        # 创建新会话
        session = await self.create(name, fingerprint_id=fingerprint_id)
        session.cookies = cookies
        
        return session
    
    async def inject_cookies(self, session: Session, browser_context: Any) -> None:
        """
        将会话 Cookie 注入到浏览器上下文
        
        Args:
            session: 会话对象
            browser_context: Playwright 浏览器上下文
        """
        if not session.cookies:
            return
        
        # 转换为 Playwright Cookie 格式
        playwright_cookies = []
        for cookie in session.cookies:
            pc = {
                "name": cookie.name,
                "value": cookie.value,
                "domain": cookie.domain,
                "path": cookie.path,
                "httpOnly": cookie.http_only,
                "secure": cookie.secure,
                "sameSite": cookie.same_site,
            }
            if cookie.expires is not None:
                pc["expires"] = cookie.expires
            playwright_cookies.append(pc)
        
        # 注入 Cookie
        await browser_context.add_cookies(playwright_cookies)
    
    async def extract_cookies(self, browser_context: Any) -> List[Cookie]:
        """
        从浏览器上下文提取 Cookie
        
        Args:
            browser_context: Playwright 浏览器上下文
            
        Returns:
            List[Cookie]: Cookie 列表
        """
        playwright_cookies = await browser_context.cookies()
        
        cookies = []
        for pc in playwright_cookies:
            cookie = Cookie(
                name=pc["name"],
                value=pc["value"],
                domain=pc["domain"],
                path=pc.get("path", "/"),
                expires=pc.get("expires"),
                http_only=pc.get("httpOnly", False),
                secure=pc.get("secure", False),
                same_site=pc.get("sameSite", "Lax"),
            )
            cookies.append(cookie)
        
        return cookies
    
    async def inject_storage(self, session: Session, page: Any) -> None:
        """
        将 localStorage/sessionStorage 注入到页面
        
        Args:
            session: 会话对象
            page: Playwright 页面对象
        """
        # 注入 localStorage
        if session.local_storage:
            local_storage_script = self._build_storage_injection_script(
                "localStorage", session.local_storage
            )
            await page.evaluate(local_storage_script)
        
        # 注入 sessionStorage
        if session.session_storage:
            session_storage_script = self._build_storage_injection_script(
                "sessionStorage", session.session_storage
            )
            await page.evaluate(session_storage_script)
    
    async def extract_storage(self, page: Any) -> Dict[str, Dict[str, str]]:
        """
        从页面提取 localStorage/sessionStorage
        
        Args:
            page: Playwright 页面对象
            
        Returns:
            Dict[str, Dict[str, str]]: 包含 local_storage 和 session_storage 的字典
        """
        # 提取 localStorage
        local_storage = await page.evaluate("""
            () => {
                const items = {};
                for (let i = 0; i < localStorage.length; i++) {
                    const key = localStorage.key(i);
                    items[key] = localStorage.getItem(key);
                }
                return items;
            }
        """)
        
        # 提取 sessionStorage
        session_storage = await page.evaluate("""
            () => {
                const items = {};
                for (let i = 0; i < sessionStorage.length; i++) {
                    const key = sessionStorage.key(i);
                    items[key] = sessionStorage.getItem(key);
                }
                return items;
            }
        """)
        
        return {
            "local_storage": local_storage or {},
            "session_storage": session_storage or {},
        }
    
    async def update_from_browser(
        self, 
        session: Session, 
        browser_context: Any, 
        page: Any
    ) -> Session:
        """
        从浏览器更新会话数据
        
        Args:
            session: 会话对象
            browser_context: Playwright 浏览器上下文
            page: Playwright 页面对象
            
        Returns:
            Session: 更新后的会话对象
        """
        # 提取 Cookie
        session.cookies = await self.extract_cookies(browser_context)
        
        # 提取 Storage
        storage = await self.extract_storage(page)
        session.local_storage = storage["local_storage"]
        session.session_storage = storage["session_storage"]
        
        # 更新时间戳
        session.updated_at = time.time()
        
        return session
    
    async def is_expired(self, session: Session) -> bool:
        """
        检查会话是否已过期
        
        Args:
            session: 会话对象
            
        Returns:
            bool: 是否已过期
        """
        if session.expires_at is None:
            return False
        return time.time() > session.expires_at
    
    async def refresh_expiration(
        self, 
        session: Session, 
        duration_seconds: float = 86400 * 7  # 默认 7 天
    ) -> Session:
        """
        刷新会话过期时间
        
        Args:
            session: 会话对象
            duration_seconds: 延长的秒数，默认 7 天
            
        Returns:
            Session: 更新后的会话对象
        """
        session.expires_at = time.time() + duration_seconds
        session.updated_at = time.time()
        return session
    
    def _row_to_session(self, row) -> Session:
        """
        将数据库行转换为 Session 对象
        
        Args:
            row: 数据库行
            
        Returns:
            Session: 会话对象
        """
        return Session(
            id=row["id"],
            name=row["name"],
            cookies=[Cookie.from_dict(c) for c in json.loads(row["cookies"])],
            local_storage=json.loads(row["local_storage"]) if row["local_storage"] else {},
            session_storage=json.loads(row["session_storage"]) if row["session_storage"] else {},
            fingerprint_id=row["fingerprint_id"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            expires_at=row["expires_at"],
        )
    
    def _export_cookies_json(self, cookies: List[Cookie]) -> str:
        """
        导出 Cookie 为 JSON 格式
        
        Args:
            cookies: Cookie 列表
            
        Returns:
            str: JSON 字符串
        """
        return json.dumps(
            [c.to_dict() for c in cookies],
            ensure_ascii=False,
            indent=2
        )
    
    def _export_cookies_netscape(self, cookies: List[Cookie]) -> str:
        """
        导出 Cookie 为 Netscape 格式
        
        Netscape 格式每行包含：
        domain, flag, path, secure, expiration, name, value
        
        Note: Cookie values are URL-encoded to handle special characters
        (tabs, newlines, etc.) that would break the tab-separated format.
        
        Args:
            cookies: Cookie 列表
            
        Returns:
            str: Netscape 格式字符串
        """
        from urllib.parse import quote, unquote
        
        lines = ["# Netscape HTTP Cookie File"]
        lines.append("# https://curl.se/docs/http-cookies.html")
        lines.append("# This file was generated by Playwright MCP Session Manager")
        lines.append("# Note: Cookie values are URL-encoded")
        lines.append("")
        
        for cookie in cookies:
            # domain flag: TRUE if domain starts with dot
            domain_flag = "TRUE" if cookie.domain.startswith(".") else "FALSE"
            # secure flag
            secure_flag = "TRUE" if cookie.secure else "FALSE"
            # expiration: 0 for session cookies
            expiration = str(int(cookie.expires)) if cookie.expires else "0"
            # URL-encode the value to handle special characters
            encoded_value = quote(cookie.value, safe='')
            
            line = "\t".join([
                cookie.domain,
                domain_flag,
                cookie.path,
                secure_flag,
                expiration,
                cookie.name,
                encoded_value,
            ])
            lines.append(line)
        
        return "\n".join(lines)
    
    def _import_cookies_json(self, data: str) -> List[Cookie]:
        """
        从 JSON 格式导入 Cookie
        
        Args:
            data: JSON 字符串
            
        Returns:
            List[Cookie]: Cookie 列表
        """
        cookie_dicts = json.loads(data)
        return [Cookie.from_dict(c) for c in cookie_dicts]
    
    def _import_cookies_netscape(self, data: str) -> List[Cookie]:
        """
        从 Netscape 格式导入 Cookie
        
        Note: Cookie values are URL-decoded since they were encoded during export.
        
        Args:
            data: Netscape 格式字符串
            
        Returns:
            List[Cookie]: Cookie 列表
        """
        from urllib.parse import quote, unquote
        
        cookies = []
        
        for line in data.strip().split("\n"):
            # 跳过注释和空行
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            
            parts = line.split("\t")
            if len(parts) < 7:
                continue
            
            domain, domain_flag, path, secure_flag, expiration, name, value = parts[:7]
            
            # URL-decode the value
            decoded_value = unquote(value)
            
            # 解析过期时间
            expires = None
            if expiration and expiration != "0":
                try:
                    expires = float(expiration)
                except ValueError:
                    pass
            
            cookie = Cookie(
                name=name,
                value=decoded_value,
                domain=domain,
                path=path,
                expires=expires,
                http_only=False,  # Netscape 格式不包含 httpOnly
                secure=secure_flag.upper() == "TRUE",
                same_site="Lax",  # Netscape 格式不包含 sameSite
            )
            cookies.append(cookie)
        
        return cookies
    
    def _build_storage_injection_script(
        self, 
        storage_type: str, 
        data: Dict[str, str]
    ) -> str:
        """
        构建 Storage 注入脚本
        
        Args:
            storage_type: "localStorage" 或 "sessionStorage"
            data: 要注入的数据
            
        Returns:
            str: JavaScript 脚本
        """
        data_json = json.dumps(data, ensure_ascii=False)
        
        return f"""
        (function() {{
            const data = {data_json};
            for (const [key, value] of Object.entries(data)) {{
                {storage_type}.setItem(key, value);
            }}
        }})();
        """
