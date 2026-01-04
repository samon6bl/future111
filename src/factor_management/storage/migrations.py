"""
Database migration support for the Factor Management System.

提供数据库版本跟踪和迁移运行功能。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Callable, Dict, List, Optional, Tuple
import sqlite3

from factor_management.storage.database import DatabaseManager


@dataclass
class Migration:
    """
    数据库迁移定义
    
    Attributes:
        version: 迁移版本号
        description: 迁移描述
        up_sql: 升级SQL语句
        down_sql: 降级SQL语句（可选）
    """
    version: int
    description: str
    up_sql: str
    down_sql: Optional[str] = None


class MigrationError(Exception):
    """迁移错误"""
    pass


class MigrationRunner:
    """
    数据库迁移运行器
    
    管理数据库schema版本和执行迁移。
    
    Attributes:
        db: 数据库管理器
        migrations: 已注册的迁移列表
    """
    
    # 迁移历史表schema
    MIGRATION_TABLE_SQL = """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY,
            description TEXT NOT NULL,
            applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """
    
    def __init__(self, db_manager: DatabaseManager):
        """
        初始化迁移运行器
        
        Args:
            db_manager: 数据库管理器
        """
        self.db = db_manager
        self.migrations: List[Migration] = []
        self._ensure_migration_table()
    
    def _ensure_migration_table(self) -> None:
        """确保迁移历史表存在"""
        with self.db.get_cursor() as cursor:
            cursor.execute(self.MIGRATION_TABLE_SQL)
    
    def register_migration(self, migration: Migration) -> None:
        """
        注册迁移
        
        Args:
            migration: 迁移定义
        """
        # 按版本号排序插入
        self.migrations.append(migration)
        self.migrations.sort(key=lambda m: m.version)
    
    def register_migrations(self, migrations: List[Migration]) -> None:
        """
        批量注册迁移
        
        Args:
            migrations: 迁移定义列表
        """
        for migration in migrations:
            self.register_migration(migration)
    
    def get_current_version(self) -> int:
        """
        获取当前数据库版本
        
        Returns:
            int: 当前版本号，0表示未初始化
        """
        with self.db.get_cursor() as cursor:
            cursor.execute(
                "SELECT MAX(version) FROM schema_migrations"
            )
            result = cursor.fetchone()[0]
            return result if result is not None else 0
    
    def get_applied_migrations(self) -> List[Tuple[int, str, datetime]]:
        """
        获取已应用的迁移列表
        
        Returns:
            List[Tuple[int, str, datetime]]: (版本号, 描述, 应用时间) 列表
        """
        with self.db.get_cursor() as cursor:
            cursor.execute(
                "SELECT version, description, applied_at FROM schema_migrations ORDER BY version"
            )
            rows = cursor.fetchall()
            return [
                (
                    row["version"],
                    row["description"],
                    datetime.fromisoformat(row["applied_at"]) if isinstance(row["applied_at"], str) else row["applied_at"],
                )
                for row in rows
            ]
    
    def get_pending_migrations(self) -> List[Migration]:
        """
        获取待执行的迁移列表
        
        Returns:
            List[Migration]: 待执行的迁移列表
        """
        current_version = self.get_current_version()
        return [m for m in self.migrations if m.version > current_version]
    
    def migrate_to(self, target_version: Optional[int] = None) -> int:
        """
        迁移到指定版本
        
        Args:
            target_version: 目标版本号，None表示迁移到最新版本
            
        Returns:
            int: 执行的迁移数量
            
        Raises:
            MigrationError: 迁移失败时抛出
        """
        current_version = self.get_current_version()
        
        if target_version is None:
            # 迁移到最新版本
            target_version = max((m.version for m in self.migrations), default=0)
        
        if target_version == current_version:
            return 0
        
        if target_version > current_version:
            return self._migrate_up(current_version, target_version)
        else:
            return self._migrate_down(current_version, target_version)
    
    def _migrate_up(self, from_version: int, to_version: int) -> int:
        """
        执行升级迁移
        
        Args:
            from_version: 起始版本
            to_version: 目标版本
            
        Returns:
            int: 执行的迁移数量
        """
        migrations_to_apply = [
            m for m in self.migrations
            if from_version < m.version <= to_version
        ]
        
        count = 0
        for migration in migrations_to_apply:
            try:
                self._apply_migration(migration)
                count += 1
            except Exception as e:
                raise MigrationError(
                    f"Failed to apply migration {migration.version}: {migration.description}. "
                    f"Error: {str(e)}"
                ) from e
        
        return count
    
    def _migrate_down(self, from_version: int, to_version: int) -> int:
        """
        执行降级迁移
        
        Args:
            from_version: 起始版本
            to_version: 目标版本
            
        Returns:
            int: 执行的迁移数量
            
        Raises:
            MigrationError: 如果迁移没有down_sql
        """
        migrations_to_rollback = [
            m for m in reversed(self.migrations)
            if to_version < m.version <= from_version
        ]
        
        count = 0
        for migration in migrations_to_rollback:
            if migration.down_sql is None:
                raise MigrationError(
                    f"Cannot rollback migration {migration.version}: {migration.description}. "
                    f"No down_sql defined."
                )
            try:
                self._rollback_migration(migration)
                count += 1
            except Exception as e:
                raise MigrationError(
                    f"Failed to rollback migration {migration.version}: {migration.description}. "
                    f"Error: {str(e)}"
                ) from e
        
        return count
    
    def _apply_migration(self, migration: Migration) -> None:
        """
        应用单个迁移
        
        Args:
            migration: 迁移定义
        """
        with self.db.transaction() as cursor:
            # 执行迁移SQL
            cursor.executescript(migration.up_sql)
            
            # 记录迁移历史
            cursor.execute(
                "INSERT INTO schema_migrations (version, description) VALUES (?, ?)",
                (migration.version, migration.description),
            )
    
    def _rollback_migration(self, migration: Migration) -> None:
        """
        回滚单个迁移
        
        Args:
            migration: 迁移定义
        """
        with self.db.transaction() as cursor:
            # 执行回滚SQL
            if migration.down_sql:
                cursor.executescript(migration.down_sql)
            
            # 删除迁移历史记录
            cursor.execute(
                "DELETE FROM schema_migrations WHERE version = ?",
                (migration.version,),
            )
    
    def migrate_latest(self) -> int:
        """
        迁移到最新版本
        
        Returns:
            int: 执行的迁移数量
        """
        return self.migrate_to(None)


# 预定义迁移列表
# 版本1: 初始schema（已在database.py中创建）
INITIAL_MIGRATION = Migration(
    version=1,
    description="Initial schema with factors, categories, backtest_records, documents tables",
    up_sql="""
        -- 此迁移对应初始schema，由DatabaseManager.initialize_schema()创建
        -- 这里只是记录版本号
        SELECT 1;
    """,
    down_sql="""
        -- 删除所有表（危险操作，仅用于测试）
        DROP TABLE IF EXISTS documents_fts;
        DROP TABLE IF EXISTS documents;
        DROP TABLE IF EXISTS backtest_records;
        DROP TABLE IF EXISTS factors;
        DROP TABLE IF EXISTS categories;
    """,
)


# 版本2: 添加因果分析字段
CAUSAL_ANALYSIS_MIGRATION = Migration(
    version=2,
    description="Add causal analysis fields to backtest_records table",
    up_sql="""
        -- 添加因果分析相关字段
        ALTER TABLE backtest_records ADD COLUMN causal_stability_score REAL;
        ALTER TABLE backtest_records ADD COLUMN causal_edge_count INTEGER;
        ALTER TABLE backtest_records ADD COLUMN alpha_factor_correlation REAL;
    """,
    down_sql="""
        -- SQLite不支持DROP COLUMN，需要重建表
        -- 创建临时表
        CREATE TABLE backtest_records_backup AS 
        SELECT id, factor_id, params, total_return, sharpe_ratio,
               max_drawdown, win_rate, trade_count, rank_ic_mean,
               rank_ic_std, rank_ic_ir, positive_ratio, created_at,
               notes, tags
        FROM backtest_records;
        
        -- 删除原表
        DROP TABLE backtest_records;
        
        -- 重建原表（不含因果分析字段）
        CREATE TABLE backtest_records (
            id TEXT PRIMARY KEY,
            factor_id TEXT NOT NULL REFERENCES factors(id) ON DELETE CASCADE,
            params TEXT,
            total_return REAL,
            sharpe_ratio REAL,
            max_drawdown REAL,
            win_rate REAL,
            trade_count INTEGER,
            rank_ic_mean REAL,
            rank_ic_std REAL,
            rank_ic_ir REAL,
            positive_ratio REAL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            notes TEXT,
            tags TEXT
        );
        
        -- 恢复数据
        INSERT INTO backtest_records 
        SELECT * FROM backtest_records_backup;
        
        -- 删除临时表
        DROP TABLE backtest_records_backup;
        
        -- 重建索引
        CREATE INDEX IF NOT EXISTS idx_backtest_records_factor ON backtest_records(factor_id);
        CREATE INDEX IF NOT EXISTS idx_backtest_records_created ON backtest_records(created_at);
    """,
)


# 默认迁移列表
DEFAULT_MIGRATIONS = [
    INITIAL_MIGRATION,
    CAUSAL_ANALYSIS_MIGRATION,
]


def create_migration_runner(db_manager: DatabaseManager) -> MigrationRunner:
    """
    创建并初始化迁移运行器
    
    Args:
        db_manager: 数据库管理器
        
    Returns:
        MigrationRunner: 已注册默认迁移的运行器
    """
    runner = MigrationRunner(db_manager)
    runner.register_migrations(DEFAULT_MIGRATIONS)
    return runner
