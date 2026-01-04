"""
Database connection manager and schema for the Factor Management System.

提供SQLite数据库连接管理和schema初始化功能。
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Generator, Optional

from factor_management.models.entities import Category


# SQL schema for all tables
SCHEMA_SQL = """
-- 分类表
CREATE TABLE IF NOT EXISTS categories (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT,
    parent_id TEXT REFERENCES categories(id),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(name, parent_id)
);

-- 因子表
CREATE TABLE IF NOT EXISTS factors (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    description TEXT,
    category_id TEXT REFERENCES categories(id),
    formula TEXT,
    parameters TEXT,  -- JSON
    data_requirements TEXT,  -- JSON array
    status TEXT DEFAULT 'draft',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    metadata TEXT  -- JSON
);

-- 回测记录表
CREATE TABLE IF NOT EXISTS backtest_records (
    id TEXT PRIMARY KEY,
    factor_id TEXT NOT NULL REFERENCES factors(id) ON DELETE CASCADE,
    params TEXT,  -- JSON
    total_return REAL,
    sharpe_ratio REAL,
    max_drawdown REAL,
    win_rate REAL,
    trade_count INTEGER,
    rank_ic_mean REAL,
    rank_ic_std REAL,
    rank_ic_ir REAL,
    positive_ratio REAL,
    causal_stability_score REAL,
    causal_edge_count INTEGER,
    alpha_factor_correlation REAL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    notes TEXT,
    tags TEXT  -- JSON array
);

-- 文档表
CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    backtest_record_id TEXT NOT NULL REFERENCES backtest_records(id) ON DELETE CASCADE,
    filename TEXT NOT NULL,
    file_type TEXT NOT NULL,
    content TEXT,  -- Markdown内容用于全文搜索
    file_path TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 索引
CREATE INDEX IF NOT EXISTS idx_factors_category ON factors(category_id);
CREATE INDEX IF NOT EXISTS idx_factors_status ON factors(status);
CREATE INDEX IF NOT EXISTS idx_backtest_records_factor ON backtest_records(factor_id);
CREATE INDEX IF NOT EXISTS idx_backtest_records_created ON backtest_records(created_at);
CREATE INDEX IF NOT EXISTS idx_documents_backtest ON documents(backtest_record_id);
"""

# FTS5 virtual table for full-text search
FTS_SCHEMA_SQL = """
-- 全文搜索索引
CREATE VIRTUAL TABLE IF NOT EXISTS documents_fts USING fts5(
    content,
    content='documents',
    content_rowid='rowid'
);
"""

# Triggers for FTS synchronization
FTS_TRIGGERS_SQL = """
-- 触发器：同步全文搜索索引 (插入)
CREATE TRIGGER IF NOT EXISTS documents_ai AFTER INSERT ON documents 
WHEN new.content IS NOT NULL
BEGIN
    INSERT INTO documents_fts(rowid, content) VALUES (new.rowid, new.content);
END;

-- 触发器：同步全文搜索索引 (删除)
CREATE TRIGGER IF NOT EXISTS documents_ad AFTER DELETE ON documents 
WHEN old.content IS NOT NULL
BEGIN
    INSERT INTO documents_fts(documents_fts, rowid, content) VALUES('delete', old.rowid, old.content);
END;

-- 触发器：同步全文搜索索引 (更新)
CREATE TRIGGER IF NOT EXISTS documents_au AFTER UPDATE ON documents 
WHEN old.content IS NOT NULL OR new.content IS NOT NULL
BEGIN
    INSERT INTO documents_fts(documents_fts, rowid, content) VALUES('delete', old.rowid, old.content);
    INSERT INTO documents_fts(rowid, content) VALUES (new.rowid, new.content);
