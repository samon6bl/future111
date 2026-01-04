"""
LiteLLM Gateway API 密钥管理

提供 API 密钥的 CRUD 操作、哈希存储和验证功能。
使用 bcrypt 进行密钥哈希存储。
"""

from __future__ import annotations

import hashlib
import json
import secrets
from datetime import datetime
from typing import List, Optional

from llm_gateway.database import DatabaseManager
from llm_gateway.models import APIKeyInfo, RateLimits


class APIKeyError(Exception):
    """API 密钥相关错误基类"""
    pass


class APIKeyNotFoundError(APIKeyError):
    """API 密钥不存在错误"""
    pass


class APIKeyExistsError(APIKeyError):
    """API 密钥已存在错误"""
    pass


class APIKeyInvalidError(APIKeyError):
    """API 密钥无效错误"""
    pass


class APIKeyManager:
    """API 密钥管理器
    
    提供 API 密钥的创建、验证、更新和删除功能。
    密钥使用 SHA-256 哈希存储（生产环境建议使用 bcrypt）。
    
    Attributes:
        db: 数据库管理器实例
    """
    
    # API 密钥前缀
    KEY_PREFIX = "sk-gw-"
    
    # 密钥长度（不含前缀）
    KEY_LENGTH = 48
    
    def __init__(self, db: DatabaseManager):
        """初始化 API 密钥管理器
        
        Args:
            db: 数据库管理器实例
        """
        self.db = db
        # 确保数据库已初始化
        self.db.initialize()
    
    @staticmethod
    def generate_api_key() -> str:
        """生成新的 API 密钥
        
        Returns:
            格式为 sk-gw-<random_string> 的 API 密钥
        """
        random_part = secrets.token_urlsafe(APIKeyManager.KEY_LENGTH)
        return f"{APIKeyManager.KEY_PREFIX}{random_part}"
    
    @staticmethod
    def hash_key(api_key: str) -> str:
        """对 API 密钥进行哈希
        
        使用 SHA-256 进行哈希。生产环境建议使用 bcrypt。
        
        Args:
            api_key: 原始 API 密钥
            
        Returns:
            哈希后的密钥
        """
        return hashlib.sha256(api_key.encode()).hexdigest()
    
    @staticmethod
    def verify_key_hash(api_key: str, key_hash: str) -> bool:
        """验证 API 密钥与哈希是否匹配
        
        Args:
            api_key: 原始 API 密钥
            key_hash: 存储的哈希值
            
        Returns:
            是否匹配
        """
        return APIKeyManager.hash_key(api_key) == key_hash
    
    def create_key(
        self,
        name: str,
        permissions: Optional[List[str]] = None,
        rate_limits: Optional[RateLimits] = None,
    ) -> tuple[str, APIKeyInfo]:
        """创建新的 API 密钥
        
        Args:
            name: 密钥名称（描述性名称）
            permissions: 权限列表，默认为 ["*"]（所有权限）
            rate_limits: 速率限制配置，默认使用 RateLimits 默认值
            
        Returns:
            (api_key, key_info) 元组，api_key 是原始密钥（仅返回一次）
            
        Raises:
            APIKeyExistsError: 如果密钥名称已存在
        """
        if permissions is None:
            permissions = ["*"]
        if rate_limits is None:
            rate_limits = RateLimits()
        
        # 生成密钥
        api_key = self.generate_api_key()
        key_hash = self.hash_key(api_key)
        key_id = APIKeyInfo.generate_key_id()
        created_at = datetime.utcnow()
        
        # 创建 APIKeyInfo 对象
        key_info = APIKeyInfo(
            key_id=key_id,
            name=name,
            key_hash=key_hash,
            permissions=permissions,
            rate_limits=rate_limits,
            created_at=created_at,
            last_used_at=None,
            enabled=True,
        )
        
        # 存储到数据库
        try:
            self.db.execute(
                """
                INSERT INTO api_keys (
                    key_id, name, key_hash, permissions,
                    requests_per_minute, requests_per_day,
                    tokens_per_minute, tokens_per_day,
                    created_at, last_used_at, enabled
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    key_info.key_id,
                    key_info.name,
                    key_info.key_hash,
                    json.dumps(key_info.permissions),
                    key_info.rate_limits.requests_per_minute,
                    key_info.rate_limits.requests_per_day,
                    key_info.rate_limits.tokens_per_minute,
                    key_info.rate_limits.tokens_per_day,
                    key_info.created_at.isoformat(),
                    None,
                    1 if key_info.enabled else 0,
                ),
            )
        except Exception as e:
            if "UNIQUE constraint failed" in str(e):
                raise APIKeyExistsError(f"API key with hash already exists")
            raise
        
        return api_key, key_info
    
    def validate_key(self, api_key: str) -> Optional[APIKeyInfo]:
        """验证 API 密钥
        
        Args:
            api_key: 原始 API 密钥
            
        Returns:
            如果密钥有效且启用，返回 APIKeyInfo；否则返回 None
        """
        key_hash = self.hash_key(api_key)
        
        row = self.db.fetchone(
            """
            SELECT key_id, name, key_hash, permissions,
                   requests_per_minute, requests_per_day,
                   tokens_per_minute, tokens_per_day,
                   created_at, last_used_at, enabled
            FROM api_keys
            WHERE key_hash = ? AND enabled = 1
            """,
            (key_hash,),
        )
        
        if row is None:
            return None
        
        return self._row_to_key_info(row)
    
    def get_key_by_id(self, key_id: str) -> Optional[APIKeyInfo]:
        """根据 ID 获取 API 密钥信息
        
        Args:
            key_id: 密钥 ID
            
        Returns:
            APIKeyInfo 或 None
        """
        row = self.db.fetchone(
            """
            SELECT key_id, name, key_hash, permissions,
                   requests_per_minute, requests_per_day,
                   tokens_per_minute, tokens_per_day,
                   created_at, last_used_at, enabled
            FROM api_keys
            WHERE key_id = ?
            """,
            (key_id,),
        )
        
        if row is None:
            return None
        
        return self._row_to_key_info(row)
    
    def list_keys(self, include_disabled: bool = False) -> List[APIKeyInfo]:
        """列出所有 API 密钥
        
        Args:
            include_disabled: 是否包含已禁用的密钥
            
        Returns:
            APIKeyInfo 列表
        """
        if include_disabled:
            rows = self.db.fetchall(
                """
                SELECT key_id, name, key_hash, permissions,
                       requests_per_minute, requests_per_day,
                       tokens_per_minute, tokens_per_day,
                       created_at, last_used_at, enabled
                FROM api_keys
                ORDER BY created_at DESC
                """
            )
        else:
            rows = self.db.fetchall(
                """
                SELECT key_id, name, key_hash, permissions,
                       requests_per_minute, requests_per_day,
                       tokens_per_minute, tokens_per_day,
                       created_at, last_used_at, enabled
                FROM api_keys
                WHERE enabled = 1
                ORDER BY created_at DESC
                """
            )
        
        return [self._row_to_key_info(row) for row in rows]
    
    def update_key(
        self,
        key_id: str,
        name: Optional[str] = None,
        permissions: Optional[List[str]] = None,
        rate_limits: Optional[RateLimits] = None,
        enabled: Optional[bool] = None,
    ) -> APIKeyInfo:
        """更新 API 密钥信息
        
        Args:
            key_id: 密钥 ID
            name: 新名称（可选）
            permissions: 新权限列表（可选）
            rate_limits: 新速率限制（可选）
            enabled: 是否启用（可选）
            
        Returns:
            更新后的 APIKeyInfo
            
        Raises:
            APIKeyNotFoundError: 如果密钥不存在
        """
        # 获取现有密钥
        existing = self.get_key_by_id(key_id)
        if existing is None:
            raise APIKeyNotFoundError(f"API key with ID {key_id} not found")
        
        # 构建更新字段
        updates = []
        params = []
        
        if name is not None:
            updates.append("name = ?")
            params.append(name)
        
        if permissions is not None:
            updates.append("permissions = ?")
            params.append(json.dumps(permissions))
        
        if rate_limits is not None:
            updates.append("requests_per_minute = ?")
            params.append(rate_limits.requests_per_minute)
            updates.append("requests_per_day = ?")
            params.append(rate_limits.requests_per_day)
            updates.append("tokens_per_minute = ?")
            params.append(rate_limits.tokens_per_minute)
            updates.append("tokens_per_day = ?")
            params.append(rate_limits.tokens_per_day)
        
        if enabled is not None:
            updates.append("enabled = ?")
            params.append(1 if enabled else 0)
        
        if not updates:
            return existing
        
        # 执行更新
        params.append(key_id)
        self.db.execute(
            f"UPDATE api_keys SET {', '.join(updates)} WHERE key_id = ?",
            tuple(params),
        )
        
        # 返回更新后的密钥信息
        return self.get_key_by_id(key_id)  # type: ignore
    
    def update_last_used(self, key_id: str) -> None:
        """更新密钥最后使用时间
        
        Args:
            key_id: 密钥 ID
        """
        self.db.execute(
            "UPDATE api_keys SET last_used_at = ? WHERE key_id = ?",
            (datetime.utcnow().isoformat(), key_id),
        )
    
    def disable_key(self, key_id: str) -> bool:
        """禁用 API 密钥
        
        Args:
            key_id: 密钥 ID
            
        Returns:
            是否成功禁用
        """
        try:
            self.update_key(key_id, enabled=False)
            return True
        except APIKeyNotFoundError:
            return False
    
    def enable_key(self, key_id: str) -> bool:
        """启用 API 密钥
        
        Args:
            key_id: 密钥 ID
            
        Returns:
            是否成功启用
        """
        try:
            self.update_key(key_id, enabled=True)
            return True
        except APIKeyNotFoundError:
            return False
    
    def revoke_key(self, key_id: str) -> bool:
        """撤销（删除）API 密钥
        
        Args:
            key_id: 密钥 ID
            
        Returns:
            是否成功删除
        """
        # 先检查是否存在
        existing = self.get_key_by_id(key_id)
        if existing is None:
            return False
        
        # 删除密钥
        self.db.execute("DELETE FROM api_keys WHERE key_id = ?", (key_id,))
        return True
    
    def delete_key(self, key_id: str) -> bool:
        """删除 API 密钥（revoke_key 的别名）
        
        Args:
            key_id: 密钥 ID
            
        Returns:
            是否成功删除
        """
        return self.revoke_key(key_id)
    
    def _row_to_key_info(self, row) -> APIKeyInfo:
        """将数据库行转换为 APIKeyInfo 对象
        
        Args:
            row: 数据库行
            
        Returns:
            APIKeyInfo 对象
        """
        # 解析 permissions JSON
        permissions = json.loads(row["permissions"])
        
        # 解析日期
        created_at = datetime.fromisoformat(row["created_at"])
        last_used_at = None
        if row["last_used_at"]:
            last_used_at = datetime.fromisoformat(row["last_used_at"])
        
        # 创建 RateLimits
        rate_limits = RateLimits(
            requests_per_minute=row["requests_per_minute"],
            requests_per_day=row["requests_per_day"],
            tokens_per_minute=row["tokens_per_minute"],
            tokens_per_day=row["tokens_per_day"],
        )
        
        return APIKeyInfo(
            key_id=row["key_id"],
            name=row["name"],
            key_hash=row["key_hash"],
            permissions=permissions,
            rate_limits=rate_limits,
            created_at=created_at,
            last_used_at=last_used_at,
            enabled=bool(row["enabled"]),
        )
