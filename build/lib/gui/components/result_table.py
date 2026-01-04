"""
Result Table Component Module

结果表格组件模块，提供：
- 表格数据转换函数（DataFrame 到表格数据）
- 数值格式化
- 排序和筛选函数
- 对比表格生成函数
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

import numpy as np
import pandas as pd


# ============================================================================
# 枚举类型
# ============================================================================

class SortOrder(Enum):
    """排序顺序"""
    ASC = "asc"       # 升序
    DESC = "desc"     # 降序


class FilterOperator(Enum):
    """筛选操作符"""
    EQ = "eq"         # 等于
    NE = "ne"         # 不等于
    GT = "gt"         # 大于
    GE = "ge"         # 大于等于
    LT = "lt"         # 小于
    LE = "le"         # 小于等于
    CONTAINS = "contains"  # 包含（字符串）
    IN = "in"         # 在列表中
    NOT_IN = "not_in" # 不在列表中
    BETWEEN = "between"  # 在范围内


# ============================================================================
# 数据类
# ============================================================================

@dataclass
class ColumnFormat:
    """列格式配置
    
    Attributes:
        name: 列名
        display_name: 显示名称
        format_type: 格式类型 (number, percent, currency, date, text)
        decimals: 小数位数（数值类型）
        prefix: 前缀
        suffix: 后缀
        width: 列宽度
        align: 对齐方式 (left, center, right)
    """
    name: str
    display_name: Optional[str] = None
    format_type: str = "text"
    decimals: int = 4
    prefix: str = ""
    suffix: str = ""
    width: Optional[int] = None
    align: str = "left"
    
    def __post_init__(self):
        if self.display_name is None:
            self.display_name = self.name


@dataclass
class TableConfig:
    """表格配置
    
    Attributes:
        columns: 要显示的列名列表（None 表示所有列）
        column_formats: 列格式配置字典
        sortable: 是否可排序
        filterable: 是否可筛选
        selectable: 是否可选择行
        page_size: 每页行数
        show_index: 是否显示索引
    """
    columns: Optional[List[str]] = None
    column_formats: Dict[str, ColumnFormat] = field(default_factory=dict)
    sortable: bool = True
    filterable: bool = True
    selectable: bool = True
    page_size: int = 20
    show_index: bool = False


@dataclass
class SortConfig:
    """排序配置
    
    Attributes:
        column: 排序列名
        order: 排序顺序
    """
    column: str
    order: SortOrder = SortOrder.DESC


@dataclass
class FilterCondition:
    """筛选条件
    
    Attributes:
        column: 筛选列名
        operator: 筛选操作符
        value: 筛选值
    """
    column: str
    operator: FilterOperator
    value: Any


@dataclass
class TableData:
    """表格数据
    
    Attributes:
        headers: 表头列表（显示名称）
        columns: 列名列表（原始名称）
        rows: 数据行列表（每行是值列表）
        row_count: 总行数
        column_count: 列数
        formats: 列格式配置
    """
    headers: List[str]
    columns: List[str]
    rows: List[List[Any]]
    row_count: int
    column_count: int
    formats: Dict[str, ColumnFormat] = field(default_factory=dict)


@dataclass
class ComparisonRow:
    """对比行
    
    Attributes:
        metric: 指标名称
        display_name: 显示名称
        value1: 第一条记录的值
        value2: 第二条记录的值
        diff: 差值
        diff_pct: 差值百分比
        format_type: 格式类型
    """
    metric: str
    display_name: str
    value1: Any
    value2: Any
    diff: Optional[float] = None
    diff_pct: Optional[float] = None
    format_type: str = "number"


@dataclass
class ComparisonTable:
    """对比表格
    
    Attributes:
        record1_name: 第一条记录名称
        record2_name: 第二条记录名称
        rows: 对比行列表
    """
    record1_name: str
    record2_name: str
    rows: List[ComparisonRow]


# ============================================================================
# 默认格式配置
# ============================================================================

# 常用回测指标的默认格式
DEFAULT_METRIC_FORMATS: Dict[str, ColumnFormat] = {
    # 收益率相关
    "total_return": ColumnFormat(
        name="total_return",
        display_name="总收益率",
        format_type="percent",
        decimals=2,
        suffix="%"
    ),
    "annual_return": ColumnFormat(
        name="annual_return",
        display_name="年化收益率",
        format_type="percent",
        decimals=2,
        suffix="%"
    ),
    "cagr": ColumnFormat(
        name="cagr",
        display_name="复合年化收益率",
        format_type="percent",
        decimals=2,
        suffix="%"
    ),
    # 风险相关
    "max_drawdown": ColumnFormat(
        name="max_drawdown",
        display_name="最大回撤",
        format_type="percent",
        decimals=2,
        suffix="%"
    ),
    "volatility": ColumnFormat(
        name="volatility",
        display_name="波动率",
        format_type="percent",
        decimals=2,
        suffix="%"
    ),
    "annual_volatility": ColumnFormat(
        name="annual_volatility",
        display_name="年化波动率",
        format_type="percent",
        decimals=2,
        suffix="%"
    ),
    # 比率相关
    "sharpe_ratio": ColumnFormat(
        name="sharpe_ratio",
        display_name="夏普比率",
        format_type="number",
        decimals=3
    ),
    "sortino_ratio": ColumnFormat(
        name="sortino_ratio",
        display_name="索提诺比率",
        format_type="number",
        decimals=3
    ),
    "calmar_ratio": ColumnFormat(
        name="calmar_ratio",
        display_name="卡玛比率",
        format_type="number",
        decimals=3
    ),
    # 交易相关
    "win_rate": ColumnFormat(
        name="win_rate",
        display_name="胜率",
        format_type="percent",
        decimals=2,
        suffix="%"
    ),
    "trade_count": ColumnFormat(
        name="trade_count",
        display_name="交易次数",
        format_type="number",
        decimals=0
    ),
    "profit_factor": ColumnFormat(
        name="profit_factor",
        display_name="盈亏比",
        format_type="number",
        decimals=2
    ),
    # RankIC 相关
    "rank_ic_mean": ColumnFormat(
        name="rank_ic_mean",
        display_name="RankIC均值",
        format_type="number",
        decimals=4
    ),
    "rank_ic_std": ColumnFormat(
        name="rank_ic_std",
        display_name="RankIC标准差",
        format_type="number",
        decimals=4
    ),
    "rank_ic_ir": ColumnFormat(
        name="rank_ic_ir",
        display_name="RankIC IR",
        format_type="number",
        decimals=4
    ),
    "rank_ic_positive_ratio": ColumnFormat(
        name="rank_ic_positive_ratio",
        display_name="RankIC正比例",
        format_type="percent",
        decimals=2,
        suffix="%"
    ),
    # 时间相关
    "timestamp": ColumnFormat(
        name="timestamp",
        display_name="时间",
        format_type="date"
    ),
    "created_at": ColumnFormat(
        name="created_at",
        display_name="创建时间",
        format_type="date"
    ),
    "updated_at": ColumnFormat(
        name="updated_at",
        display_name="更新时间",
        format_type="date"
    ),
}


# ============================================================================
# 数值格式化函数
# ============================================================================

def format_value(
    value: Any,
    format_config: Optional[ColumnFormat] = None,
) -> str:
    """格式化单个值
    
    Args:
        value: 要格式化的值
        format_config: 格式配置
        
    Returns:
        格式化后的字符串
    """
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return "-"
    
    if format_config is None:
        return str(value)
    
    fmt_type = format_config.format_type
    decimals = format_config.decimals
    prefix = format_config.prefix
    suffix = format_config.suffix
    
    try:
        if fmt_type == "number":
            if isinstance(value, (int, float)):
                if decimals == 0:
                    formatted = f"{int(round(value)):,}"
                else:
                    formatted = f"{value:,.{decimals}f}"
            else:
                formatted = str(value)
        
        elif fmt_type == "percent":
            if isinstance(value, (int, float)):
                # 假设值已经是百分比形式（如 0.15 表示 15%）
                # 如果值小于 1 且大于 -1，则乘以 100
                if -1 < value < 1 and value != 0:
                    pct_value = value * 100
                else:
                    pct_value = value
                formatted = f"{pct_value:.{decimals}f}"
            else:
                formatted = str(value)
        
        elif fmt_type == "currency":
            if isinstance(value, (int, float)):
                formatted = f"{value:,.{decimals}f}"
            else:
                formatted = str(value)
        
        elif fmt_type == "date":
            if isinstance(value, (pd.Timestamp, np.datetime64)):
                formatted = pd.Timestamp(value).strftime("%Y-%m-%d %H:%M:%S")
            elif hasattr(value, "strftime"):
                formatted = value.strftime("%Y-%m-%d %H:%M:%S")
            else:
                formatted = str(value)
        
        else:  # text
            formatted = str(value)
        
        return f"{prefix}{formatted}{suffix}"
    
    except Exception:
        return str(value)


def format_number(
    value: Union[int, float],
    decimals: int = 4,
    use_thousands_sep: bool = True,
) -> str:
    """格式化数值
    
    Args:
        value: 数值
        decimals: 小数位数
        use_thousands_sep: 是否使用千分位分隔符
        
    Returns:
        格式化后的字符串
    """
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return "-"
    
    try:
        if decimals == 0:
            if use_thousands_sep:
                return f"{int(round(value)):,}"
            else:
                return str(int(round(value)))
        else:
            if use_thousands_sep:
                return f"{value:,.{decimals}f}"
            else:
                return f"{value:.{decimals}f}"
    except Exception:
        return str(value)


def format_percent(
    value: Union[int, float],
    decimals: int = 2,
    multiply_100: bool = True,
) -> str:
    """格式化百分比
    
    Args:
        value: 数值（如 0.15 或 15）
        decimals: 小数位数
        multiply_100: 是否乘以 100
        
    Returns:
        格式化后的字符串（如 "15.00%"）
    """
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return "-"
    
    try:
        if multiply_100 and -1 < value < 1 and value != 0:
            pct_value = value * 100
        else:
            pct_value = value
        return f"{pct_value:.{decimals}f}%"
    except Exception:
        return str(value)


# ============================================================================
# 表格数据转换函数
# ============================================================================

def dataframe_to_table_data(
    df: pd.DataFrame,
    config: Optional[TableConfig] = None,
) -> TableData:
    """将 DataFrame 转换为表格数据
    
    Args:
        df: 数据 DataFrame
        config: 表格配置
        
    Returns:
        TableData 对象
    """
    cfg = config or TableConfig()
    
    # 确定要显示的列
    if cfg.columns:
        columns = [c for c in cfg.columns if c in df.columns]
    else:
        columns = list(df.columns)
    
    # 获取列格式配置
    formats = {}
    for col in columns:
        if col in cfg.column_formats:
            formats[col] = cfg.column_formats[col]
        elif col in DEFAULT_METRIC_FORMATS:
            formats[col] = DEFAULT_METRIC_FORMATS[col]
        else:
            formats[col] = ColumnFormat(name=col)
    
    # 生成表头
    headers = [formats[col].display_name or col for col in columns]
    
    # 转换数据行
    rows = []
    for idx, row in df.iterrows():
        row_data = []
        for col in columns:
            value = row[col]
            row_data.append(value)
        rows.append(row_data)
    
    return TableData(
        headers=headers,
        columns=columns,
        rows=rows,
        row_count=len(rows),
        column_count=len(columns),
        formats=formats,
    )


def table_data_to_formatted_rows(
    table_data: TableData,
) -> List[List[str]]:
    """将表格数据转换为格式化的字符串行
    
    Args:
        table_data: TableData 对象
        
    Returns:
        格式化后的字符串行列表
    """
    formatted_rows = []
    
    for row in table_data.rows:
        formatted_row = []
        for i, value in enumerate(row):
            col = table_data.columns[i]
            fmt = table_data.formats.get(col)
            formatted_value = format_value(value, fmt)
            formatted_row.append(formatted_value)
        formatted_rows.append(formatted_row)
    
    return formatted_rows


def dataframe_to_display_df(
    df: pd.DataFrame,
    config: Optional[TableConfig] = None,
) -> pd.DataFrame:
    """将 DataFrame 转换为显示用的 DataFrame（值已格式化）
    
    Args:
        df: 原始数据 DataFrame
        config: 表格配置
        
    Returns:
        格式化后的 DataFrame
    """
    table_data = dataframe_to_table_data(df, config)
    formatted_rows = table_data_to_formatted_rows(table_data)
    
    display_df = pd.DataFrame(
        formatted_rows,
        columns=table_data.headers,
    )
    
    return display_df


def records_to_dataframe(
    records: List[Dict[str, Any]],
) -> pd.DataFrame:
    """将记录列表转换为 DataFrame
    
    Args:
        records: 记录字典列表
        
    Returns:
        DataFrame
    """
    if not records:
        return pd.DataFrame()
    
    return pd.DataFrame(records)



# ============================================================================
# 排序函数
# ============================================================================

def sort_dataframe(
    df: pd.DataFrame,
    sort_configs: List[SortConfig],
) -> pd.DataFrame:
    """对 DataFrame 进行多列排序
    
    Args:
        df: 数据 DataFrame
        sort_configs: 排序配置列表（按优先级排序）
        
    Returns:
        排序后的 DataFrame
    """
    if not sort_configs or df.empty:
        return df.copy()
    
    # 过滤有效的排序列
    valid_configs = [
        cfg for cfg in sort_configs 
        if cfg.column in df.columns
    ]
    
    if not valid_configs:
        return df.copy()
    
    # 构建排序参数
    by = [cfg.column for cfg in valid_configs]
    ascending = [cfg.order == SortOrder.ASC for cfg in valid_configs]
    
    return df.sort_values(by=by, ascending=ascending).reset_index(drop=True)


def sort_by_column(
    df: pd.DataFrame,
    column: str,
    ascending: bool = True,
) -> pd.DataFrame:
    """按单列排序
    
    Args:
        df: 数据 DataFrame
        column: 排序列名
        ascending: 是否升序
        
    Returns:
        排序后的 DataFrame
    """
    if column not in df.columns or df.empty:
        return df.copy()
    
    return df.sort_values(by=column, ascending=ascending).reset_index(drop=True)


def sort_by_multiple_columns(
    df: pd.DataFrame,
    columns: List[str],
    ascending: Union[bool, List[bool]] = True,
) -> pd.DataFrame:
    """按多列排序
    
    Args:
        df: 数据 DataFrame
        columns: 排序列名列表
        ascending: 是否升序（单个布尔值或列表）
        
    Returns:
        排序后的 DataFrame
    """
    if not columns or df.empty:
        return df.copy()
    
    # 过滤有效列
    valid_columns = [c for c in columns if c in df.columns]
    
    if not valid_columns:
        return df.copy()
    
    # 处理 ascending 参数
    if isinstance(ascending, bool):
        asc_list = [ascending] * len(valid_columns)
    else:
        asc_list = ascending[:len(valid_columns)]
        # 如果 ascending 列表长度不足，用 True 填充
        while len(asc_list) < len(valid_columns):
            asc_list.append(True)
    
    return df.sort_values(by=valid_columns, ascending=asc_list).reset_index(drop=True)


# ============================================================================
# 筛选函数
# ============================================================================

def apply_filter(
    df: pd.DataFrame,
    condition: FilterCondition,
) -> pd.DataFrame:
    """应用单个筛选条件
    
    Args:
        df: 数据 DataFrame
        condition: 筛选条件
        
    Returns:
        筛选后的 DataFrame
    """
    if condition.column not in df.columns or df.empty:
        return df.copy()
    
    col = df[condition.column]
    op = condition.operator
    val = condition.value
    
    try:
        if op == FilterOperator.EQ:
            mask = col == val
        elif op == FilterOperator.NE:
            mask = col != val
        elif op == FilterOperator.GT:
            mask = col > val
        elif op == FilterOperator.GE:
            mask = col >= val
        elif op == FilterOperator.LT:
            mask = col < val
        elif op == FilterOperator.LE:
            mask = col <= val
        elif op == FilterOperator.CONTAINS:
            # 字符串包含
            mask = col.astype(str).str.contains(str(val), case=False, na=False)
        elif op == FilterOperator.IN:
            # 在列表中
            if isinstance(val, (list, tuple, set)):
                mask = col.isin(val)
            else:
                mask = col == val
        elif op == FilterOperator.NOT_IN:
            # 不在列表中
            if isinstance(val, (list, tuple, set)):
                mask = ~col.isin(val)
            else:
                mask = col != val
        elif op == FilterOperator.BETWEEN:
            # 在范围内
            if isinstance(val, (list, tuple)) and len(val) >= 2:
                mask = (col >= val[0]) & (col <= val[1])
            else:
                mask = pd.Series([True] * len(df))
        else:
            mask = pd.Series([True] * len(df))
        
        return df[mask].reset_index(drop=True)
    
    except Exception:
        return df.copy()


def apply_filters(
    df: pd.DataFrame,
    conditions: List[FilterCondition],
    logic: str = "and",
) -> pd.DataFrame:
    """应用多个筛选条件
    
    Args:
        df: 数据 DataFrame
        conditions: 筛选条件列表
        logic: 逻辑运算 ("and" 或 "or")
        
    Returns:
        筛选后的 DataFrame
    """
    if not conditions or df.empty:
        return df.copy()
    
    # 计算每个条件的掩码
    masks = []
    for condition in conditions:
        if condition.column not in df.columns:
            continue
        
        col = df[condition.column]
        op = condition.operator
        val = condition.value
        
        try:
            if op == FilterOperator.EQ:
                mask = col == val
            elif op == FilterOperator.NE:
                mask = col != val
            elif op == FilterOperator.GT:
                mask = col > val
            elif op == FilterOperator.GE:
                mask = col >= val
            elif op == FilterOperator.LT:
                mask = col < val
            elif op == FilterOperator.LE:
                mask = col <= val
            elif op == FilterOperator.CONTAINS:
                mask = col.astype(str).str.contains(str(val), case=False, na=False)
            elif op == FilterOperator.IN:
                if isinstance(val, (list, tuple, set)):
                    mask = col.isin(val)
                else:
                    mask = col == val
            elif op == FilterOperator.NOT_IN:
                if isinstance(val, (list, tuple, set)):
                    mask = ~col.isin(val)
                else:
                    mask = col != val
            elif op == FilterOperator.BETWEEN:
                if isinstance(val, (list, tuple)) and len(val) >= 2:
                    mask = (col >= val[0]) & (col <= val[1])
                else:
                    continue
            else:
                continue
            
            masks.append(mask)
        except Exception:
            continue
    
    if not masks:
        return df.copy()
    
    # 组合掩码
    if logic.lower() == "or":
        combined_mask = masks[0]
        for mask in masks[1:]:
            combined_mask = combined_mask | mask
    else:  # and
        combined_mask = masks[0]
        for mask in masks[1:]:
            combined_mask = combined_mask & mask
    
    return df[combined_mask].reset_index(drop=True)


def filter_by_value(
    df: pd.DataFrame,
    column: str,
    value: Any,
    operator: str = "eq",
) -> pd.DataFrame:
    """按值筛选（便捷函数）
    
    Args:
        df: 数据 DataFrame
        column: 筛选列名
        value: 筛选值
        operator: 操作符字符串 (eq, ne, gt, ge, lt, le, contains, in, not_in, between)
        
    Returns:
        筛选后的 DataFrame
    """
    try:
        op = FilterOperator(operator)
    except ValueError:
        op = FilterOperator.EQ
    
    condition = FilterCondition(column=column, operator=op, value=value)
    return apply_filter(df, condition)


def filter_by_range(
    df: pd.DataFrame,
    column: str,
    min_value: Optional[float] = None,
    max_value: Optional[float] = None,
) -> pd.DataFrame:
    """按范围筛选（便捷函数）
    
    Args:
        df: 数据 DataFrame
        column: 筛选列名
        min_value: 最小值（包含）
        max_value: 最大值（包含）
        
    Returns:
        筛选后的 DataFrame
    """
    if column not in df.columns or df.empty:
        return df.copy()
    
    result = df.copy()
    
    if min_value is not None:
        result = result[result[column] >= min_value]
    
    if max_value is not None:
        result = result[result[column] <= max_value]
    
    return result.reset_index(drop=True)


def filter_by_keyword(
    df: pd.DataFrame,
    columns: List[str],
    keyword: str,
    case_sensitive: bool = False,
) -> pd.DataFrame:
    """按关键词筛选（在多列中搜索）
    
    Args:
        df: 数据 DataFrame
        columns: 要搜索的列名列表
        keyword: 搜索关键词
        case_sensitive: 是否区分大小写
        
    Returns:
        筛选后的 DataFrame
    """
    if not columns or not keyword or df.empty:
        return df.copy()
    
    # 过滤有效列
    valid_columns = [c for c in columns if c in df.columns]
    
    if not valid_columns:
        return df.copy()
    
    # 在每列中搜索关键词
    masks = []
    for col in valid_columns:
        try:
            mask = df[col].astype(str).str.contains(
                keyword, 
                case=case_sensitive, 
                na=False
            )
            masks.append(mask)
        except Exception:
            continue
    
    if not masks:
        return df.copy()
    
    # 任一列匹配即可
    combined_mask = masks[0]
    for mask in masks[1:]:
        combined_mask = combined_mask | mask
    
    return df[combined_mask].reset_index(drop=True)


# ============================================================================
# 排序和筛选组合函数
# ============================================================================

def sort_and_filter(
    df: pd.DataFrame,
    sort_configs: Optional[List[SortConfig]] = None,
    filter_conditions: Optional[List[FilterCondition]] = None,
    filter_logic: str = "and",
) -> pd.DataFrame:
    """排序和筛选组合操作
    
    Args:
        df: 数据 DataFrame
        sort_configs: 排序配置列表
        filter_conditions: 筛选条件列表
        filter_logic: 筛选逻辑 ("and" 或 "or")
        
    Returns:
        处理后的 DataFrame
    """
    result = df.copy()
    
    # 先筛选
    if filter_conditions:
        result = apply_filters(result, filter_conditions, filter_logic)
    
    # 再排序
    if sort_configs:
        result = sort_dataframe(result, sort_configs)
    
    return result



# ============================================================================
# 对比表格生成函数
# ============================================================================

def create_comparison_table(
    record1: Dict[str, Any],
    record2: Dict[str, Any],
    metrics: Optional[List[str]] = None,
    record1_name: str = "记录 1",
    record2_name: str = "记录 2",
    include_diff: bool = True,
    include_diff_pct: bool = True,
) -> ComparisonTable:
    """生成两条记录的指标对比表格
    
    Args:
        record1: 第一条记录
        record2: 第二条记录
        metrics: 要对比的指标列表（None 表示所有共同指标）
        record1_name: 第一条记录名称
        record2_name: 第二条记录名称
        include_diff: 是否包含差值
        include_diff_pct: 是否包含差值百分比
        
    Returns:
        ComparisonTable 对象
    """
    # 确定要对比的指标
    if metrics:
        compare_metrics = metrics
    else:
        # 使用两条记录的共同键
        keys1 = set(record1.keys())
        keys2 = set(record2.keys())
        compare_metrics = list(keys1 & keys2)
    
    rows = []
    for metric in compare_metrics:
        value1 = record1.get(metric)
        value2 = record2.get(metric)
        
        # 获取显示名称和格式类型
        if metric in DEFAULT_METRIC_FORMATS:
            fmt = DEFAULT_METRIC_FORMATS[metric]
            display_name = fmt.display_name or metric
            format_type = fmt.format_type
        else:
            display_name = metric
            format_type = "number" if isinstance(value1, (int, float)) else "text"
        
        # 计算差值
        diff = None
        diff_pct = None
        
        if include_diff and isinstance(value1, (int, float)) and isinstance(value2, (int, float)):
            if not (np.isnan(value1) or np.isnan(value2)):
                diff = value2 - value1
                
                if include_diff_pct and value1 != 0:
                    diff_pct = (diff / abs(value1)) * 100
        
        rows.append(ComparisonRow(
            metric=metric,
            display_name=display_name,
            value1=value1,
            value2=value2,
            diff=diff,
            diff_pct=diff_pct,
            format_type=format_type,
        ))
    
    return ComparisonTable(
        record1_name=record1_name,
        record2_name=record2_name,
        rows=rows,
    )


def comparison_table_to_dataframe(
    comparison: ComparisonTable,
    include_diff: bool = True,
    include_diff_pct: bool = True,
) -> pd.DataFrame:
    """将对比表格转换为 DataFrame
    
    Args:
        comparison: ComparisonTable 对象
        include_diff: 是否包含差值列
        include_diff_pct: 是否包含差值百分比列
        
    Returns:
        DataFrame
    """
    data = []
    
    for row in comparison.rows:
        row_data = {
            "指标": row.display_name,
            comparison.record1_name: row.value1,
            comparison.record2_name: row.value2,
        }
        
        if include_diff and row.diff is not None:
            row_data["差值"] = row.diff
        
        if include_diff_pct and row.diff_pct is not None:
            row_data["差值%"] = row.diff_pct
        
        data.append(row_data)
    
    return pd.DataFrame(data)


def format_comparison_table(
    comparison: ComparisonTable,
) -> pd.DataFrame:
    """格式化对比表格为显示用 DataFrame
    
    Args:
        comparison: ComparisonTable 对象
        
    Returns:
        格式化后的 DataFrame
    """
    data = []
    
    for row in comparison.rows:
        # 获取格式配置
        if row.metric in DEFAULT_METRIC_FORMATS:
            fmt = DEFAULT_METRIC_FORMATS[row.metric]
        else:
            fmt = ColumnFormat(name=row.metric, format_type=row.format_type)
        
        # 格式化值
        formatted_value1 = format_value(row.value1, fmt)
        formatted_value2 = format_value(row.value2, fmt)
        
        row_data = {
            "指标": row.display_name,
            comparison.record1_name: formatted_value1,
            comparison.record2_name: formatted_value2,
        }
        
        # 格式化差值
        if row.diff is not None:
            diff_sign = "+" if row.diff > 0 else ""
            row_data["差值"] = f"{diff_sign}{format_number(row.diff, decimals=fmt.decimals)}"
        else:
            row_data["差值"] = "-"
        
        # 格式化差值百分比
        if row.diff_pct is not None:
            diff_sign = "+" if row.diff_pct > 0 else ""
            row_data["差值%"] = f"{diff_sign}{row.diff_pct:.2f}%"
        else:
            row_data["差值%"] = "-"
        
        data.append(row_data)
    
    return pd.DataFrame(data)


def compare_backtest_records(
    record1: Dict[str, Any],
    record2: Dict[str, Any],
    record1_name: Optional[str] = None,
    record2_name: Optional[str] = None,
) -> pd.DataFrame:
    """对比两条回测记录（便捷函数）
    
    Args:
        record1: 第一条回测记录
        record2: 第二条回测记录
        record1_name: 第一条记录名称
        record2_name: 第二条记录名称
        
    Returns:
        格式化后的对比 DataFrame
    """
    # 默认回测指标
    backtest_metrics = [
        "total_return",
        "annual_return",
        "sharpe_ratio",
        "max_drawdown",
        "volatility",
        "win_rate",
        "trade_count",
        "profit_factor",
        "rank_ic_mean",
        "rank_ic_ir",
    ]
    
    # 过滤存在的指标
    available_metrics = [
        m for m in backtest_metrics 
        if m in record1 or m in record2
    ]
    
    # 生成名称
    name1 = record1_name or record1.get("name", "记录 1")
    name2 = record2_name or record2.get("name", "记录 2")
    
    comparison = create_comparison_table(
        record1=record1,
        record2=record2,
        metrics=available_metrics,
        record1_name=name1,
        record2_name=name2,
    )
    
    return format_comparison_table(comparison)


# ============================================================================
# 导出
# ============================================================================

__all__ = [
    # 枚举类型
    "SortOrder",
    "FilterOperator",
    # 数据类
    "ColumnFormat",
    "TableConfig",
    "SortConfig",
    "FilterCondition",
    "TableData",
    "ComparisonRow",
    "ComparisonTable",
    # 默认格式配置
    "DEFAULT_METRIC_FORMATS",
    # 格式化函数
    "format_value",
    "format_number",
    "format_percent",
    # 表格数据转换函数
    "dataframe_to_table_data",
    "table_data_to_formatted_rows",
    "dataframe_to_display_df",
    "records_to_dataframe",
    # 排序函数
    "sort_dataframe",
    "sort_by_column",
    "sort_by_multiple_columns",
    # 筛选函数
    "apply_filter",
    "apply_filters",
    "filter_by_value",
    "filter_by_range",
    "filter_by_keyword",
    # 排序和筛选组合
    "sort_and_filter",
    # 对比表格函数
    "create_comparison_table",
    "comparison_table_to_dataframe",
    "format_comparison_table",
    "compare_backtest_records",
]
