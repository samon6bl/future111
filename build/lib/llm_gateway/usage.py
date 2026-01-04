"""
LiteLLM Gateway 使用量追踪器

提供请求使用量记录、聚合查询和导出功能。
支持按 API key、model、时间聚合统计。
"""

from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
import uuid

from llm_gateway.database import DatabaseManager
from llm_gateway.models import UsageRecord


class UsageTrackerError(Exception):
    """使用量追踪器错误基类"""
    pass


class UsageRecordNotFoundError(UsageTrackerError):
    """使用量记录不存在错误"""
    pass


@dataclass
class UsageStats:
    """使用量统计
    
    Attributes:
        total_requests: 总请求数
        successful_requests: 成功请求数
        failed_requests: 失败请求数
        total_input_tokens: 总输入 token 数
        total_output_tokens: 总输出 token 数
        total_tokens: 总 token 数
        avg_latency_ms: 平均延迟（毫秒）
        min_latency_ms: 最小延迟（毫秒）
        max_latency_ms: 最大延迟（毫秒）
    """
    total_requests: int = 0
    successful_requests: int = 0
    failed_requests: int = 0
    total_input_tokens: int = 0
    total_output_tokens: int = 0
    total_tokens: int = 0
    avg_latency_ms: float = 0.0
    min_latency_ms: float = 0.0
    max_latency_ms: float = 0.0


@dataclass
class AggregatedUsage:
    """聚合使用量
    
    Attributes:
        group_key: 聚合键（api_key_id, model, 或时间段）
        stats: 使用量统计
    """
    group_key: str
    stats: UsageStats


@dataclass
class UsageQuery:
    """使用量查询参数
    
    Attributes:
        api_key_id: API 密钥 ID（可选，不指定则查询所有）
        model: 模型名称（可选，不指定则查询所有）
        start_date: 开始时间
        end_date: 结束时间
        success_only: 是否只查询成功请求
    """
    start_date: datetime
    end_date: datetime
    api_key_id: Optional[str] = None
    model: Optional[str] = None
    success_only: bool = False


