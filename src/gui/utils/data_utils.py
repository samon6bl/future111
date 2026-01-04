"""
Data Utilities Module

数据处理工具模块，提供：
- 数据加载和验证函数
- 列映射和数据验证
- 数据统计信息计算
- 数据预处理（缺失值处理、重采样）
- 数据验证错误检测
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import numpy as np
import pandas as pd


class FillMethod(Enum):
    """缺失值填充方法"""
    FORWARD = "ffill"      # 前向填充
    BACKWARD = "bfill"     # 后向填充
    MEAN = "mean"          # 均值填充
    MEDIAN = "median"      # 中位数填充
    ZERO = "zero"          # 零值填充
    DROP = "drop"          # 删除缺失行


class ResampleFrequency(Enum):
    """重采样频率"""
    MINUTE_1 = "1min"
    MINUTE_5 = "5min"
    MINUTE_15 = "15min"
    MINUTE_30 = "30min"
    HOUR_1 = "1h"
    DAY_1 = "1D"
    WEEK_1 = "1W"


@dataclass
class ColumnMapping:
    """列映射配置
    
    Attributes:
        date_column: 日期列名
        close_column: 收盘价列名
        open_column: 开盘价列名（可选）
        high_column: 最高价列名（可选）
        low_column: 最低价列名（可选）
        volume_column: 成交量列名（可选）
    """
    date_column: str
    close_column: str
    open_column: Optional[str] = None
    high_column: Optional[str] = None
    low_column: Optional[str] = None
    volume_column: Optional[str] = None


@dataclass
class DataStats:
    """数据统计信息
    
    Attributes:
        row_count: 行数
        column_count: 列数
        start_date: 开始日期
        end_date: 结束日期
        frequency: 数据频率（推断）
        missing_count: 缺失值数量
        missing_pct: 缺失值百分比
        columns: 列名列表
        numeric_columns: 数值列列表
        date_columns: 日期列列表
    """
    row_count: int
    column_count: int
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    frequency: Optional[str] = None
    missing_count: int = 0
    missing_pct: float = 0.0
    columns: List[str] = field(default_factory=list)
    numeric_columns: List[str] = field(default_factory=list)
    date_columns: List[str] = field(default_factory=list)


@dataclass
class ValidationError:
    """数据验证错误
    
    Attributes:
        error_type: 错误类型
        message: 错误消息
        details: 详细信息
        suggestion: 修复建议
    """
    error_type: str
    message: str
    details: Optional[str] = None
    suggestion: Optional[str] = None


@dataclass
class DataLoadResult:
    """数据加载结果
    
    Attributes:
        data: 加载的数据（成功时）
        success: 是否成功
        message: 结果消息
        stats: 数据统计信息（成功时）
        errors: 验证错误列表（失败时）
    """
    data: Optional[pd.DataFrame]
    success: bool
    message: str
    stats: Optional[DataStats] = None
    errors: List[ValidationError] = field(default_factory=list)


@dataclass
class PreprocessResult:
    """数据预处理结果
    
    Attributes:
        data: 处理后的数据
        success: 是否成功
        message: 结果消息
        rows_before: 处理前行数
        rows_after: 处理后行数
        filled_count: 填充的缺失值数量
    """
    data: Optional[pd.DataFrame]
    success: bool
    message: str
    rows_before: int = 0
    rows_after: int = 0
    filled_count: int = 0


# ============================================================================
# 数据加载函数
# ============================================================================

def load_csv(
    file_path: Union[str, Path],
    encoding: str = "utf-8",
    **kwargs: Any,
) -> DataLoadResult:
    """加载 CSV 文件
    
    Args:
        file_path: 文件路径
        encoding: 文件编码
        **kwargs: 传递给 pd.read_csv 的额外参数
        
    Returns:
        DataLoadResult 包含加载结果
    """
    path = Path(file_path)
    
    if not path.exists():
        return DataLoadResult(
            data=None,
            success=False,
            message=f"文件不存在: {path}",
            errors=[ValidationError(
                error_type="file_not_found",
                message=f"文件不存在: {path}",
                suggestion="请检查文件路径是否正确"
            )]
        )
    
    if path.suffix.lower() != ".csv":
        return DataLoadResult(
            data=None,
            success=False,
            message=f"不支持的文件格式: {path.suffix}",
            errors=[ValidationError(
                error_type="unsupported_format",
                message=f"不支持的文件格式: {path.suffix}",
                details="仅支持 .csv 格式",
                suggestion="请使用 CSV 格式文件"
            )]
        )
    
    try:
        df = pd.read_csv(path, encoding=encoding, **kwargs)
        stats = compute_data_stats(df)
        return DataLoadResult(
            data=df,
            success=True,
            message=f"成功加载 {stats.row_count} 行数据",
            stats=stats
        )
    except pd.errors.EmptyDataError:
        return DataLoadResult(
            data=None,
            success=False,
            message="文件为空",
            errors=[ValidationError(
                error_type="empty_file",
                message="CSV 文件为空",
                suggestion="请确保文件包含数据"
            )]
        )
    except pd.errors.ParserError as e:
        return DataLoadResult(
            data=None,
            success=False,
            message=f"CSV 解析错误: {str(e)}",
            errors=[ValidationError(
                error_type="parse_error",
                message="CSV 解析失败",
                details=str(e),
                suggestion="请检查 CSV 格式是否正确，确保分隔符一致"
            )]
        )
    except UnicodeDecodeError as e:
        return DataLoadResult(
            data=None,
            success=False,
            message=f"编码错误: {str(e)}",
            errors=[ValidationError(
                error_type="encoding_error",
                message="文件编码错误",
                details=str(e),
                suggestion="请尝试使用 gbk 或 utf-8 编码"
            )]
        )
    except Exception as e:
        return DataLoadResult(
            data=None,
            success=False,
            message=f"加载失败: {str(e)}",
            errors=[ValidationError(
                error_type="unknown_error",
                message="未知错误",
                details=str(e)
            )]
        )


def load_parquet(
    file_path: Union[str, Path],
    **kwargs: Any,
) -> DataLoadResult:
    """加载 Parquet 文件
    
    Args:
        file_path: 文件路径
        **kwargs: 传递给 pd.read_parquet 的额外参数
        
    Returns:
        DataLoadResult 包含加载结果
    """
    path = Path(file_path)
    
    if not path.exists():
        return DataLoadResult(
            data=None,
            success=False,
            message=f"文件不存在: {path}",
            errors=[ValidationError(
                error_type="file_not_found",
                message=f"文件不存在: {path}",
                suggestion="请检查文件路径是否正确"
            )]
        )
    
    if path.suffix.lower() != ".parquet":
        return DataLoadResult(
            data=None,
            success=False,
            message=f"不支持的文件格式: {path.suffix}",
            errors=[ValidationError(
                error_type="unsupported_format",
                message=f"不支持的文件格式: {path.suffix}",
                details="仅支持 .parquet 格式",
                suggestion="请使用 Parquet 格式文件"
            )]
        )
    
    try:
        df = pd.read_parquet(path, **kwargs)
        stats = compute_data_stats(df)
        return DataLoadResult(
            data=df,
            success=True,
            message=f"成功加载 {stats.row_count} 行数据",
            stats=stats
        )
    except Exception as e:
        return DataLoadResult(
            data=None,
            success=False,
            message=f"Parquet 加载失败: {str(e)}",
            errors=[ValidationError(
                error_type="parquet_error",
                message="Parquet 文件加载失败",
                details=str(e),
                suggestion="请确保文件是有效的 Parquet 格式"
            )]
        )


def load_data(
    file_path: Union[str, Path],
    **kwargs: Any,
) -> DataLoadResult:
    """自动检测格式并加载数据文件
    
    支持 CSV 和 Parquet 格式。
    
    Args:
        file_path: 文件路径
        **kwargs: 传递给加载函数的额外参数
        
    Returns:
        DataLoadResult 包含加载结果
    """
    path = Path(file_path)
    suffix = path.suffix.lower()
    
    if suffix == ".csv":
        return load_csv(path, **kwargs)
    elif suffix == ".parquet":
        return load_parquet(path, **kwargs)
    else:
        return DataLoadResult(
            data=None,
            success=False,
            message=f"不支持的文件格式: {suffix}",
            errors=[ValidationError(
                error_type="unsupported_format",
                message=f"不支持的文件格式: {suffix}",
                details="支持的格式: .csv, .parquet",
                suggestion="请使用 CSV 或 Parquet 格式文件"
            )]
        )


# ============================================================================
# 数据统计函数
# ============================================================================

def compute_data_stats(df: pd.DataFrame) -> DataStats:
    """计算数据统计信息
    
    Args:
        df: 数据 DataFrame
        
    Returns:
        DataStats 包含统计信息
    """
    columns = list(df.columns)
    numeric_columns = list(df.select_dtypes(include=[np.number]).columns)
    
    # 检测日期列
    date_columns = _detect_date_columns(df)
    
    # 计算缺失值
    total_cells = df.size
    missing_count = int(df.isna().sum().sum())
    missing_pct = (missing_count / total_cells * 100) if total_cells > 0 else 0.0
    
    # 推断时间范围和频率
    start_date = None
    end_date = None
    frequency = None
    
    if date_columns:
        date_col = date_columns[0]
        try:
            date_series = pd.to_datetime(df[date_col], errors="coerce")
            valid_dates = date_series.dropna()
            if len(valid_dates) > 0:
                start_date = valid_dates.min().to_pydatetime()
                end_date = valid_dates.max().to_pydatetime()
                frequency = _infer_frequency(valid_dates)
        except Exception:
            pass
    
    return DataStats(
        row_count=len(df),
        column_count=len(columns),
        start_date=start_date,
        end_date=end_date,
        frequency=frequency,
        missing_count=missing_count,
        missing_pct=round(missing_pct, 2),
        columns=columns,
        numeric_columns=numeric_columns,
        date_columns=date_columns,
    )


def _detect_date_columns(df: pd.DataFrame) -> List[str]:
    """检测可能的日期列
    
    Args:
        df: 数据 DataFrame
        
    Returns:
        可能的日期列名列表
    """
    date_columns = []
    
    # 常见日期列名
    common_date_names = [
        "date", "datetime", "time", "timestamp", "dt",
        "日期", "时间", "交易日期", "trade_date"
    ]
    
    for col in df.columns:
        col_lower = col.lower()
        
        # 检查列名是否包含日期关键词
        if any(name in col_lower for name in common_date_names):
            date_columns.append(col)
            continue
        
        # 检查是否已经是 datetime 类型
        if pd.api.types.is_datetime64_any_dtype(df[col]):
            date_columns.append(col)
            continue
        
        # 尝试解析为日期
        if df[col].dtype == object:
            try:
                sample = df[col].dropna().head(10)
                if len(sample) > 0:
                    pd.to_datetime(sample, errors="raise")
                    date_columns.append(col)
            except Exception:
                pass
    
    return date_columns


def _infer_frequency(date_series: pd.Series) -> Optional[str]:
    """推断时间序列频率
    
    Args:
        date_series: 日期序列
        
    Returns:
        频率字符串，如 "1D", "1H", "1min" 等
    """
    if len(date_series) < 2:
        return None
    
    try:
        sorted_dates = date_series.sort_values()
        diffs = sorted_dates.diff().dropna()
        
        if len(diffs) == 0:
            return None
        
        # 计算中位数时间差
        median_diff = diffs.median()
        
        # 转换为秒
        total_seconds = median_diff.total_seconds()
        
        if total_seconds < 60:
            return f"{int(total_seconds)}s"
        elif total_seconds < 3600:
            return f"{int(total_seconds / 60)}min"
        elif total_seconds < 86400:
            return f"{int(total_seconds / 3600)}h"
        elif total_seconds < 604800:
            return f"{int(total_seconds / 86400)}D"
        else:
            return f"{int(total_seconds / 604800)}W"
    except Exception:
        return None


def get_preview(
    df: pd.DataFrame,
    n_rows: int = 20,
) -> pd.DataFrame:
    """获取数据预览
    
    Args:
        df: 数据 DataFrame
        n_rows: 预览行数
        
    Returns:
        前 N 行数据
    """
    return df.head(n_rows).copy()


# ============================================================================
# 列映射和验证函数
# ============================================================================

def apply_column_mapping(
    df: pd.DataFrame,
    mapping: ColumnMapping,
) -> Tuple[pd.DataFrame, List[ValidationError]]:
    """应用列映射
    
    将原始列名映射为标准列名（date, open, high, low, close, volume）。
    
    Args:
        df: 原始数据 DataFrame
        mapping: 列映射配置
        
    Returns:
        (映射后的 DataFrame, 错误列表)
    """
    errors = []
    result = pd.DataFrame()
    
    # 验证必需列
    if mapping.date_column not in df.columns:
        errors.append(ValidationError(
            error_type="missing_column",
            message=f"日期列 '{mapping.date_column}' 不存在",
            suggestion=f"可用列: {', '.join(df.columns)}"
        ))
    else:
        try:
            result["date"] = pd.to_datetime(df[mapping.date_column], errors="coerce")
            if result["date"].isna().all():
                errors.append(ValidationError(
                    error_type="date_parse_error",
                    message=f"无法解析日期列 '{mapping.date_column}'",
                    suggestion="请检查日期格式，支持 YYYY-MM-DD, YYYY/MM/DD 等格式"
                ))
        except Exception as e:
            errors.append(ValidationError(
                error_type="date_parse_error",
                message=f"日期解析失败: {str(e)}",
                details=str(e)
            ))
    
    if mapping.close_column not in df.columns:
        errors.append(ValidationError(
            error_type="missing_column",
            message=f"收盘价列 '{mapping.close_column}' 不存在",
            suggestion=f"可用列: {', '.join(df.columns)}"
        ))
    else:
        result["close"] = pd.to_numeric(df[mapping.close_column], errors="coerce")
    
    # 可选列
    optional_mappings = [
        ("open", mapping.open_column),
        ("high", mapping.high_column),
        ("low", mapping.low_column),
        ("volume", mapping.volume_column),
    ]
    
    for std_name, col_name in optional_mappings:
        if col_name and col_name in df.columns:
            result[std_name] = pd.to_numeric(df[col_name], errors="coerce")
    
    if errors:
        return pd.DataFrame(), errors
    
    # 设置日期索引
    result = result.set_index("date").sort_index()
    
    return result, errors


def validate_price_data(
    df: pd.DataFrame,
    mapping: Optional[ColumnMapping] = None,
) -> List[ValidationError]:
    """验证价格数据
    
    检查数据是否满足回测要求。
    
    Args:
        df: 数据 DataFrame
        mapping: 列映射配置（可选）
        
    Returns:
        验证错误列表
    """
    errors = []
    
    # 检查是否为空
    if df.empty:
        errors.append(ValidationError(
            error_type="empty_data",
            message="数据为空",
            suggestion="请确保数据文件包含有效数据"
        ))
        return errors
    
    # 如果提供了映射，检查必需列
    if mapping:
        required_cols = [mapping.date_column, mapping.close_column]
        missing_cols = [col for col in required_cols if col not in df.columns]
        if missing_cols:
            errors.append(ValidationError(
                error_type="missing_columns",
                message=f"缺少必需列: {', '.join(missing_cols)}",
                details=f"可用列: {', '.join(df.columns)}",
                suggestion="请检查列映射配置"
            ))
    else:
        # 检查标准列名
        standard_cols = ["close"]
        has_close = "close" in df.columns
        has_date_index = isinstance(df.index, pd.DatetimeIndex)
        
        if not has_close:
            # 尝试查找类似列
            close_candidates = [c for c in df.columns if "close" in c.lower()]
            if close_candidates:
                errors.append(ValidationError(
                    error_type="missing_column",
                    message="缺少 'close' 列",
                    suggestion=f"是否要使用 '{close_candidates[0]}'？"
                ))
            else:
                errors.append(ValidationError(
                    error_type="missing_column",
                    message="缺少收盘价列",
                    suggestion="请指定收盘价列映射"
                ))
        
        if not has_date_index:
            date_cols = _detect_date_columns(df)
            if date_cols:
                errors.append(ValidationError(
                    error_type="no_date_index",
                    message="数据没有日期索引",
                    suggestion=f"检测到可能的日期列: {', '.join(date_cols)}"
                ))
            else:
                errors.append(ValidationError(
                    error_type="no_date_column",
                    message="未找到日期列",
                    suggestion="请指定日期列映射"
                ))
    
    # 检查数据类型
    if "close" in df.columns:
        if not pd.api.types.is_numeric_dtype(df["close"]):
            errors.append(ValidationError(
                error_type="invalid_dtype",
                message="收盘价列不是数值类型",
                suggestion="请确保收盘价列包含数值数据"
            ))
        elif df["close"].isna().all():
            errors.append(ValidationError(
                error_type="all_nan",
                message="收盘价列全部为空值",
                suggestion="请检查数据是否正确"
            ))
    
    # 检查数据量
    if len(df) < 10:
        errors.append(ValidationError(
            error_type="insufficient_data",
            message=f"数据量不足: 仅 {len(df)} 行",
            suggestion="建议至少 100 行数据以获得有意义的回测结果"
        ))
    
    return errors


# ============================================================================
# 数据预处理函数
# ============================================================================

def handle_missing_values(
    df: pd.DataFrame,
    method: FillMethod = FillMethod.FORWARD,
    columns: Optional[List[str]] = None,
) -> PreprocessResult:
    """处理缺失值
    
    Args:
        df: 数据 DataFrame
        method: 填充方法
        columns: 要处理的列（None 表示所有列）
        
    Returns:
        PreprocessResult 包含处理结果
    """
    rows_before = len(df)
    result = df.copy()
    
    # 确定要处理的列
    target_cols = columns if columns else list(df.columns)
    target_cols = [c for c in target_cols if c in df.columns]
    
    # 计算处理前的缺失值数量
    missing_before = result[target_cols].isna().sum().sum()
    
    try:
        if method == FillMethod.DROP:
            result = result.dropna(subset=target_cols)
            filled_count = 0
        elif method == FillMethod.FORWARD:
            result[target_cols] = result[target_cols].ffill()
            filled_count = int(missing_before - result[target_cols].isna().sum().sum())
        elif method == FillMethod.BACKWARD:
            result[target_cols] = result[target_cols].bfill()
            filled_count = int(missing_before - result[target_cols].isna().sum().sum())
        elif method == FillMethod.MEAN:
            for col in target_cols:
                if pd.api.types.is_numeric_dtype(result[col]):
                    result[col] = result[col].fillna(result[col].mean())
            filled_count = int(missing_before - result[target_cols].isna().sum().sum())
        elif method == FillMethod.MEDIAN:
            for col in target_cols:
                if pd.api.types.is_numeric_dtype(result[col]):
                    result[col] = result[col].fillna(result[col].median())
            filled_count = int(missing_before - result[target_cols].isna().sum().sum())
        elif method == FillMethod.ZERO:
            result[target_cols] = result[target_cols].fillna(0)
            filled_count = int(missing_before)
        else:
            return PreprocessResult(
                data=None,
                success=False,
                message=f"不支持的填充方法: {method}",
                rows_before=rows_before
            )
        
        rows_after = len(result)
        
        if method == FillMethod.DROP:
            message = f"删除了 {rows_before - rows_after} 行包含缺失值的数据"
        else:
            message = f"填充了 {filled_count} 个缺失值"
        
        return PreprocessResult(
            data=result,
            success=True,
            message=message,
            rows_before=rows_before,
            rows_after=rows_after,
            filled_count=filled_count
        )
    except Exception as e:
        return PreprocessResult(
            data=None,
            success=False,
            message=f"缺失值处理失败: {str(e)}",
            rows_before=rows_before
        )


def resample_data(
    df: pd.DataFrame,
    frequency: Union[str, ResampleFrequency],
    ohlcv_columns: Optional[Dict[str, str]] = None,
) -> PreprocessResult:
    """重采样数据
    
    将数据重采样到指定频率。
    
    Args:
        df: 数据 DataFrame（需要 DatetimeIndex）
        frequency: 目标频率
        ohlcv_columns: OHLCV 列名映射，如 {"open": "open", "high": "high", ...}
        
    Returns:
        PreprocessResult 包含处理结果
    """
    rows_before = len(df)
    
    # 检查索引类型
    if not isinstance(df.index, pd.DatetimeIndex):
        return PreprocessResult(
            data=None,
            success=False,
            message="数据需要 DatetimeIndex 才能重采样",
            rows_before=rows_before
        )
    
    # 获取频率字符串
    freq_str = frequency.value if isinstance(frequency, ResampleFrequency) else frequency
    
    try:
        # 默认 OHLCV 列名
        default_ohlcv = {
            "open": "open",
            "high": "high",
            "low": "low",
            "close": "close",
            "volume": "volume",
        }
        ohlcv = ohlcv_columns or default_ohlcv
        
        # 构建聚合规则
        agg_rules = {}
        
        if ohlcv.get("open") in df.columns:
            agg_rules[ohlcv["open"]] = "first"
        if ohlcv.get("high") in df.columns:
            agg_rules[ohlcv["high"]] = "max"
        if ohlcv.get("low") in df.columns:
            agg_rules[ohlcv["low"]] = "min"
        if ohlcv.get("close") in df.columns:
            agg_rules[ohlcv["close"]] = "last"
        if ohlcv.get("volume") in df.columns:
            agg_rules[ohlcv["volume"]] = "sum"
        
        # 对其他数值列使用 last
        for col in df.columns:
            if col not in agg_rules and pd.api.types.is_numeric_dtype(df[col]):
                agg_rules[col] = "last"
        
        if not agg_rules:
            return PreprocessResult(
                data=None,
                success=False,
                message="没有可重采样的数值列",
                rows_before=rows_before
            )
        
        result = df.resample(freq_str).agg(agg_rules)
        result = result.dropna(how="all")
        
        rows_after = len(result)
        
        return PreprocessResult(
            data=result,
            success=True,
            message=f"重采样完成: {rows_before} -> {rows_after} 行 (频率: {freq_str})",
            rows_before=rows_before,
            rows_after=rows_after
        )
    except Exception as e:
        return PreprocessResult(
            data=None,
            success=False,
            message=f"重采样失败: {str(e)}",
            rows_before=rows_before
        )


# ============================================================================
# 数据验证错误检测函数
# ============================================================================

def detect_format_errors(
    df: pd.DataFrame,
    expected_columns: Optional[List[str]] = None,
    date_column: Optional[str] = None,
    numeric_columns: Optional[List[str]] = None,
) -> List[ValidationError]:
    """检测数据格式错误
    
    Args:
        df: 数据 DataFrame
        expected_columns: 期望的列名列表
        date_column: 日期列名
        numeric_columns: 数值列名列表
        
    Returns:
        ValidationError 列表
    """
    errors = []
    
    # 检查期望的列
    if expected_columns:
        missing = [col for col in expected_columns if col not in df.columns]
        if missing:
            errors.append(ValidationError(
                error_type="missing_columns",
                message=f"缺少期望的列: {', '.join(missing)}",
                details=f"可用列: {', '.join(df.columns)}",
                suggestion="请检查数据文件或调整列映射"
            ))
    
    # 检查日期列格式
    if date_column and date_column in df.columns:
        try:
            parsed = pd.to_datetime(df[date_column], errors="coerce")
            invalid_count = parsed.isna().sum()
            if invalid_count > 0:
                # 找出无效的日期值示例
                invalid_mask = parsed.isna() & df[date_column].notna()
                invalid_examples = df.loc[invalid_mask, date_column].head(3).tolist()
                errors.append(ValidationError(
                    error_type="invalid_date_format",
                    message=f"日期列 '{date_column}' 有 {invalid_count} 个无效值",
                    details=f"无效值示例: {invalid_examples}",
                    suggestion="支持的日期格式: YYYY-MM-DD, YYYY/MM/DD, DD-MM-YYYY 等"
                ))
        except Exception as e:
            errors.append(ValidationError(
                error_type="date_parse_error",
                message=f"日期列 '{date_column}' 解析失败",
                details=str(e)
            ))
    
    # 检查数值列格式
    if numeric_columns:
        for col in numeric_columns:
            if col not in df.columns:
                continue
            
            if not pd.api.types.is_numeric_dtype(df[col]):
                # 尝试转换
                try:
                    converted = pd.to_numeric(df[col], errors="coerce")
                    invalid_count = converted.isna().sum() - df[col].isna().sum()
                    if invalid_count > 0:
                        invalid_mask = converted.isna() & df[col].notna()
                        invalid_examples = df.loc[invalid_mask, col].head(3).tolist()
                        errors.append(ValidationError(
                            error_type="invalid_numeric_format",
                            message=f"数值列 '{col}' 有 {invalid_count} 个非数值",
                            details=f"非数值示例: {invalid_examples}",
                            suggestion="请确保该列只包含数值数据"
                        ))
                except Exception as e:
                    errors.append(ValidationError(
                        error_type="numeric_parse_error",
                        message=f"数值列 '{col}' 解析失败",
                        details=str(e)
                    ))
    
    # 检查重复索引
    if isinstance(df.index, pd.DatetimeIndex):
        duplicates = df.index.duplicated().sum()
        if duplicates > 0:
            errors.append(ValidationError(
                error_type="duplicate_index",
                message=f"存在 {duplicates} 个重复的时间戳",
                suggestion="请检查数据是否有重复记录"
            ))
    
    # 检查数据顺序
    if isinstance(df.index, pd.DatetimeIndex):
        if not df.index.is_monotonic_increasing:
            errors.append(ValidationError(
                error_type="unsorted_data",
                message="数据未按时间升序排列",
                suggestion="建议对数据按时间排序"
            ))
    
    return errors


def generate_error_report(errors: List[ValidationError]) -> str:
    """生成错误报告
    
    Args:
        errors: 验证错误列表
        
    Returns:
        格式化的错误报告字符串
    """
    if not errors:
        return "✅ 数据验证通过，未发现问题"
    
    lines = [f"❌ 发现 {len(errors)} 个问题:\n"]
    
    for i, error in enumerate(errors, 1):
        lines.append(f"{i}. [{error.error_type}] {error.message}")
        if error.details:
            lines.append(f"   详情: {error.details}")
        if error.suggestion:
            lines.append(f"   建议: {error.suggestion}")
        lines.append("")
    
    return "\n".join(lines)


# ============================================================================
# 便捷函数
# ============================================================================

def load_and_validate(
    file_path: Union[str, Path],
    mapping: Optional[ColumnMapping] = None,
    preview_rows: int = 20,
) -> DataLoadResult:
    """加载并验证数据
    
    一站式数据加载函数，包含加载、验证和统计。
    
    Args:
        file_path: 文件路径
        mapping: 列映射配置（可选）
        preview_rows: 预览行数
        
    Returns:
        DataLoadResult 包含完整的加载结果
    """
    # 加载数据
    result = load_data(file_path)
    
    if not result.success:
        return result
    
    df = result.data
    
    # 如果提供了映射，应用映射
    if mapping:
        mapped_df, mapping_errors = apply_column_mapping(df, mapping)
        if mapping_errors:
            return DataLoadResult(
                data=df,
                success=False,
                message="列映射失败",
                stats=result.stats,
                errors=mapping_errors
            )
        df = mapped_df
    
    # 验证数据
    validation_errors = validate_price_data(df, mapping)
    
    if validation_errors:
        # 有错误但数据仍可用
        return DataLoadResult(
            data=df,
            success=True,
            message=f"数据加载成功，但有 {len(validation_errors)} 个警告",
            stats=compute_data_stats(df),
            errors=validation_errors
        )
    
    return DataLoadResult(
        data=df,
        success=True,
        message=f"成功加载并验证 {len(df)} 行数据",
        stats=compute_data_stats(df)
    )


def auto_detect_mapping(df: pd.DataFrame) -> Optional[ColumnMapping]:
    """自动检测列映射
    
    尝试自动识别日期列和价格列。
    
    Args:
        df: 数据 DataFrame
        
    Returns:
        ColumnMapping 或 None（如果无法自动检测）
    """
    columns_lower = {col.lower(): col for col in df.columns}
    
    # 检测日期列
    date_column = None
    date_candidates = ["date", "datetime", "time", "timestamp", "日期"]
    for candidate in date_candidates:
        if candidate in columns_lower:
            date_column = columns_lower[candidate]
            break
    
    if not date_column:
        date_cols = _detect_date_columns(df)
        if date_cols:
            date_column = date_cols[0]
    
    # 检测价格列
    close_column = None
    close_candidates = ["close", "收盘价", "收盘"]
    for candidate in close_candidates:
        if candidate in columns_lower:
            close_column = columns_lower[candidate]
            break
    
    # 检测其他 OHLCV 列
    open_column = None
    for candidate in ["open", "开盘价", "开盘"]:
        if candidate in columns_lower:
            open_column = columns_lower[candidate]
            break
    
    high_column = None
    for candidate in ["high", "最高价", "最高"]:
        if candidate in columns_lower:
            high_column = columns_lower[candidate]
            break
    
    low_column = None
    for candidate in ["low", "最低价", "最低"]:
        if candidate in columns_lower:
            low_column = columns_lower[candidate]
            break
    
    volume_column = None
    for candidate in ["volume", "vol", "成交量"]:
        if candidate in columns_lower:
            volume_column = columns_lower[candidate]
            break
    
    if date_column and close_column:
        return ColumnMapping(
            date_column=date_column,
            close_column=close_column,
            open_column=open_column,
            high_column=high_column,
            low_column=low_column,
            volume_column=volume_column,
        )

    return None


# ============================================================================
# 文档提取数据类 (Tasks 3.1, 3.2)
# ============================================================================

@dataclass
class ExtractionPageState:
    """文档提取页面状态

    管理文档提取工作流的状态和数据,跟踪上传文件、OCR提取、
    LLM解析和因子创建的完整流程。

    Attributes:
        current_step: 当前步骤 (uploaded/ocr_extracted/llm_parsed/created)
        file_path: 上传的文件路径
        file_name: 文件名
        file_size: 文件大小(字节)
        markdown_content: OCR提取的Markdown内容
        factor_extraction: LLM解析的因子信息(FactorExtraction)
        error_message: 错误消息
        is_processing: 是否正在处理中
    """
    current_step: str = "uploaded"
    file_path: Optional[str] = None
    file_name: Optional[str] = None
    file_size: int = 0
    markdown_content: str = ""
    factor_extraction: Optional[Any] = None
    error_message: str = ""
    is_processing: bool = False

    def verify_step_transition(self, from_step: str, to_step: str) -> bool:
        """验证步骤转换是否合法

        Args:
            from_step: 当前步骤
            to_step: 目标步骤

        Returns:
            是否允许转换
        """
        # 定义合法的转换路径
        valid_transitions = {
            "uploaded": ["uploaded", "ocr_extracted"],
            "ocr_extracted": ["uploaded", "ocr_extracted", "llm_parsed"],
            "llm_parsed": ["uploaded", "ocr_extracted", "llm_parsed", "created"],
            "created": ["uploaded"],
        }

        return to_step in valid_transitions.get(from_step, [])

    def can_perform_ocr(self) -> bool:
        """检查是否可以执行OCR提取

        Returns:
            是否满足OCR前置条件
        """
        return (
            self.current_step == "uploaded"
            and self.file_path is not None
            and not self.is_processing
        )

    def can_perform_llm(self) -> bool:
        """检查是否可以执行LLM解析

        Returns:
            是否满足LLM前置条件
        """
        return (
            self.current_step == "ocr_extracted"
            and self.markdown_content != ""
            and not self.is_processing
        )

    def can_create_factor(self) -> bool:
        """检查是否可以创建因子

        Returns:
            是否满足创建因子前置条件
        """
        return (
            self.current_step == "llm_parsed"
            and self.factor_extraction is not None
            and not self.is_processing
        )

    def reset(self) -> "ExtractionPageState":
        """重置状态到初始状态

        Returns:
            新的初始状态实例
        """
        return ExtractionPageState()


@dataclass
class ExtractionComponents:
    """文档提取页面组件集合

    组织所有文档提取相关的UI组件,提供统一的组件访问接口。

    Attributes:
        file_upload: 文件上传组件
        ocr_button: OCR提取按钮
        llm_button: LLM解析按钮
        save_button: 保存因子按钮
        reset_button: 重新开始按钮
        markdown_preview: Markdown预览文本框
        json_preview: JSON预览文本框
        factor_form: 因子编辑表单组件集合
    """
    file_upload: Any = None
    ocr_button: Any = None
    llm_button: Any = None
    save_button: Any = None
    reset_button: Any = None
    markdown_preview: Any = None
    json_preview: Any = None
    factor_form: Dict[str, Any] = field(default_factory=dict)
