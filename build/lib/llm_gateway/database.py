"""
LiteLLM Gateway 数据库管理

提供 SQLite 数据库连接和表创建功能。
支持 api_keys 表（哈希存储）和 usage_records 表。
"""

from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Generator, Optional


class DatabaseManager:
    """数据库管理器
    
    管理 SQLite 数据库连接和表创建。
    使用线程本地存储确保线程安全。
    
    Attributes:
        db_path: 数据库文件路径
    """
    
    # SQL 语句：创建 api_keys 表
    CREATE_API_KEYS_TABLE = """
    CREATE TABLE IF NOT EXISTS api_keys (
        key_id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        key_hash TEXT NOT NULL UNIQUE,
        permissions TEXT NOT NULL DEFAULT '[]',
        requests_per_minute INTEGER NOT NULL DEFAULT 60,
        requests_per_day INTEGER NOT NULL DEFAULT 10000,
        tokens_per_minute INTEGER NOT NULL DEFAULT 100000,
        tokens_per_day INTEGER NOT NULL DEFAULT 1000000,
        created_at TEXT NOT NULL,
        last_used_at TEXT,
        enabled INTEGER NOT NULL DEFAULT 1
    )
    """
    
    # SQL 语句：创建 usage_records 表
    CREATE_USAGE_RECORDS_TABLE = """
    CREATE TABLE IF NOT EXISTS usage_records (
        id TEXT PRIMARY KEY,
        api_key_id TEXT NOT NULL,
        model TEXT NOT NULL,
        input_tokens INTEGER NOT NULL,
        output_tokens INTEGER NOT NULL,
        total_tokens INTEGER NOT NULL,
        latency_ms REAL NOT NULL,
        timestamp TEXT NOT NULL,
        success INTEGER NOT NULL,
        error_message TEXT,
        FOREIGN KEY (api_key_id) REFERENCES api_keys(key_id)
    )
    """
    
    # SQL 语句：创建索引
    CREATE_INDEXES = [
        "CREATE INDEX IF NOT EXISTS idx_api_keys_key_hash ON api_keys(key_hash)",
        "CREATE INDEX IF NOT EXISTS idx_api_keys_enabled ON api_keys(enabled)",
        "CREATE INDEX IF NOT EXISTS idx_usage_records_api_key_id ON usage_records(api_key_id)",
        "CREATE INDEX IF NOT EXISTS idx_usage_records_timestamp ON usage_records(timestamp)",
        "CREATE INDEX IF NOT EXISTS idx_usage_records_model ON usage_records(model)",
    ]
    
    def __init__(self, db_path: str = "gateway.db"):
        """初始化数据库管理器
        
        Args:
            db_path: 数据库文件路径，默认为 gateway.db
        """
        self.db_path = db_path
        self._local = threading.local()
        self._initialized = False
    
    def _get_connection(self) -> sqlite3.Connection:
        """获取当前线程的数据库连接
        
        Returns:
            SQLite 连接对象
        """
        if not hasattr(self._local, 'connection') or self._local.connection is None:
            self._local.connection = sqlite3.connect(
                self.db_path,
                check_same_thread=False
            )
            # 启用外键约束
            self._local.connection.execute("PRAGMA foreign_keys = ON")
            # 设置 row_factory 以便返回字典
            self._local.connection.row_factory = sqlite3.Row
        return self._local.connection
    
    @contextmanager
    def get_connection(self) -> Generator[sqlite3.Connection, None, None]:
        """获取数据库连接的上下文管理器
        
        Yields:
            SQLite 连接对象
        """
        conn = self._get_connection()
        try:
            yield conn
        except Exception:
            conn.rollback()
            raise
        else:
            conn.commit()
    
    @contextmanager
    def get_cursor(self) -> Generator[sqlite3.Cursor, None, None]:
        """获取数据库游标的上下文管理器
        
        Yields:
            SQLite 游标对象
        """
        with self.get_connection() as conn:
            cursor = conn.cursor()
            try:
                yield cursor
            finally:
                cursor.close()
    
    def initialize(self) -> None:
        """初始化数据库
        
        创建所有必要的表和索引。
        """
        if self._initialized:
            return
        
        with self.get_cursor() as cursor:
            # 创建表
            cursor.execute(self.CREATE_API_KEYS_TABLE)
            cursor.execute(self.CREATE_USAGE_RECORDS_TABLE)
            
            # 创建索引
            for index_sql in self.CREATE_INDEXES:
                cursor.execute(index_sql)
        
        self._initialized = True
    
    def close(self) -> None:
        """关闭当前线程的数据库连接"""
        if hasattr(self._local, 'connection') and self._local.connection is not None:
            self._local.connection.close()
            self._local.connection = None
    
    def close_all(self) -> None:
        """关闭所有连接（仅关闭当前线程的连接）
        
        注意：由于使用线程本地存储，只能关闭当前线程的连接。
        """
        self.close()
    
    def execute(self, sql: str, params: tuple = ()) -> sqlite3.Cursor:
        """执行 SQL 语句
        
        Args:
            sql: SQL 语句
            params: SQL 参数
            
        Returns:
            游标对象
        """
        with self.get_connection() as conn:
            return conn.execute(sql, params)
    
    def executemany(self, sql: str, params_list: list) -> sqlite3.Cursor:
        """批量执行 SQL 语句
        
        Args:
            sql: SQL 语句
            params_list: 参数列表
            
        Returns:
            游标对象
        """
        with self.get_connection() as conn:
            return conn.executemany(sql, params_list)
    
    def fetchone(self, sql: str, params: tuple = ()) -> Optional[sqlite3.Row]:
        """执行查询并返回单行结果
        
        Args:
            sql: SQL 查询语句
            params: SQL 参数
            
        Returns:
            单行结果或 None
        """
        with self.get_cursor() as cursor:
            cursor.execute(sql, params)
            return cursor.fetchone()
    
    def fetchall(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        """执行查询并返回所有结果
        
        Args:
            sql: SQL 查询语句
            params: SQL 参数
            
        Returns:
            结果列表
        """
        with self.get_cursor() as cursor:
            cursor.execute(sql, params)
            return cursor.fetchall()
    
    def table_exists(self, table_name: str) -> bool:
        """检查表是否存在
        
        Args:
            table_name: 表名
            
        Returns:
            表是否存在
        """
        result = self.fetchone(
            "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
            (table_name,)
        )
        return result is not None
    
    def drop_table(self, table_name: str) -> None:
        """删除表（仅用于测试）
        
        Args:
            table_name: 表名
        """
        self.execute(f"DROP TABLE IF EXISTS {table_name}")
    
    def reset(self) -> None:
        """重置数据库（删除所有表并重新创建）
        
        警告：此操作会删除所有数据！仅用于测试。
        """
        self.drop_table("usage_records")
        self.drop_table("api_keys")
        self._initialized = False
        self.initialize()


# 全局数据库管理器实例（可选使用）
_db_manager: Optional[DatabaseManager] = None


def get_database(db_path: str = "gateway.db") -> DatabaseManager:
    """获取数据库管理器实例
    
    Args:
        db_path: 数据库文件路径
        
    Returns:
        数据库管理器实例
    """
    global _db_manager
    if _db_manager is None or _db_manager.db_path != db_path:
        _db_manager = DatabaseManager(db_path)
        _db_manager.initialize()
    return _db_manager


def reset_database() -> None:
    """重置全局数据库管理器"""
    global _db_manager
    _db_manager = None