class UsageTracker:
    """使用量追踪器
    
    记录请求使用量，支持按 API key、model、时间聚合查询。
    数据持久化到 SQLite 数据库。
    
    Attributes:
        db: 数据库管理器
    """
    
    def __init__(self, db: DatabaseManager):
        """初始化使用量追踪器
        
        Args:
            db: 数据库管理器实例
        """
        self.db = db
    
    def record(
        self,
        api_key_id: str,
        model: str,
        input_tokens: int,
        output_tokens: int,
        latency_ms: float,
        success: bool = True,
        error_message: Optional[str] = None,
        timestamp: Optional[datetime] = None,
    ) -> UsageRecord:
        """记录请求使用量
        
        Args:
            api_key_id: API 密钥 ID
            model: 使用的模型名称
            input_tokens: 输入 token 数
            output_tokens: 输出 token 数
            latency_ms: 请求延迟（毫秒）
            success: 请求是否成功
            error_message: 错误信息（如果失败）
            timestamp: 记录时间戳，默认使用当前时间
            
        Returns:
            创建的 UsageRecord 实例
        """
        if timestamp is None:
            timestamp = datetime.now(timezone.utc)
        
        record = UsageRecord(
            id=str(uuid.uuid4()),
            api_key_id=api_key_id,
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=input_tokens + output_tokens,
            latency_ms=latency_ms,
            timestamp=timestamp,
            success=success,
            error_message=error_message,
        )
        
        self._insert_record(record)
        return record
    
    def _insert_record(self, record: UsageRecord) -> None:
        """插入使用量记录到数据库
        
        Args:
            record: UsageRecord 实例
        """
        sql = """
        INSERT INTO usage_records (
            id, api_key_id, model, input_tokens, output_tokens,
            total_tokens, latency_ms, timestamp, success, error_message
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        self.db.execute(sql, (
            record.id,
            record.api_key_id,
            record.model,
            record.input_tokens,
            record.output_tokens,
            record.total_tokens,
            record.latency_ms,
            record.timestamp.isoformat(),
            1 if record.success else 0,
            record.error_message,
        ))
    
    def get_record(self, record_id: str) -> Optional[UsageRecord]:
        """获取单条使用量记录
        
        Args:
            record_id: 记录 ID
            
        Returns:
            UsageRecord 实例或 None
        """
        sql = "SELECT * FROM usage_records WHERE id = ?"
        row = self.db.fetchone(sql, (record_id,))
        
        if row is None:
            return None
        
        return self._row_to_record(row)
    
    def _row_to_record(self, row) -> UsageRecord:
        """将数据库行转换为 UsageRecord
        
        Args:
            row: 数据库行
            
        Returns:
            UsageRecord 实例
        """
        return UsageRecord(
            id=row["id"],
            api_key_id=row["api_key_id"],
            model=row["model"],
            input_tokens=row["input_tokens"],
            output_tokens=row["output_tokens"],
            total_tokens=row["total_tokens"],
            latency_ms=row["latency_ms"],
            timestamp=datetime.fromisoformat(row["timestamp"]),
            success=bool(row["success"]),
            error_message=row["error_message"],
        )
    
    def query_records(self, query: UsageQuery) -> List[UsageRecord]:
        """查询使用量记录
        
        Args:
            query: 查询参数
            
        Returns:
            UsageRecord 列表
        """
        sql = "SELECT * FROM usage_records WHERE timestamp >= ? AND timestamp <= ?"
        params: List[Any] = [
            query.start_date.isoformat(),
            query.end_date.isoformat(),
        ]
        
        if query.api_key_id:
            sql += " AND api_key_id = ?"
            params.append(query.api_key_id)
        
        if query.model:
            sql += " AND model = ?"
            params.append(query.model)
        
        if query.success_only:
            sql += " AND success = 1"
        
        sql += " ORDER BY timestamp DESC"
        
        rows = self.db.fetchall(sql, tuple(params))
        return [self._row_to_record(row) for row in rows]
    
    def get_usage_stats(self, query: UsageQuery) -> UsageStats:
        """获取使用量统计
        
        Args:
            query: 查询参数
            
        Returns:
            UsageStats 统计结果
        """
        sql = """
        SELECT 
            COUNT(*) as total_requests,
            SUM(CASE WHEN success = 1 THEN 1 ELSE 0 END) as successful_requests,
            SUM(CASE WHEN success = 0 THEN 1 ELSE 0 END) as failed_requests,
            COALESCE(SUM(input_tokens), 0) as total_input_tokens,
            COALESCE(SUM(output_tokens), 0) as total_output_tokens,
            COALESCE(SUM(total_tokens), 0) as total_tokens,
            COALESCE(AVG(latency_ms), 0) as avg_latency_ms,
            COALESCE(MIN(latency_ms), 0) as min_latency_ms,
            COALESCE(MAX(latency_ms), 0) as max_latency_ms
        FROM usage_records
        WHERE timestamp >= ? AND timestamp <= ?
        """
        params: List[Any] = [
            query.start_date.isoformat(),
            query.end_date.isoformat(),
        ]
        
        if query.api_key_id:
            sql += " AND api_key_id = ?"
            params.append(query.api_key_id)
        
        if query.model:
            sql += " AND model = ?"
            params.append(query.model)
        
        if query.success_only:
            sql += " AND success = 1"
        
        row = self.db.fetchone(sql, tuple(params))
        
        if row is None or row["total_requests"] == 0:
            return UsageStats()
        
        return UsageStats(
            total_requests=row["total_requests"],
            successful_requests=row["successful_requests"] or 0,
            failed_requests=row["failed_requests"] or 0,
            total_input_tokens=row["total_input_tokens"] or 0,
            total_output_tokens=row["total_output_tokens"] or 0,
            total_tokens=row["total_tokens"] or 0,
            avg_latency_ms=row["avg_latency_ms"] or 0.0,
            min_latency_ms=row["min_latency_ms"] or 0.0,
            max_latency_ms=row["max_latency_ms"] or 0.0,
        )

    
    def aggregate_by_api_key(
        self,
        start_date: datetime,
        end_date: datetime,
    ) -> List[AggregatedUsage]:
        """按 API key 聚合使用量
        
        Args:
            start_date: 开始时间
            end_date: 结束时间
            
        Returns:
            按 API key 聚合的使用量列表
        """
        sql = """
        SELECT 
            api_key_id,
            COUNT(*) as total_requests,
            SUM(CASE WHEN success = 1 THEN 1 ELSE 0 END) as successful_requests,
            SUM(CASE WHEN success = 0 THEN 1 ELSE 0 END) as failed_requests,
            COALESCE(SUM(input_tokens), 0) as total_input_tokens,
            COALESCE(SUM(output_tokens), 0) as total_output_tokens,
            COALESCE(SUM(total_tokens), 0) as total_tokens,
            COALESCE(AVG(latency_ms), 0) as avg_latency_ms,
            COALESCE(MIN(latency_ms), 0) as min_latency_ms,
            COALESCE(MAX(latency_ms), 0) as max_latency_ms
        FROM usage_records
        WHERE timestamp >= ? AND timestamp <= ?
        GROUP BY api_key_id
        ORDER BY total_tokens DESC
        """
        
        rows = self.db.fetchall(sql, (
            start_date.isoformat(),
            end_date.isoformat(),
        ))
        
        return [
            AggregatedUsage(
                group_key=row["api_key_id"],
                stats=UsageStats(
                    total_requests=row["total_requests"],
                    successful_requests=row["successful_requests"] or 0,
                    failed_requests=row["failed_requests"] or 0,
                    total_input_tokens=row["total_input_tokens"] or 0,
                    total_output_tokens=row["total_output_tokens"] or 0,
                    total_tokens=row["total_tokens"] or 0,
                    avg_latency_ms=row["avg_latency_ms"] or 0.0,
                    min_latency_ms=row["min_latency_ms"] or 0.0,
                    max_latency_ms=row["max_latency_ms"] or 0.0,
                ),
            )
            for row in rows
        ]
    
    def aggregate_by_model(
        self,
        start_date: datetime,
        end_date: datetime,
        api_key_id: Optional[str] = None,
    ) -> List[AggregatedUsage]:
        """按模型聚合使用量
        
        Args:
            start_date: 开始时间
            end_date: 结束时间
            api_key_id: API 密钥 ID（可选）
            
        Returns:
            按模型聚合的使用量列表
        """
        sql = """
        SELECT 
            model,
            COUNT(*) as total_requests,
            SUM(CASE WHEN success = 1 THEN 1 ELSE 0 END) as successful_requests,
            SUM(CASE WHEN success = 0 THEN 1 ELSE 0 END) as failed_requests,
            COALESCE(SUM(input_tokens), 0) as total_input_tokens,
            COALESCE(SUM(output_tokens), 0) as total_output_tokens,
            COALESCE(SUM(total_tokens), 0) as total_tokens,
            COALESCE(AVG(latency_ms), 0) as avg_latency_ms,
            COALESCE(MIN(latency_ms), 0) as min_latency_ms,
            COALESCE(MAX(latency_ms), 0) as max_latency_ms
        FROM usage_records
        WHERE timestamp >= ? AND timestamp <= ?
        """
        params: List[Any] = [
            start_date.isoformat(),
            end_date.isoformat(),
        ]
        
        if api_key_id:
            sql += " AND api_key_id = ?"
            params.append(api_key_id)
        
        sql += " GROUP BY model ORDER BY total_tokens DESC"
        
        rows = self.db.fetchall(sql, tuple(params))
        
        return [
            AggregatedUsage(
                group_key=row["model"],
                stats=UsageStats(
                    total_requests=row["total_requests"],
                    successful_requests=row["successful_requests"] or 0,
                    failed_requests=row["failed_requests"] or 0,
                    total_input_tokens=row["total_input_tokens"] or 0,
                    total_output_tokens=row["total_output_tokens"] or 0,
                    total_tokens=row["total_tokens"] or 0,
                    avg_latency_ms=row["avg_latency_ms"] or 0.0,
                    min_latency_ms=row["min_latency_ms"] or 0.0,
                    max_latency_ms=row["max_latency_ms"] or 0.0,
                ),
            )
            for row in rows
        ]
    
    def aggregate_by_time(
        self,
        start_date: datetime,
        end_date: datetime,
        interval: str = "day",
        api_key_id: Optional[str] = None,
        model: Optional[str] = None,
    ) -> List[AggregatedUsage]:
        """按时间段聚合使用量
        
        Args:
            start_date: 开始时间
            end_date: 结束时间
            interval: 时间间隔（hour, day, week, month）
            api_key_id: API 密钥 ID（可选）
            model: 模型名称（可选）
            
        Returns:
            按时间段聚合的使用量列表
        """
        # SQLite 日期格式化
        if interval == "hour":
            date_format = "%Y-%m-%d %H:00:00"
        elif interval == "day":
            date_format = "%Y-%m-%d"
        elif interval == "week":
            date_format = "%Y-W%W"
        elif interval == "month":
            date_format = "%Y-%m"
        else:
            date_format = "%Y-%m-%d"
        
        sql = f"""
        SELECT 
            strftime('{date_format}', timestamp) as time_period,
            COUNT(*) as total_requests,
            SUM(CASE WHEN success = 1 THEN 1 ELSE 0 END) as successful_requests,
            SUM(CASE WHEN success = 0 THEN 1 ELSE 0 END) as failed_requests,
            COALESCE(SUM(input_tokens), 0) as total_input_tokens,
            COALESCE(SUM(output_tokens), 0) as total_output_tokens,
            COALESCE(SUM(total_tokens), 0) as total_tokens,
            COALESCE(AVG(latency_ms), 0) as avg_latency_ms,
            COALESCE(MIN(latency_ms), 0) as min_latency_ms,
            COALESCE(MAX(latency_ms), 0) as max_latency_ms
        FROM usage_records
        WHERE timestamp >= ? AND timestamp <= ?
        """
        params: List[Any] = [
            start_date.isoformat(),
            end_date.isoformat(),
        ]
        
        if api_key_id:
            sql += " AND api_key_id = ?"
            params.append(api_key_id)
        
        if model:
            sql += " AND model = ?"
            params.append(model)
        
        sql += f" GROUP BY strftime('{date_format}', timestamp) ORDER BY time_period ASC"
        
        rows = self.db.fetchall(sql, tuple(params))
        
        return [
            AggregatedUsage(
                group_key=row["time_period"],
                stats=UsageStats(
                    total_requests=row["total_requests"],
                    successful_requests=row["successful_requests"] or 0,
                    failed_requests=row["failed_requests"] or 0,
                    total_input_tokens=row["total_input_tokens"] or 0,
                    total_output_tokens=row["total_output_tokens"] or 0,
                    total_tokens=row["total_tokens"] or 0,
                    avg_latency_ms=row["avg_latency_ms"] or 0.0,
                    min_latency_ms=row["min_latency_ms"] or 0.0,
                    max_latency_ms=row["max_latency_ms"] or 0.0,
                ),
            )
            for row in rows
        ]

    
    def export_json(
        self,
        query: UsageQuery,
        include_records: bool = True,
    ) -> str:
        """导出使用量数据为 JSON 格式
        
        Args:
            query: 查询参数
            include_records: 是否包含详细记录
            
        Returns:
            JSON 字符串
        """
        stats = self.get_usage_stats(query)
        
        data: Dict[str, Any] = {
            "query": {
                "start_date": query.start_date.isoformat(),
                "end_date": query.end_date.isoformat(),
                "api_key_id": query.api_key_id,
                "model": query.model,
                "success_only": query.success_only,
            },
            "summary": {
                "total_requests": stats.total_requests,
                "successful_requests": stats.successful_requests,
                "failed_requests": stats.failed_requests,
                "total_input_tokens": stats.total_input_tokens,
                "total_output_tokens": stats.total_output_tokens,
                "total_tokens": stats.total_tokens,
                "avg_latency_ms": stats.avg_latency_ms,
                "min_latency_ms": stats.min_latency_ms,
                "max_latency_ms": stats.max_latency_ms,
            },
            "by_api_key": [
                {
                    "api_key_id": agg.group_key,
                    **self._stats_to_dict(agg.stats),
                }
                for agg in self.aggregate_by_api_key(
                    query.start_date, query.end_date
                )
            ],
            "by_model": [
                {
                    "model": agg.group_key,
                    **self._stats_to_dict(agg.stats),
                }
                for agg in self.aggregate_by_model(
                    query.start_date, query.end_date, query.api_key_id
                )
            ],
        }
        
        if include_records:
            records = self.query_records(query)
            data["records"] = [
                {
                    "id": r.id,
                    "api_key_id": r.api_key_id,
                    "model": r.model,
                    "input_tokens": r.input_tokens,
                    "output_tokens": r.output_tokens,
                    "total_tokens": r.total_tokens,
                    "latency_ms": r.latency_ms,
                    "timestamp": r.timestamp.isoformat(),
                    "success": r.success,
                    "error_message": r.error_message,
                }
                for r in records
            ]
        
        return json.dumps(data, indent=2, ensure_ascii=False)
    
    def _stats_to_dict(self, stats: UsageStats) -> Dict[str, Any]:
        """将 UsageStats 转换为字典
        
        Args:
            stats: UsageStats 实例
            
        Returns:
            字典
        """
        return {
            "total_requests": stats.total_requests,
            "successful_requests": stats.successful_requests,
            "failed_requests": stats.failed_requests,
            "total_input_tokens": stats.total_input_tokens,
            "total_output_tokens": stats.total_output_tokens,
            "total_tokens": stats.total_tokens,
            "avg_latency_ms": stats.avg_latency_ms,
            "min_latency_ms": stats.min_latency_ms,
            "max_latency_ms": stats.max_latency_ms,
        }
    
    def export_csv(
        self,
        query: UsageQuery,
    ) -> str:
        """导出使用量记录为 CSV 格式
        
        Args:
            query: 查询参数
            
        Returns:
            CSV 字符串
        """
        records = self.query_records(query)
        
        output = io.StringIO()
        writer = csv.writer(output)
        
        # 写入表头
        writer.writerow([
            "id",
            "api_key_id",
            "model",
            "input_tokens",
            "output_tokens",
            "total_tokens",
            "latency_ms",
            "timestamp",
            "success",
            "error_message",
        ])
        
        # 写入数据
        for record in records:
            writer.writerow([
                record.id,
                record.api_key_id,
                record.model,
                record.input_tokens,
                record.output_tokens,
                record.total_tokens,
                record.latency_ms,
                record.timestamp.isoformat(),
                "true" if record.success else "false",
                record.error_message or "",
            ])
        
        return output.getvalue()
    
    def export_csv_summary(
        self,
        start_date: datetime,
        end_date: datetime,
        group_by: str = "api_key",
    ) -> str:
        """导出聚合统计为 CSV 格式
        
        Args:
            start_date: 开始时间
            end_date: 结束时间
            group_by: 聚合方式（api_key, model, day）
            
        Returns:
            CSV 字符串
        """
        if group_by == "api_key":
            aggregated = self.aggregate_by_api_key(start_date, end_date)
            key_name = "api_key_id"
        elif group_by == "model":
            aggregated = self.aggregate_by_model(start_date, end_date)
            key_name = "model"
        elif group_by == "day":
            aggregated = self.aggregate_by_time(start_date, end_date, "day")
            key_name = "date"
        elif group_by == "hour":
            aggregated = self.aggregate_by_time(start_date, end_date, "hour")
            key_name = "hour"
        else:
            aggregated = self.aggregate_by_api_key(start_date, end_date)
            key_name = "api_key_id"
        
        output = io.StringIO()
        writer = csv.writer(output)
        
        # 写入表头
        writer.writerow([
            key_name,
            "total_requests",
            "successful_requests",
            "failed_requests",
            "total_input_tokens",
            "total_output_tokens",
            "total_tokens",
            "avg_latency_ms",
            "min_latency_ms",
            "max_latency_ms",
        ])
        
        # 写入数据
        for agg in aggregated:
            writer.writerow([
                agg.group_key,
                agg.stats.total_requests,
                agg.stats.successful_requests,
                agg.stats.failed_requests,
                agg.stats.total_input_tokens,
                agg.stats.total_output_tokens,
                agg.stats.total_tokens,
                agg.stats.avg_latency_ms,
                agg.stats.min_latency_ms,
                agg.stats.max_latency_ms,
            ])
        
        return output.getvalue()
    
    def delete_old_records(
        self,
        before_date: datetime,
    ) -> int:
        """删除指定日期之前的记录
        
        Args:
            before_date: 删除此日期之前的记录
            
        Returns:
            删除的记录数
        """
        sql = "DELETE FROM usage_records WHERE timestamp < ?"
        cursor = self.db.execute(sql, (before_date.isoformat(),))
        return cursor.rowcount
    
    def get_recent_usage(
        self,
        api_key_id: str,
        hours: int = 24,
    ) -> UsageStats:
        """获取最近一段时间的使用量
        
        Args:
            api_key_id: API 密钥 ID
            hours: 时间范围（小时）
            
        Returns:
            UsageStats 统计结果
        """
        end_date = datetime.now(timezone.utc)
        start_date = end_date - timedelta(hours=hours)
        
        query = UsageQuery(
            start_date=start_date,
            end_date=end_date,
            api_key_id=api_key_id,
        )
        
        return self.get_usage_stats(query)
    
    def count_records(
        self,
        api_key_id: Optional[str] = None,
        model: Optional[str] = None,
    ) -> int:
        """统计记录数量
        
        Args:
            api_key_id: API 密钥 ID（可选）
            model: 模型名称（可选）
            
        Returns:
            记录数量
        """
        sql = "SELECT COUNT(*) as count FROM usage_records WHERE 1=1"
        params: List[Any] = []
        
        if api_key_id:
            sql += " AND api_key_id = ?"
            params.append(api_key_id)
        
        if model:
            sql += " AND model = ?"
            params.append(model)
        
        row = self.db.fetchone(sql, tuple(params))
        return row["count"] if row else 0