END;
"""

# Default uncategorized category insert
DEFAULT_CATEGORY_SQL = """
INSERT OR IGNORE INTO categories (id, name, description, parent_id)
VALUES (?, ?, ?, NULL);
"""


class DatabaseManager:
    """
    SQLite数据库连接管理器
    
    提供数据库连接、schema初始化和事务管理功能。
    
    Attributes:
        db_path: 数据库文件路径
    """
    
    def __init__(self, db_path: Optional[str] = None):
        """
        初始化数据库管理器
        
        Args:
            db_path: 数据库文件路径，None表示使用内存数据库
        """
        self.db_path = db_path or ":memory:"
        self._connection: Optional[sqlite3.Connection] = None
    
    def _get_connection(self) -> sqlite3.Connection:
        """
        获取数据库连接（懒加载）
        
        Returns:
            sqlite3.Connection: 数据库连接对象
        """
        if self._connection is None:
            self._connection = sqlite3.connect(
                self.db_path,
                detect_types=sqlite3.PARSE_DECLTYPES | sqlite3.PARSE_COLNAMES,
            )
            # Enable foreign key support
            self._connection.execute("PRAGMA foreign_keys = ON")
            # Return rows as sqlite3.Row for dict-like access
            self._connection.row_factory = sqlite3.Row
        return self._connection
    
    @property
    def connection(self) -> sqlite3.Connection:
        """获取数据库连接"""
        return self._get_connection()
    
    @contextmanager
    def get_cursor(self) -> Generator[sqlite3.Cursor, None, None]:
        """
        获取数据库游标的上下文管理器
        
        Yields:
            sqlite3.Cursor: 数据库游标
        """
        cursor = self.connection.cursor()
        try:
            yield cursor
            self.connection.commit()
        except Exception:
            self.connection.rollback()
            raise
        finally:
            cursor.close()
    
    @contextmanager
    def transaction(self) -> Generator[sqlite3.Cursor, None, None]:
        """
        事务上下文管理器
        
        Yields:
            sqlite3.Cursor: 数据库游标
        """
        cursor = self.connection.cursor()
        try:
            yield cursor
            self.connection.commit()
        except Exception:
            self.connection.rollback()
            raise
        finally:
            cursor.close()
    
    def initialize_schema(self) -> None:
        """
        初始化数据库schema
        
        创建所有表、索引、FTS虚拟表和触发器。
        """
        with self.get_cursor() as cursor:
            # Create main tables and indexes
            cursor.executescript(SCHEMA_SQL)
            
            # Create FTS5 virtual table
            cursor.executescript(FTS_SCHEMA_SQL)
            
            # Create FTS triggers
            cursor.executescript(FTS_TRIGGERS_SQL)
            
            # Insert default uncategorized category
            cursor.execute(
                DEFAULT_CATEGORY_SQL,
                (
                    Category.UNCATEGORIZED_ID,
                    Category.UNCATEGORIZED_NAME,
                    "Default category for uncategorized factors",
                ),
            )
    
    def close(self) -> None:
        """关闭数据库连接"""
        if self._connection is not None:
            self._connection.close()
            self._connection = None
    
    def __enter__(self) -> "DatabaseManager":
        """上下文管理器入口"""
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        """上下文管理器出口"""
        self.close()
    
    def table_exists(self, table_name: str) -> bool:
        """
        检查表是否存在
        
        Args:
            table_name: 表名
            
        Returns:
            bool: 表是否存在
        """
        with self.get_cursor() as cursor:
            cursor.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
                (table_name,),
            )
            return cursor.fetchone() is not None
    
    def get_schema_version(self) -> int:
        """
        获取当前schema版本
        
        Returns:
            int: schema版本号，0表示未初始化
        """
        with self.get_cursor() as cursor:
            cursor.execute("PRAGMA user_version")
            return cursor.fetchone()[0]
    
    def set_schema_version(self, version: int) -> None:
        """
        设置schema版本
        
        Args:
            version: 版本号
        """
        with self.get_cursor() as cursor:
            cursor.execute(f"PRAGMA user_version = {version}")

