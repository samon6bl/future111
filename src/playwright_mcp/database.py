"""
Database Manager for Playwright Automation MCP Server

SQLite 数据库管理模块，负责连接管理和 Schema 创建。
包含 9 个核心表：tasks, execution_logs, task_results, selector_cache, 
sessions, fingerprints, captcha_logs, error_logs, custom_transformers
"""

from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Optional, Generator


class DatabaseManager:
    """
    SQLite 数据库管理器
    
    负责数据库连接管理、Schema 创建和基础 CRUD 操作。
    使用线程本地存储确保线程安全。
    """
    
    # SQL Schema 定义
    SCHEMA = """
    -- 任务表
    CREATE TABLE IF NOT EXISTS tasks (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL UNIQUE,
        description TEXT,
        steps TEXT NOT NULL,  -- JSON
        parameters TEXT,  -- JSON
        output_config TEXT,  -- JSON (OutputConfig)
        status TEXT DEFAULT 'draft',
        version INTEGER DEFAULT 1,
        created_at REAL,
        updated_at REAL
    );

    -- 执行历史表
    CREATE TABLE IF NOT EXISTS execution_logs (
        id TEXT PRIMARY KEY,
        task_id TEXT NOT NULL,
        step_id TEXT,
        status TEXT NOT NULL,
        started_at REAL NOT NULL,
        finished_at REAL,
        result TEXT,  -- JSON
        error TEXT,
        screenshot_path TEXT,
        FOREIGN KEY (task_id) REFERENCES tasks(id)
    );

    -- 任务执行结果表（存储格式化输出）
    CREATE TABLE IF NOT EXISTS task_results (
        id TEXT PRIMARY KEY,
        task_id TEXT NOT NULL,
        execution_id TEXT NOT NULL,
        output_type TEXT NOT NULL,
        raw_data TEXT,  -- JSON
        formatted_output TEXT,  -- 格式化后的输出
        content_type TEXT,  -- MIME type
        metadata TEXT,  -- JSON
        execution_time_ms REAL,
        created_at REAL,
        FOREIGN KEY (task_id) REFERENCES tasks(id)
    );

    -- 选择器缓存表
    CREATE TABLE IF NOT EXISTS selector_cache (
        id TEXT PRIMARY KEY,
        url_pattern TEXT NOT NULL,
        nlp_description TEXT NOT NULL,
        selector TEXT NOT NULL,
        selector_type TEXT DEFAULT 'css',
        version INTEGER DEFAULT 1,
        success_count INTEGER DEFAULT 0,
        fail_count INTEGER DEFAULT 0,
        created_at REAL,
        updated_at REAL,
        UNIQUE(url_pattern, nlp_description)
    );

    -- 会话表
    CREATE TABLE IF NOT EXISTS sessions (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL UNIQUE,
        cookies TEXT NOT NULL,  -- JSON
        local_storage TEXT,  -- JSON
        session_storage TEXT,  -- JSON
        fingerprint_id TEXT,
        created_at REAL,
        updated_at REAL,
        expires_at REAL,
        FOREIGN KEY (fingerprint_id) REFERENCES fingerprints(id)
    );

    -- 指纹表
    CREATE TABLE IF NOT EXISTS fingerprints (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL UNIQUE,
        user_agent TEXT NOT NULL,
        screen_width INTEGER DEFAULT 1920,
        screen_height INTEGER DEFAULT 1080,
        color_depth INTEGER DEFAULT 24,
        timezone TEXT DEFAULT 'Asia/Shanghai',
        locale TEXT DEFAULT 'zh-CN',
        webgl_vendor TEXT,
        webgl_renderer TEXT,
        canvas_noise REAL DEFAULT 0.0001,
        audio_noise REAL DEFAULT 0.0001,
        fonts TEXT,  -- JSON array
        created_at REAL
    );

    -- CAPTCHA 日志表
    CREATE TABLE IF NOT EXISTS captcha_logs (
        id TEXT PRIMARY KEY,
        type TEXT NOT NULL,
        page_url TEXT,
        provider TEXT,
        success INTEGER,
        solve_time_ms REAL,
        created_at REAL
    );

    -- 错误日志表
    CREATE TABLE IF NOT EXISTS error_logs (
        id TEXT PRIMARY KEY,
        task_id TEXT,
        step_id TEXT,
        error_type TEXT NOT NULL,
        error_message TEXT,
        stack_trace TEXT,
        screenshot_path TEXT,
        context TEXT,  -- JSON
        created_at REAL
    );

    -- 自定义转换器表
    CREATE TABLE IF NOT EXISTS custom_transformers (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL UNIQUE,
        description TEXT,
        code TEXT NOT NULL,  -- Python 代码或配置
        created_at REAL,
        updated_at REAL
    );

    -- 创建索引以提高查询性能
    CREATE INDEX IF NOT EXISTS idx_tasks_name ON tasks(name);
    CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status);
    CREATE INDEX IF NOT EXISTS idx_execution_logs_task_id ON execution_logs(task_id);
    CREATE INDEX IF NOT EXISTS idx_execution_logs_status ON execution_logs(status);
    CREATE INDEX IF NOT EXISTS idx_task_results_task_id ON task_results(task_id);
    CREATE INDEX IF NOT EXISTS idx_selector_cache_url ON selector_cache(url_pattern);
    CREATE INDEX IF NOT EXISTS idx_sessions_name ON sessions(name);
    CREATE INDEX IF NOT EXISTS idx_fingerprints_name ON fingerprints(name);
    CREATE INDEX IF NOT EXISTS idx_error_logs_task_id ON error_logs(task_id);
    CREATE INDEX IF NOT EXISTS idx_custom_transformers_name ON custom_transformers(name);
    """
    
    def __init__(self, db_path: str = "automation.db"):
        """
        初始化数据库管理器
        
        Args:
            db_path: 数据库文件路径，默认为 automation.db
        """
        self.db_path = Path(db_path)
        self._local = threading.local()
        self._initialized = False
        
    def _get_connection(self) -> sqlite3.Connection:
        """获取当前线程的数据库连接（线程本地存储）"""
        if not hasattr(self._local, 'connection') or self._local.connection is None:
            self._local.connection = sqlite3.connect(
                str(self.db_path),
                check_same_thread=False
            )
            self._local.connection.row_factory = sqlite3.Row
            # 启用外键约束
            self._local.connection.execute("PRAGMA foreign_keys = ON")
        return self._local.connection
    
    @contextmanager
    def get_connection(self) -> Generator[sqlite3.Connection, None, None]:
        """
        获取数据库连接的上下文管理器
        
        Yields:
            sqlite3.Connection: 数据库连接对象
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
        """
        获取数据库游标的上下文管理器
        
        Yields:
            sqlite3.Cursor: 数据库游标对象
        """
        with self.get_connection() as conn:
            cursor = conn.cursor()
            try:
                yield cursor
            finally:
                cursor.close()
    
    def initialize(self) -> None:
        """
        初始化数据库，创建所有表和索引
        
        如果表已存在则跳过创建（使用 IF NOT EXISTS）
        """
        if self._initialized:
            return
            
        with self.get_connection() as conn:
            conn.executescript(self.SCHEMA)
        
        self._initialized = True
    
    def close(self) -> None:
        """关闭当前线程的数据库连接"""
        if hasattr(self._local, 'connection') and self._local.connection is not None:
            self._local.connection.close()
            self._local.connection = None
    
    def execute(
        self, 
        sql: str, 
        params: Optional[tuple] = None
    ) -> sqlite3.Cursor:
        """
        执行 SQL 语句
        
        Args:
            sql: SQL 语句
            params: SQL 参数
            
        Returns:
            sqlite3.Cursor: 执行结果游标
        """
        with self.get_cursor() as cursor:
            if params:
                cursor.execute(sql, params)
            else:
                cursor.execute(sql)
            return cursor
    
    def execute_many(
        self, 
        sql: str, 
        params_list: list[tuple]
    ) -> sqlite3.Cursor:
        """
        批量执行 SQL 语句
        
        Args:
            sql: SQL 语句
            params_list: SQL 参数列表
            
        Returns:
            sqlite3.Cursor: 执行结果游标
        """
        with self.get_cursor() as cursor:
            cursor.executemany(sql, params_list)
            return cursor
    
    def fetch_one(
        self, 
        sql: str, 
        params: Optional[tuple] = None
    ) -> Optional[sqlite3.Row]:
        """
        查询单条记录
        
        Args:
            sql: SQL 查询语句
            params: SQL 参数
            
        Returns:
            Optional[sqlite3.Row]: 查询结果，无结果返回 None
        """
        conn = self._get_connection()
        cursor = conn.cursor()
        try:
            if params:
                cursor.execute(sql, params)
            else:
                cursor.execute(sql)
            return cursor.fetchone()
        finally:
            cursor.close()
    
    def fetch_all(
        self, 
        sql: str, 
        params: Optional[tuple] = None
    ) -> list[sqlite3.Row]:
        """
        查询多条记录
        
        Args:
            sql: SQL 查询语句
            params: SQL 参数
            
        Returns:
            list[sqlite3.Row]: 查询结果列表
        """
        conn = self._get_connection()
        cursor = conn.cursor()
        try:
            if params:
                cursor.execute(sql, params)
            else:
                cursor.execute(sql)
            return cursor.fetchall()
        finally:
            cursor.close()
    
    def table_exists(self, table_name: str) -> bool:
        """
        检查表是否存在
        
        Args:
            table_name: 表名
            
        Returns:
            bool: 表是否存在
        """
        result = self.fetch_one(
            "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
            (table_name,)
        )
        return result is not None
    
    def get_table_names(self) -> list[str]:
        """
        获取所有表名
        
        Returns:
            list[str]: 表名列表
        """
        rows = self.fetch_all(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
        )
        return [row['name'] for row in rows]
    
    def drop_all_tables(self) -> None:
        """
        删除所有表（危险操作，仅用于测试）
        """
        tables = self.get_table_names()
        with self.get_connection() as conn:
            # 先禁用外键约束
            conn.execute("PRAGMA foreign_keys = OFF")
            for table in tables:
                if not table.startswith('sqlite_'):
                    conn.execute(f"DROP TABLE IF EXISTS {table}")
            # 重新启用外键约束
            conn.execute("PRAGMA foreign_keys = ON")
        self._initialized = False
