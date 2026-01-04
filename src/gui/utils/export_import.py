"""
Export and Import Utilities Module

数据导出导入工具模块，提供：
- CSV/JSON/Parquet 多格式导出
- 导入函数和模式处理（替换、合并、跳过重复）
- 回测结果、因子库、因果分析结果的导出导入
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import numpy as np
import pandas as pd


# ============================================================================
# 枚举类型
# ============================================================================

class ExportFormat(Enum):
    """导出格式"""
    CSV = "csv"
    JSON = "json"
    PARQUET = "parquet"


class ImportMode(Enum):
    """导入模式"""
    REPLACE = "replace"    # 替换：清空现有数据，导入新数据
    MERGE = "merge"        # 合并：保留现有数据，添加新数据，更新重复项
    SKIP = "skip"          # 跳过重复：保留现有数据，只添加新数据


# ============================================================================
# 数据类
# ============================================================================

@dataclass
class ExportResult:
    """导出结果
    
    Attributes:
        success: 是否成功
        message: 结果消息
        file_path: 导出文件路径（成功时）
        row_count: 导出行数
        format: 导出格式
    """
    success: bool
    message: str
    file_path: Optional[str] = None
    row_count: int = 0
    format: Optional[ExportFormat] = None


@dataclass
class ImportResult:
    """导入结果
    
    Attributes:
        success: 是否成功
        message: 结果消息
        total_count: 总记录数
        imported_count: 成功导入数
        skipped_count: 跳过数（重复）
        error_count: 错误数
        errors: 错误详情列表
    """
    success: bool
    message: str
    total_count: int = 0
    imported_count: int = 0
    skipped_count: int = 0
    error_count: int = 0
    errors: List[str] = field(default_factory=list)


@dataclass
class ExportConfig:
    """导出配置
    
    Attributes:
        format: 导出格式
        include_index: 是否包含索引
        date_format: 日期格式
        float_precision: 浮点数精度
        encoding: 文件编码（CSV）
        compression: 压缩方式（Parquet）
    """
    format: ExportFormat = ExportFormat.CSV
    include_index: bool = False
    date_format: str = "%Y-%m-%d %H:%M:%S"
    float_precision: int = 6
    encoding: str = "utf-8"
    compression: Optional[str] = None  # "snappy", "gzip", "brotli"


# ============================================================================
# JSON 序列化辅助函数
# ============================================================================

def _json_serializer(obj: Any) -> Any:
    """JSON 序列化辅助函数，处理特殊类型"""
    if isinstance(obj, datetime):
        return obj.isoformat()
    elif isinstance(obj, np.datetime64):
        return pd.Timestamp(obj).isoformat()
    elif isinstance(obj, pd.Timestamp):
        return obj.isoformat()
    elif isinstance(obj, np.integer):
        return int(obj)
    elif isinstance(obj, np.floating):
        if np.isnan(obj):
            return None
        return float(obj)
    elif isinstance(obj, np.ndarray):
        return obj.tolist()
    elif isinstance(obj, pd.Series):
        return obj.tolist()
    elif isinstance(obj, pd.DataFrame):
        return obj.to_dict(orient="records")
    elif isinstance(obj, Enum):
        return obj.value
    elif hasattr(obj, "__dict__"):
        return obj.__dict__
    else:
        return str(obj)


# ============================================================================
# DataFrame 导出函数
# ============================================================================

def export_dataframe_to_csv(
    df: pd.DataFrame,
    file_path: Union[str, Path],
    include_index: bool = False,
    encoding: str = "utf-8",
    date_format: str = "%Y-%m-%d %H:%M:%S",
    float_format: Optional[str] = None,
) -> ExportResult:
    """导出 DataFrame 到 CSV 文件
    
    Args:
        df: 要导出的 DataFrame
        file_path: 导出文件路径
        include_index: 是否包含索引
        encoding: 文件编码
        date_format: 日期格式
        float_format: 浮点数格式（如 "%.6f"）
        
    Returns:
        ExportResult 导出结果
    """
    path = Path(file_path)
    
    try:
        # 确保目录存在
        path.parent.mkdir(parents=True, exist_ok=True)
        
        df.to_csv(
            path,
            index=include_index,
            encoding=encoding,
            date_format=date_format,
            float_format=float_format,
        )
        
        return ExportResult(
            success=True,
            message=f"成功导出 {len(df)} 行数据到 {path}",
            file_path=str(path),
            row_count=len(df),
            format=ExportFormat.CSV,
        )
    except Exception as e:
        return ExportResult(
            success=False,
            message=f"CSV 导出失败: {str(e)}",
        )


def export_dataframe_to_json(
    df: pd.DataFrame,
    file_path: Union[str, Path],
    orient: str = "records",
    indent: int = 2,
    date_format: str = "iso",
) -> ExportResult:
    """导出 DataFrame 到 JSON 文件
    
    Args:
        df: 要导出的 DataFrame
        file_path: 导出文件路径
        orient: JSON 方向 ("records", "columns", "index", "split", "table")
        indent: 缩进空格数
        date_format: 日期格式 ("iso", "epoch")
        
    Returns:
        ExportResult 导出结果
    """
    path = Path(file_path)
    
    try:
        # 确保目录存在
        path.parent.mkdir(parents=True, exist_ok=True)
        
        df.to_json(
            path,
            orient=orient,
            indent=indent,
            date_format=date_format,
            default_handler=_json_serializer,
            force_ascii=False,
        )
        
        return ExportResult(
            success=True,
            message=f"成功导出 {len(df)} 行数据到 {path}",
            file_path=str(path),
            row_count=len(df),
            format=ExportFormat.JSON,
        )
    except Exception as e:
        return ExportResult(
            success=False,
            message=f"JSON 导出失败: {str(e)}",
        )


def export_dataframe_to_parquet(
    df: pd.DataFrame,
    file_path: Union[str, Path],
    compression: Optional[str] = "snappy",
    include_index: bool = False,
) -> ExportResult:
    """导出 DataFrame 到 Parquet 文件
    
    Args:
        df: 要导出的 DataFrame
        file_path: 导出文件路径
        compression: 压缩方式 ("snappy", "gzip", "brotli", None)
        include_index: 是否包含索引
        
    Returns:
        ExportResult 导出结果
    """
    path = Path(file_path)
    
    try:
        # 确保目录存在
        path.parent.mkdir(parents=True, exist_ok=True)
        
        df.to_parquet(
            path,
            compression=compression,
            index=include_index,
        )
        
        return ExportResult(
            success=True,
            message=f"成功导出 {len(df)} 行数据到 {path}",
            file_path=str(path),
            row_count=len(df),
            format=ExportFormat.PARQUET,
        )
    except Exception as e:
        return ExportResult(
            success=False,
            message=f"Parquet 导出失败: {str(e)}",
        )


def export_dataframe(
    df: pd.DataFrame,
    file_path: Union[str, Path],
    config: Optional[ExportConfig] = None,
) -> ExportResult:
    """导出 DataFrame 到文件（自动检测格式或使用配置）
    
    Args:
        df: 要导出的 DataFrame
        file_path: 导出文件路径
        config: 导出配置（可选，如果不提供则根据文件扩展名自动检测）
        
    Returns:
        ExportResult 导出结果
    """
    path = Path(file_path)
    cfg = config or ExportConfig()
    
    # 如果没有指定格式，根据文件扩展名自动检测
    if config is None:
        suffix = path.suffix.lower()
        if suffix == ".csv":
            cfg.format = ExportFormat.CSV
        elif suffix == ".json":
            cfg.format = ExportFormat.JSON
        elif suffix == ".parquet":
            cfg.format = ExportFormat.PARQUET
        else:
            return ExportResult(
                success=False,
                message=f"不支持的文件格式: {suffix}，支持 .csv, .json, .parquet",
            )
    
    if cfg.format == ExportFormat.CSV:
        float_format = f"%.{cfg.float_precision}f" if cfg.float_precision else None
        return export_dataframe_to_csv(
            df, path,
            include_index=cfg.include_index,
            encoding=cfg.encoding,
            date_format=cfg.date_format,
            float_format=float_format,
        )
    elif cfg.format == ExportFormat.JSON:
        return export_dataframe_to_json(
            df, path,
            date_format="iso",
        )
    elif cfg.format == ExportFormat.PARQUET:
        return export_dataframe_to_parquet(
            df, path,
            compression=cfg.compression,
            include_index=cfg.include_index,
        )
    else:
        return ExportResult(
            success=False,
            message=f"不支持的导出格式: {cfg.format}",
        )


# ============================================================================
# 字典/列表导出函数
# ============================================================================

def export_dict_to_json(
    data: Union[Dict[str, Any], List[Any]],
    file_path: Union[str, Path],
    indent: int = 2,
) -> ExportResult:
    """导出字典或列表到 JSON 文件
    
    Args:
        data: 要导出的数据
        file_path: 导出文件路径
        indent: 缩进空格数
        
    Returns:
        ExportResult 导出结果
    """
    path = Path(file_path)
    
    try:
        # 确保目录存在
        path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=indent, ensure_ascii=False, default=_json_serializer)
        
        row_count = len(data) if isinstance(data, list) else 1
        
        return ExportResult(
            success=True,
            message=f"成功导出数据到 {path}",
            file_path=str(path),
            row_count=row_count,
            format=ExportFormat.JSON,
        )
    except Exception as e:
        return ExportResult(
            success=False,
            message=f"JSON 导出失败: {str(e)}",
        )


def export_records_to_csv(
    records: List[Dict[str, Any]],
    file_path: Union[str, Path],
    columns: Optional[List[str]] = None,
    encoding: str = "utf-8",
) -> ExportResult:
    """导出记录列表到 CSV 文件
    
    Args:
        records: 记录字典列表
        file_path: 导出文件路径
        columns: 要导出的列（None 表示所有列）
        encoding: 文件编码
        
    Returns:
        ExportResult 导出结果
    """
    if not records:
        return ExportResult(
            success=False,
            message="没有数据可导出",
        )
    
    df = pd.DataFrame(records)
    
    if columns:
        # 过滤存在的列
        valid_columns = [c for c in columns if c in df.columns]
        df = df[valid_columns]
    
    return export_dataframe_to_csv(df, file_path, encoding=encoding)


# ============================================================================
# 时间序列导出函数
# ============================================================================

def export_series_to_csv(
    series: pd.Series,
    file_path: Union[str, Path],
    name: Optional[str] = None,
    include_index: bool = True,
    encoding: str = "utf-8",
) -> ExportResult:
    """导出 Series 到 CSV 文件
    
    Args:
        series: 要导出的 Series
        file_path: 导出文件路径
        name: 列名（如果 Series 没有名称）
        include_index: 是否包含索引
        encoding: 文件编码
        
    Returns:
        ExportResult 导出结果
    """
    path = Path(file_path)
    
    try:
        # 确保目录存在
        path.parent.mkdir(parents=True, exist_ok=True)
        
        # 转换为 DataFrame
        if name:
            df = series.to_frame(name=name)
        else:
            df = series.to_frame()
        
        df.to_csv(path, index=include_index, encoding=encoding)
        
        return ExportResult(
            success=True,
            message=f"成功导出 {len(series)} 行数据到 {path}",
            file_path=str(path),
            row_count=len(series),
            format=ExportFormat.CSV,
        )
    except Exception as e:
        return ExportResult(
            success=False,
            message=f"CSV 导出失败: {str(e)}",
        )


# ============================================================================
# 回测结果导出函数
# ============================================================================

def export_backtest_results(
    results_df: pd.DataFrame,
    file_path: Union[str, Path],
    format: ExportFormat = ExportFormat.CSV,
    include_equity_curves: bool = False,
    equity_curves: Optional[Dict[str, pd.Series]] = None,
) -> ExportResult:
    """导出回测结果
    
    Args:
        results_df: 回测结果 DataFrame
        file_path: 导出文件路径
        format: 导出格式
        include_equity_curves: 是否包含净值曲线
        equity_curves: 净值曲线字典 {params_key: equity_series}
        
    Returns:
        ExportResult 导出结果
    """
    path = Path(file_path)
    
    try:
        if format == ExportFormat.CSV:
            return export_dataframe_to_csv(results_df, path)
        elif format == ExportFormat.JSON:
            # JSON 格式可以包含更多信息
            export_data = {
                "results": results_df.to_dict(orient="records"),
                "exported_at": datetime.now().isoformat(),
                "row_count": len(results_df),
            }
            
            if include_equity_curves and equity_curves:
                export_data["equity_curves"] = {
                    k: v.to_dict() for k, v in equity_curves.items()
                }
            
            return export_dict_to_json(export_data, path)
        elif format == ExportFormat.PARQUET:
            return export_dataframe_to_parquet(results_df, path)
        else:
            return ExportResult(
                success=False,
                message=f"不支持的导出格式: {format}",
            )
    except Exception as e:
        return ExportResult(
            success=False,
            message=f"回测结果导出失败: {str(e)}",
        )


# ============================================================================
# 因果分析结果导出函数
# ============================================================================

def export_causal_results(
    edges: List[Dict[str, Any]],
    file_path: Union[str, Path],
    format: ExportFormat = ExportFormat.CSV,
    alpha_factor: Optional[pd.Series] = None,
    metadata: Optional[Dict[str, Any]] = None,
) -> ExportResult:
    """导出因果分析结果
    
    Args:
        edges: 因果边列表
        file_path: 导出文件路径
        format: 导出格式
        alpha_factor: Alpha 因子序列
        metadata: 元数据
        
    Returns:
        ExportResult 导出结果
    """
    path = Path(file_path)
    
    try:
        if format == ExportFormat.CSV:
            # CSV 只导出边数据
            df = pd.DataFrame(edges)
            return export_dataframe_to_csv(df, path)
        elif format == ExportFormat.JSON:
            # JSON 可以包含完整信息
            export_data = {
                "edges": edges,
                "exported_at": datetime.now().isoformat(),
                "edge_count": len(edges),
            }
            
            if alpha_factor is not None:
                export_data["alpha_factor"] = alpha_factor.to_dict()
            
            if metadata:
                export_data["metadata"] = metadata
            
            return export_dict_to_json(export_data, path)
        elif format == ExportFormat.PARQUET:
            df = pd.DataFrame(edges)
            return export_dataframe_to_parquet(df, path)
        else:
            return ExportResult(
                success=False,
                message=f"不支持的导出格式: {format}",
            )
    except Exception as e:
        return ExportResult(
            success=False,
            message=f"因果分析结果导出失败: {str(e)}",
        )


def export_alpha_factor(
    alpha_factor: pd.Series,
    file_path: Union[str, Path],
    format: ExportFormat = ExportFormat.CSV,
    name: str = "alpha_factor",
) -> ExportResult:
    """导出 Alpha 因子
    
    Args:
        alpha_factor: Alpha 因子序列
        file_path: 导出文件路径
        format: 导出格式
        name: 因子名称
        
    Returns:
        ExportResult 导出结果
    """
    path = Path(file_path)
    
    try:
        if format == ExportFormat.CSV:
            return export_series_to_csv(alpha_factor, path, name=name)
        elif format == ExportFormat.JSON:
            export_data = {
                "name": name,
                "data": alpha_factor.to_dict(),
                "exported_at": datetime.now().isoformat(),
                "length": len(alpha_factor),
            }
            return export_dict_to_json(export_data, path)
        elif format == ExportFormat.PARQUET:
            df = alpha_factor.to_frame(name=name)
            return export_dataframe_to_parquet(df, path)
        else:
            return ExportResult(
                success=False,
                message=f"不支持的导出格式: {format}",
            )
    except Exception as e:
        return ExportResult(
            success=False,
            message=f"Alpha 因子导出失败: {str(e)}",
        )



# ============================================================================
# DataFrame 导入函数
# ============================================================================

def import_dataframe_from_csv(
    file_path: Union[str, Path],
    encoding: str = "utf-8",
    **kwargs: Any,
) -> tuple[Optional[pd.DataFrame], str]:
    """从 CSV 文件导入 DataFrame
    
    Args:
        file_path: 文件路径
        encoding: 文件编码
        **kwargs: 传递给 pd.read_csv 的额外参数
        
    Returns:
        (DataFrame, 错误消息) - 成功时错误消息为空字符串
    """
    path = Path(file_path)
    
    if not path.exists():
        return None, f"文件不存在: {path}"
    
    try:
        df = pd.read_csv(path, encoding=encoding, **kwargs)
        return df, ""
    except Exception as e:
        return None, f"CSV 导入失败: {str(e)}"


def import_dataframe_from_json(
    file_path: Union[str, Path],
    orient: str = "records",
    **kwargs: Any,
) -> tuple[Optional[pd.DataFrame], str]:
    """从 JSON 文件导入 DataFrame
    
    Args:
        file_path: 文件路径
        orient: JSON 方向
        **kwargs: 传递给 pd.read_json 的额外参数
        
    Returns:
        (DataFrame, 错误消息) - 成功时错误消息为空字符串
    """
    path = Path(file_path)
    
    if not path.exists():
        return None, f"文件不存在: {path}"
    
    try:
        df = pd.read_json(path, orient=orient, **kwargs)
        return df, ""
    except Exception as e:
        return None, f"JSON 导入失败: {str(e)}"


def import_dataframe_from_parquet(
    file_path: Union[str, Path],
    **kwargs: Any,
) -> tuple[Optional[pd.DataFrame], str]:
    """从 Parquet 文件导入 DataFrame
    
    Args:
        file_path: 文件路径
        **kwargs: 传递给 pd.read_parquet 的额外参数
        
    Returns:
        (DataFrame, 错误消息) - 成功时错误消息为空字符串
    """
    path = Path(file_path)
    
    if not path.exists():
        return None, f"文件不存在: {path}"
    
    try:
        df = pd.read_parquet(path, **kwargs)
        return df, ""
    except Exception as e:
        return None, f"Parquet 导入失败: {str(e)}"


def import_dataframe(
    file_path: Union[str, Path],
    **kwargs: Any,
) -> tuple[Optional[pd.DataFrame], str]:
    """从文件导入 DataFrame（自动检测格式）
    
    Args:
        file_path: 文件路径
        **kwargs: 传递给读取函数的额外参数
        
    Returns:
        (DataFrame, 错误消息) - 成功时错误消息为空字符串
    """
    path = Path(file_path)
    suffix = path.suffix.lower()
    
    if suffix == ".csv":
        return import_dataframe_from_csv(path, **kwargs)
    elif suffix == ".json":
        return import_dataframe_from_json(path, **kwargs)
    elif suffix == ".parquet":
        return import_dataframe_from_parquet(path, **kwargs)
    else:
        return None, f"不支持的文件格式: {suffix}，支持 .csv, .json, .parquet"


# ============================================================================
# 导入模式处理函数
# ============================================================================

def _get_id_column(df: pd.DataFrame) -> Optional[str]:
    """获取 ID 列名
    
    Args:
        df: DataFrame
        
    Returns:
        ID 列名或 None
    """
    id_candidates = ["id", "ID", "Id", "factor_id", "record_id"]
    for col in id_candidates:
        if col in df.columns:
            return col
    return None


def merge_dataframes(
    existing_df: pd.DataFrame,
    new_df: pd.DataFrame,
    mode: ImportMode,
    id_column: Optional[str] = None,
) -> tuple[pd.DataFrame, ImportResult]:
    """合并两个 DataFrame
    
    Args:
        existing_df: 现有数据
        new_df: 新数据
        mode: 导入模式
        id_column: ID 列名（用于识别重复）
        
    Returns:
        (合并后的 DataFrame, 导入结果)
    """
    total_count = len(new_df)
    
    if mode == ImportMode.REPLACE:
        # 替换模式：直接使用新数据
        return new_df.copy(), ImportResult(
            success=True,
            message=f"替换模式：导入 {total_count} 条记录",
            total_count=total_count,
            imported_count=total_count,
            skipped_count=0,
            error_count=0,
        )
    
    if existing_df.empty:
        # 现有数据为空，直接使用新数据
        return new_df.copy(), ImportResult(
            success=True,
            message=f"导入 {total_count} 条记录",
            total_count=total_count,
            imported_count=total_count,
            skipped_count=0,
            error_count=0,
        )
    
    # 确定 ID 列
    if id_column is None:
        id_column = _get_id_column(new_df)
    
    if id_column is None or id_column not in new_df.columns:
        # 没有 ID 列，简单追加
        if mode == ImportMode.MERGE:
            result_df = pd.concat([existing_df, new_df], ignore_index=True)
            return result_df, ImportResult(
                success=True,
                message=f"合并模式：追加 {total_count} 条记录",
                total_count=total_count,
                imported_count=total_count,
                skipped_count=0,
                error_count=0,
            )
        else:  # SKIP
            result_df = pd.concat([existing_df, new_df], ignore_index=True)
            return result_df, ImportResult(
                success=True,
                message=f"跳过重复模式：追加 {total_count} 条记录（无 ID 列，无法检测重复）",
                total_count=total_count,
                imported_count=total_count,
                skipped_count=0,
                error_count=0,
            )
    
    # 有 ID 列，检测重复
    existing_ids = set(existing_df[id_column].dropna().astype(str))
    
    imported_count = 0
    skipped_count = 0
    updated_count = 0
    
    if mode == ImportMode.MERGE:
        # 合并模式：更新重复项，添加新项
        result_rows = []
        existing_dict = {str(row[id_column]): row for _, row in existing_df.iterrows()}
        
        for _, row in new_df.iterrows():
            row_id = str(row[id_column])
            if row_id in existing_dict:
                # 更新现有记录
                existing_dict[row_id] = row
                updated_count += 1
            else:
                # 新记录
                existing_dict[row_id] = row
                imported_count += 1
        
        result_df = pd.DataFrame(list(existing_dict.values()))
        
        return result_df, ImportResult(
            success=True,
            message=f"合并模式：新增 {imported_count} 条，更新 {updated_count} 条",
            total_count=total_count,
            imported_count=imported_count + updated_count,
            skipped_count=0,
            error_count=0,
        )
    
    else:  # SKIP
        # 跳过重复模式：只添加新项
        new_rows = []
        
        for _, row in new_df.iterrows():
            row_id = str(row[id_column])
            if row_id in existing_ids:
                skipped_count += 1
            else:
                new_rows.append(row)
                imported_count += 1
        
        if new_rows:
            new_df_filtered = pd.DataFrame(new_rows)
            result_df = pd.concat([existing_df, new_df_filtered], ignore_index=True)
        else:
            result_df = existing_df.copy()
        
        return result_df, ImportResult(
            success=True,
            message=f"跳过重复模式：导入 {imported_count} 条，跳过 {skipped_count} 条重复",
            total_count=total_count,
            imported_count=imported_count,
            skipped_count=skipped_count,
            error_count=0,
        )


def import_with_mode(
    file_path: Union[str, Path],
    existing_df: Optional[pd.DataFrame],
    mode: ImportMode,
    id_column: Optional[str] = None,
) -> tuple[Optional[pd.DataFrame], ImportResult]:
    """导入文件并按模式处理
    
    Args:
        file_path: 文件路径
        existing_df: 现有数据（可选）
        mode: 导入模式
        id_column: ID 列名
        
    Returns:
        (合并后的 DataFrame, 导入结果)
    """
    # 导入新数据
    new_df, error = import_dataframe(file_path)
    
    if new_df is None:
        return None, ImportResult(
            success=False,
            message=error,
            errors=[error],
        )
    
    # 如果没有现有数据，直接返回新数据
    if existing_df is None or existing_df.empty:
        return new_df, ImportResult(
            success=True,
            message=f"导入 {len(new_df)} 条记录",
            total_count=len(new_df),
            imported_count=len(new_df),
            skipped_count=0,
            error_count=0,
        )
    
    # 合并数据
    return merge_dataframes(existing_df, new_df, mode, id_column)


# ============================================================================
# 记录列表导入函数
# ============================================================================

def import_records_from_json(
    file_path: Union[str, Path],
) -> tuple[Optional[List[Dict[str, Any]]], str]:
    """从 JSON 文件导入记录列表
    
    Args:
        file_path: 文件路径
        
    Returns:
        (记录列表, 错误消息) - 成功时错误消息为空字符串
    """
    path = Path(file_path)
    
    if not path.exists():
        return None, f"文件不存在: {path}"
    
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        
        # 处理不同的 JSON 结构
        if isinstance(data, list):
            return data, ""
        elif isinstance(data, dict):
            # 尝试从常见键中提取列表
            for key in ["records", "data", "results", "items", "edges"]:
                if key in data and isinstance(data[key], list):
                    return data[key], ""
            # 如果没有找到列表，返回包含整个字典的列表
            return [data], ""
        else:
            return None, "JSON 文件格式不正确，期望列表或字典"
    except json.JSONDecodeError as e:
        return None, f"JSON 解析失败: {str(e)}"
    except Exception as e:
        return None, f"导入失败: {str(e)}"


def merge_records(
    existing_records: List[Dict[str, Any]],
    new_records: List[Dict[str, Any]],
    mode: ImportMode,
    id_key: str = "id",
) -> tuple[List[Dict[str, Any]], ImportResult]:
    """合并记录列表
    
    Args:
        existing_records: 现有记录
        new_records: 新记录
        mode: 导入模式
        id_key: ID 键名
        
    Returns:
        (合并后的记录列表, 导入结果)
    """
    total_count = len(new_records)
    
    if mode == ImportMode.REPLACE:
        return new_records.copy(), ImportResult(
            success=True,
            message=f"替换模式：导入 {total_count} 条记录",
            total_count=total_count,
            imported_count=total_count,
            skipped_count=0,
            error_count=0,
        )
    
    if not existing_records:
        return new_records.copy(), ImportResult(
            success=True,
            message=f"导入 {total_count} 条记录",
            total_count=total_count,
            imported_count=total_count,
            skipped_count=0,
            error_count=0,
        )
    
    # 构建现有记录的 ID 集合和字典
    existing_dict = {}
    for record in existing_records:
        if id_key in record:
            existing_dict[str(record[id_key])] = record
    
    imported_count = 0
    skipped_count = 0
    updated_count = 0
    
    if mode == ImportMode.MERGE:
        # 合并模式
        for record in new_records:
            record_id = str(record.get(id_key, ""))
            if record_id and record_id in existing_dict:
                existing_dict[record_id] = record
                updated_count += 1
            else:
                existing_dict[record_id or str(len(existing_dict))] = record
                imported_count += 1
        
        result = list(existing_dict.values())
        return result, ImportResult(
            success=True,
            message=f"合并模式：新增 {imported_count} 条，更新 {updated_count} 条",
            total_count=total_count,
            imported_count=imported_count + updated_count,
            skipped_count=0,
            error_count=0,
        )
    
    else:  # SKIP
        result = existing_records.copy()
        for record in new_records:
            record_id = str(record.get(id_key, ""))
            if record_id and record_id in existing_dict:
                skipped_count += 1
            else:
                result.append(record)
                imported_count += 1
        
        return result, ImportResult(
            success=True,
            message=f"跳过重复模式：导入 {imported_count} 条，跳过 {skipped_count} 条重复",
            total_count=total_count,
            imported_count=imported_count,
            skipped_count=skipped_count,
            error_count=0,
        )


# ============================================================================
# 便捷导出函数
# ============================================================================

def quick_export(
    data: Union[pd.DataFrame, pd.Series, List[Dict[str, Any]], Dict[str, Any]],
    file_path: Union[str, Path],
    format: Optional[ExportFormat] = None,
) -> ExportResult:
    """快速导出数据（自动检测数据类型和格式）
    
    Args:
        data: 要导出的数据
        file_path: 导出文件路径
        format: 导出格式（可选，不提供则根据扩展名自动检测）
        
    Returns:
        ExportResult 导出结果
    """
    path = Path(file_path)
    
    # 确定格式
    if format is None:
        suffix = path.suffix.lower()
        format_map = {
            ".csv": ExportFormat.CSV,
            ".json": ExportFormat.JSON,
            ".parquet": ExportFormat.PARQUET,
        }
        format = format_map.get(suffix, ExportFormat.CSV)
    
    # 根据数据类型选择导出函数
    if isinstance(data, pd.DataFrame):
        return export_dataframe(data, path, ExportConfig(format=format))
    elif isinstance(data, pd.Series):
        if format == ExportFormat.CSV:
            return export_series_to_csv(data, path)
        else:
            df = data.to_frame()
            return export_dataframe(df, path, ExportConfig(format=format))
    elif isinstance(data, list):
        if format == ExportFormat.JSON:
            return export_dict_to_json(data, path)
        else:
            df = pd.DataFrame(data)
            return export_dataframe(df, path, ExportConfig(format=format))
    elif isinstance(data, dict):
        if format == ExportFormat.JSON:
            return export_dict_to_json(data, path)
        else:
            # 尝试转换为 DataFrame
            try:
                df = pd.DataFrame([data])
                return export_dataframe(df, path, ExportConfig(format=format))
            except Exception:
                return ExportResult(
                    success=False,
                    message="无法将字典转换为表格格式，请使用 JSON 格式",
                )
    else:
        return ExportResult(
            success=False,
            message=f"不支持的数据类型: {type(data)}",
        )


# ============================================================================
# 导出
# ============================================================================

__all__ = [
    # 枚举类型
    "ExportFormat",
    "ImportMode",
    # 数据类
    "ExportResult",
    "ImportResult",
    "ExportConfig",
    # DataFrame 导出函数
    "export_dataframe_to_csv",
    "export_dataframe_to_json",
    "export_dataframe_to_parquet",
    "export_dataframe",
    # 字典/列表导出函数
    "export_dict_to_json",
    "export_records_to_csv",
    # 时间序列导出函数
    "export_series_to_csv",
    # 回测结果导出函数
    "export_backtest_results",
    # 因果分析结果导出函数
    "export_causal_results",
    "export_alpha_factor",
    # DataFrame 导入函数
    "import_dataframe_from_csv",
    "import_dataframe_from_json",
    "import_dataframe_from_parquet",
    "import_dataframe",
    # 导入模式处理函数
    "merge_dataframes",
    "import_with_mode",
    # 记录列表导入函数
    "import_records_from_json",
    "merge_records",
    # 便捷函数
    "quick_export",
]
