"""
Data Loader Component Module

Marimo 数据加载组件，提供：
- 文件上传 (mo.ui.file)
- 路径输入 (mo.ui.text)
- 示例数据选择 (mo.ui.dropdown)
- 列映射配置 (mo.ui.dropdown)
- 数据预览和统计展示 (mo.ui.table, mo.stat)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple, Union
import io

import pandas as pd

try:
    import marimo as mo
    HAS_MARIMO = True
except ImportError:
    HAS_MARIMO = False
    mo = None

from gui.utils.data_utils import (
    ColumnMapping,
    DataLoadResult,
    DataStats,
    ValidationError,
    load_csv,
    load_parquet,
    load_data,
    compute_data_stats,
    get_preview,
    apply_column_mapping,
    validate_price_data,
    auto_detect_mapping,
    detect_format_errors,
    generate_error_report,
)


# ============================================================================
# 示例数据配置
# ============================================================================

@dataclass
class SampleDataConfig:
    """示例数据配置
    
    Attributes:
        name: 示例数据名称
        description: 描述
        path: 文件路径
        columns: 列名列表
    """
    name: str
    description: str
    path: str
    columns: List[str] = field(default_factory=list)


# 内置示例数据
SAMPLE_DATA_OPTIONS: Dict[str, SampleDataConfig] = {
    "backtest_results": SampleDataConfig(
        name="回测结果示例",
        description="包含参数组合和回测指标的示例数据",
        path="examples/backtest_results.csv",
        columns=["fast_period", "slow_period", "total_return", "sharpe_ratio", 
                 "max_drawdown", "win_rate", "trade_count"],
    ),
}


def get_sample_data_options() -> Dict[str, str]:
    """获取示例数据选项
    
    Returns:
        {key: display_name} 字典
    """
    options = {"": "-- 选择示例数据 --"}
    for key, config in SAMPLE_DATA_OPTIONS.items():
        options[key] = f"{config.name} - {config.description}"
    return options


def load_sample_data(sample_key: str) -> DataLoadResult:
    """加载示例数据
    
    Args:
        sample_key: 示例数据键名
        
    Returns:
        DataLoadResult
    """
    if sample_key not in SAMPLE_DATA_OPTIONS:
        return DataLoadResult(
            data=None,
            success=False,
            message=f"未知的示例数据: {sample_key}",
            errors=[ValidationError(
                error_type="unknown_sample",
                message=f"未知的示例数据键: {sample_key}",
                suggestion=f"可用选项: {', '.join(SAMPLE_DATA_OPTIONS.keys())}"
            )]
        )
    
    config = SAMPLE_DATA_OPTIONS[sample_key]
    return load_data(config.path)


# ============================================================================
# 数据加载状态
# ============================================================================

@dataclass
class DataLoaderState:
    """数据加载器状态
    
    Attributes:
        load_method: 加载方式 ("upload", "path", "sample")
        file_path: 文件路径
        sample_key: 示例数据键
        data: 加载的数据
        load_result: 加载结果
        column_mapping: 列映射配置
        is_loading: 是否正在加载
        error_message: 错误消息
    """
    load_method: str = "upload"
    file_path: str = ""
    sample_key: str = ""
    data: Optional[pd.DataFrame] = None
    load_result: Optional[DataLoadResult] = None
    column_mapping: Optional[ColumnMapping] = None
    is_loading: bool = False
    error_message: str = ""


# ============================================================================
# 文件处理函数
# ============================================================================

def load_from_file_content(
    content: bytes,
    filename: str,
) -> DataLoadResult:
    """从文件内容加载数据
    
    Args:
        content: 文件内容字节
        filename: 文件名
        
    Returns:
        DataLoadResult
    """
    suffix = Path(filename).suffix.lower()
    
    try:
        if suffix == ".csv":
            # 尝试不同编码
            for encoding in ["utf-8", "gbk", "gb2312", "latin1"]:
                try:
                    df = pd.read_csv(io.BytesIO(content), encoding=encoding)
                    stats = compute_data_stats(df)
                    return DataLoadResult(
                        data=df,
                        success=True,
                        message=f"成功加载 {stats.row_count} 行数据",
                        stats=stats
                    )
                except UnicodeDecodeError:
                    continue
            
            return DataLoadResult(
                data=None,
                success=False,
                message="无法解析文件编码",
                errors=[ValidationError(
                    error_type="encoding_error",
                    message="无法识别文件编码",
                    suggestion="请尝试将文件转换为 UTF-8 编码"
                )]
            )
        
        elif suffix == ".parquet":
            df = pd.read_parquet(io.BytesIO(content))
            stats = compute_data_stats(df)
            return DataLoadResult(
                data=df,
                success=True,
                message=f"成功加载 {stats.row_count} 行数据",
                stats=stats
            )
        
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
    
    except Exception as e:
        return DataLoadResult(
            data=None,
            success=False,
            message=f"加载失败: {str(e)}",
            errors=[ValidationError(
                error_type="load_error",
                message="文件加载失败",
                details=str(e)
            )]
        )


# ============================================================================
# Marimo UI 组件创建函数
# ============================================================================

def create_file_upload_ui() -> Any:
    """创建文件上传 UI 组件
    
    Returns:
        mo.ui.file 组件
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    return mo.ui.file(
        filetypes=[".csv", ".parquet"],
        multiple=False,
        label="上传数据文件 (CSV/Parquet)",
    )


def create_path_input_ui(default_path: str = "") -> Any:
    """创建路径输入 UI 组件
    
    Args:
        default_path: 默认路径
        
    Returns:
        mo.ui.text 组件
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    return mo.ui.text(
        value=default_path,
        placeholder="输入文件路径，如: data/prices.csv",
        label="文件路径",
        full_width=True,
    )


def create_sample_data_dropdown() -> Any:
    """创建示例数据选择下拉框
    
    Returns:
        mo.ui.dropdown 组件
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    options = get_sample_data_options()
    return mo.ui.dropdown(
        options=options,
        value="",
        label="选择示例数据",
    )


def create_load_method_tabs() -> Any:
    """创建加载方式选项卡
    
    Returns:
        mo.ui.tabs 组件
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    return mo.ui.tabs({
        "upload": "📁 文件上传",
        "path": "📝 路径输入",
        "sample": "📊 示例数据",
    })


# ============================================================================
# 列映射 UI 组件
# ============================================================================

def create_column_dropdown(
    columns: List[str],
    label: str,
    required: bool = False,
    default_value: str = "",
) -> Any:
    """创建列选择下拉框
    
    Args:
        columns: 可选列名列表
        label: 标签
        required: 是否必需
        default_value: 默认值
        
    Returns:
        mo.ui.dropdown 组件
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    options = {"": "-- 请选择 --" if required else "-- 不选择 --"}
    for col in columns:
        options[col] = col
    
    # 尝试自动选择
    value = default_value
    if not value and columns:
        # 尝试匹配常见列名
        col_lower_map = {c.lower(): c for c in columns}
        common_names = {
            "日期": ["date", "datetime", "time", "timestamp", "日期"],
            "收盘价": ["close", "收盘价", "收盘"],
            "开盘价": ["open", "开盘价", "开盘"],
            "最高价": ["high", "最高价", "最高"],
            "最低价": ["low", "最低价", "最低"],
            "成交量": ["volume", "vol", "成交量"],
        }
        
        label_lower = label.lower()
        for key, candidates in common_names.items():
            if key in label or label_lower in [c.lower() for c in candidates]:
                for candidate in candidates:
                    if candidate in col_lower_map:
                        value = col_lower_map[candidate]
                        break
                break
    
    return mo.ui.dropdown(
        options=options,
        value=value,
        label=f"{label}{'*' if required else ''}",
    )


def create_column_mapping_form(columns: List[str]) -> Dict[str, Any]:
    """创建列映射表单
    
    Args:
        columns: 可用列名列表
        
    Returns:
        包含各列下拉框的字典
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    return {
        "date_column": create_column_dropdown(columns, "日期列", required=True),
        "close_column": create_column_dropdown(columns, "收盘价", required=True),
        "open_column": create_column_dropdown(columns, "开盘价", required=False),
        "high_column": create_column_dropdown(columns, "最高价", required=False),
        "low_column": create_column_dropdown(columns, "最低价", required=False),
        "volume_column": create_column_dropdown(columns, "成交量", required=False),
    }


def get_column_mapping_from_form(form_values: Dict[str, str]) -> Optional[ColumnMapping]:
    """从表单值获取列映射配置
    
    Args:
        form_values: 表单值字典
        
    Returns:
        ColumnMapping 或 None
    """
    date_col = form_values.get("date_column", "")
    close_col = form_values.get("close_column", "")
    
    if not date_col or not close_col:
        return None
    
    return ColumnMapping(
        date_column=date_col,
        close_column=close_col,
        open_column=form_values.get("open_column") or None,
        high_column=form_values.get("high_column") or None,
        low_column=form_values.get("low_column") or None,
        volume_column=form_values.get("volume_column") or None,
    )


# ============================================================================
# 数据预览和统计展示
# ============================================================================

def create_data_preview_table(
    df: pd.DataFrame,
    n_rows: int = 20,
) -> Any:
    """创建数据预览表格
    
    Args:
        df: 数据 DataFrame
        n_rows: 预览行数
        
    Returns:
        mo.ui.table 组件
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    preview_df = get_preview(df, n_rows)
    return mo.ui.table(
        preview_df,
        selection=None,
        pagination=True,
        page_size=10,
        label=f"数据预览 (前 {min(n_rows, len(df))} 行)",
    )


def create_stats_display(stats: DataStats) -> Any:
    """创建统计信息展示
    
    Args:
        stats: 数据统计信息
        
    Returns:
        Marimo 展示组件
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    # 格式化时间范围
    time_range = "N/A"
    if stats.start_date and stats.end_date:
        start_str = stats.start_date.strftime("%Y-%m-%d")
        end_str = stats.end_date.strftime("%Y-%m-%d")
        time_range = f"{start_str} ~ {end_str}"
    
    # 创建统计卡片
    stat_items = [
        mo.stat(
            value=f"{stats.row_count:,}",
            label="数据行数",
        ),
        mo.stat(
            value=f"{stats.column_count}",
            label="列数",
        ),
        mo.stat(
            value=time_range,
            label="时间范围",
        ),
        mo.stat(
            value=stats.frequency or "N/A",
            label="数据频率",
        ),
        mo.stat(
            value=f"{stats.missing_pct:.2f}%",
            label="缺失率",
        ),
    ]
    
    return mo.hstack(stat_items, justify="start", gap=2)


def create_column_info_table(stats: DataStats) -> Any:
    """创建列信息表格
    
    Args:
        stats: 数据统计信息
        
    Returns:
        Marimo 表格组件
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    rows = []
    for col in stats.columns:
        col_type = "数值" if col in stats.numeric_columns else (
            "日期" if col in stats.date_columns else "文本"
        )
        rows.append({
            "列名": col,
            "类型": col_type,
        })
    
    return mo.ui.table(
        pd.DataFrame(rows),
        selection=None,
        pagination=False,
        label="列信息",
    )


def create_error_display(errors: List[ValidationError]) -> Any:
    """创建错误信息展示
    
    Args:
        errors: 验证错误列表
        
    Returns:
        Marimo 展示组件
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    if not errors:
        return mo.callout(
            "✅ 数据验证通过",
            kind="success",
        )
    
    error_items = []
    for error in errors:
        msg = f"**{error.error_type}**: {error.message}"
        if error.details:
            msg += f"\n\n详情: {error.details}"
        if error.suggestion:
            msg += f"\n\n💡 建议: {error.suggestion}"
        error_items.append(mo.md(msg))
    
    return mo.callout(
        mo.vstack(error_items),
        kind="warn" if len(errors) < 3 else "danger",
        title=f"发现 {len(errors)} 个问题",
    )


# ============================================================================
# 完整数据加载器组件
# ============================================================================

@dataclass
class DataLoaderComponents:
    """数据加载器组件集合
    
    Attributes:
        load_method_tabs: 加载方式选项卡
        file_upload: 文件上传组件
        path_input: 路径输入组件
        sample_dropdown: 示例数据下拉框
        load_button: 加载按钮
    """
    load_method_tabs: Any = None
    file_upload: Any = None
    path_input: Any = None
    sample_dropdown: Any = None
    load_button: Any = None


def create_data_loader_components() -> DataLoaderComponents:
    """创建数据加载器所有组件
    
    Returns:
        DataLoaderComponents 包含所有 UI 组件
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    return DataLoaderComponents(
        load_method_tabs=create_load_method_tabs(),
        file_upload=create_file_upload_ui(),
        path_input=create_path_input_ui(),
        sample_dropdown=create_sample_data_dropdown(),
        load_button=mo.ui.button(
            label="📥 加载数据",
            kind="success",
        ),
    )


def render_data_loader_ui(components: DataLoaderComponents) -> Any:
    """渲染数据加载器 UI
    
    Args:
        components: 数据加载器组件
        
    Returns:
        Marimo 渲染结果
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    # 根据选中的加载方式显示不同内容
    method = components.load_method_tabs.value
    
    if method == "upload":
        content = mo.vstack([
            mo.md("### 上传数据文件"),
            mo.md("支持 CSV 和 Parquet 格式"),
            components.file_upload,
        ])
    elif method == "path":
        content = mo.vstack([
            mo.md("### 输入文件路径"),
            mo.md("输入本地文件的完整路径或相对路径"),
            components.path_input,
            components.load_button,
        ])
    else:  # sample
        content = mo.vstack([
            mo.md("### 选择示例数据"),
            mo.md("使用内置的示例数据进行测试"),
            components.sample_dropdown,
            components.load_button,
        ])
    
    return mo.vstack([
        components.load_method_tabs,
        content,
    ])


def process_data_load(
    components: DataLoaderComponents,
) -> Optional[DataLoadResult]:
    """处理数据加载
    
    根据当前选择的加载方式和输入值加载数据。
    
    Args:
        components: 数据加载器组件
        
    Returns:
        DataLoadResult 或 None
    """
    method = components.load_method_tabs.value
    
    if method == "upload":
        # 文件上传
        file_info = components.file_upload.value
        if file_info:
            # file_info 是一个列表，取第一个文件
            if isinstance(file_info, list) and len(file_info) > 0:
                file_obj = file_info[0]
                return load_from_file_content(
                    file_obj.contents,
                    file_obj.name,
                )
    
    elif method == "path":
        # 路径输入
        path = components.path_input.value
        if path and path.strip():
            return load_data(path.strip())
    
    elif method == "sample":
        # 示例数据
        sample_key = components.sample_dropdown.value
        if sample_key:
            return load_sample_data(sample_key)
    
    return None


def render_load_result(
    result: Optional[DataLoadResult],
    show_preview: bool = True,
    preview_rows: int = 20,
) -> Any:
    """渲染加载结果
    
    Args:
        result: 数据加载结果
        show_preview: 是否显示预览
        preview_rows: 预览行数
        
    Returns:
        Marimo 渲染结果
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    if result is None:
        return mo.md("*请选择数据源并加载数据*")
    
    if not result.success:
        return mo.vstack([
            mo.callout(
                f"❌ {result.message}",
                kind="danger",
            ),
            create_error_display(result.errors) if result.errors else None,
        ])
    
    items = [
        mo.callout(
            f"✅ {result.message}",
            kind="success",
        ),
    ]
    
    # 统计信息
    if result.stats:
        items.append(mo.md("### 📊 数据统计"))
        items.append(create_stats_display(result.stats))
    
    # 数据预览
    if show_preview and result.data is not None:
        items.append(mo.md("### 📋 数据预览"))
        items.append(create_data_preview_table(result.data, preview_rows))
    
    # 警告信息
    if result.errors:
        items.append(mo.md("### ⚠️ 警告"))
        items.append(create_error_display(result.errors))
    
    return mo.vstack(items)



# ============================================================================
# 列映射完整组件
# ============================================================================

@dataclass
class ColumnMappingComponents:
    """列映射组件集合
    
    Attributes:
        date_dropdown: 日期列下拉框
        close_dropdown: 收盘价下拉框
        open_dropdown: 开盘价下拉框
        high_dropdown: 最高价下拉框
        low_dropdown: 最低价下拉框
        volume_dropdown: 成交量下拉框
        apply_button: 应用按钮
        auto_detect_button: 自动检测按钮
    """
    date_dropdown: Any = None
    close_dropdown: Any = None
    open_dropdown: Any = None
    high_dropdown: Any = None
    low_dropdown: Any = None
    volume_dropdown: Any = None
    apply_button: Any = None
    auto_detect_button: Any = None


def create_column_mapping_components(
    columns: List[str],
    auto_detect: bool = True,
) -> ColumnMappingComponents:
    """创建列映射组件集合
    
    Args:
        columns: 可用列名列表
        auto_detect: 是否自动检测列映射
        
    Returns:
        ColumnMappingComponents
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    # 尝试自动检测默认值
    defaults = {
        "date": "",
        "close": "",
        "open": "",
        "high": "",
        "low": "",
        "volume": "",
    }
    
    if auto_detect:
        col_lower_map = {c.lower(): c for c in columns}
        
        # 日期列
        for candidate in ["date", "datetime", "time", "timestamp", "日期"]:
            if candidate in col_lower_map:
                defaults["date"] = col_lower_map[candidate]
                break
        
        # 价格列
        for col_type, candidates in [
            ("close", ["close", "收盘价", "收盘"]),
            ("open", ["open", "开盘价", "开盘"]),
            ("high", ["high", "最高价", "最高"]),
            ("low", ["low", "最低价", "最低"]),
            ("volume", ["volume", "vol", "成交量"]),
        ]:
            for candidate in candidates:
                if candidate in col_lower_map:
                    defaults[col_type] = col_lower_map[candidate]
                    break
    
    # 创建下拉框选项
    def make_options(required: bool) -> Dict[str, str]:
        opts = {"": "-- 请选择 --" if required else "-- 不选择 --"}
        for col in columns:
            opts[col] = col
        return opts
    
    return ColumnMappingComponents(
        date_dropdown=mo.ui.dropdown(
            options=make_options(True),
            value=defaults["date"],
            label="日期列 *",
        ),
        close_dropdown=mo.ui.dropdown(
            options=make_options(True),
            value=defaults["close"],
            label="收盘价 *",
        ),
        open_dropdown=mo.ui.dropdown(
            options=make_options(False),
            value=defaults["open"],
            label="开盘价",
        ),
        high_dropdown=mo.ui.dropdown(
            options=make_options(False),
            value=defaults["high"],
            label="最高价",
        ),
        low_dropdown=mo.ui.dropdown(
            options=make_options(False),
            value=defaults["low"],
            label="最低价",
        ),
        volume_dropdown=mo.ui.dropdown(
            options=make_options(False),
            value=defaults["volume"],
            label="成交量",
        ),
        apply_button=mo.ui.button(
            label="✅ 应用映射",
            kind="success",
        ),
        auto_detect_button=mo.ui.button(
            label="🔍 自动检测",
            kind="neutral",
        ),
    )


def render_column_mapping_ui(components: ColumnMappingComponents) -> Any:
    """渲染列映射 UI
    
    Args:
        components: 列映射组件
        
    Returns:
        Marimo 渲染结果
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    return mo.vstack([
        mo.md("### 📋 列映射配置"),
        mo.md("请选择数据列与标准列名的对应关系。带 * 的为必选项。"),
        mo.hstack([
            mo.vstack([
                mo.md("**必选列**"),
                components.date_dropdown,
                components.close_dropdown,
            ]),
            mo.vstack([
                mo.md("**可选列**"),
                components.open_dropdown,
                components.high_dropdown,
            ]),
            mo.vstack([
                mo.md(""),
                components.low_dropdown,
                components.volume_dropdown,
            ]),
        ], justify="start", gap=2),
        mo.hstack([
            components.auto_detect_button,
            components.apply_button,
        ], justify="start", gap=1),
    ])


def get_mapping_from_components(
    components: ColumnMappingComponents,
) -> Tuple[Optional[ColumnMapping], List[str]]:
    """从组件获取列映射配置
    
    Args:
        components: 列映射组件
        
    Returns:
        (ColumnMapping 或 None, 错误消息列表)
    """
    errors = []
    
    date_col = components.date_dropdown.value
    close_col = components.close_dropdown.value
    
    if not date_col:
        errors.append("请选择日期列")
    if not close_col:
        errors.append("请选择收盘价列")
    
    if errors:
        return None, errors
    
    return ColumnMapping(
        date_column=date_col,
        close_column=close_col,
        open_column=components.open_dropdown.value or None,
        high_column=components.high_dropdown.value or None,
        low_column=components.low_dropdown.value or None,
        volume_column=components.volume_dropdown.value or None,
    ), []


def render_mapping_validation(
    mapping: Optional[ColumnMapping],
    errors: List[str],
) -> Any:
    """渲染映射验证结果
    
    Args:
        mapping: 列映射配置
        errors: 错误消息列表
        
    Returns:
        Marimo 渲染结果
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    if errors:
        return mo.callout(
            mo.vstack([mo.md(f"• {e}") for e in errors]),
            kind="danger",
            title="映射配置错误",
        )
    
    if mapping:
        mapping_info = [
            f"• 日期列: `{mapping.date_column}`",
            f"• 收盘价: `{mapping.close_column}`",
        ]
        if mapping.open_column:
            mapping_info.append(f"• 开盘价: `{mapping.open_column}`")
        if mapping.high_column:
            mapping_info.append(f"• 最高价: `{mapping.high_column}`")
        if mapping.low_column:
            mapping_info.append(f"• 最低价: `{mapping.low_column}`")
        if mapping.volume_column:
            mapping_info.append(f"• 成交量: `{mapping.volume_column}`")
        
        return mo.callout(
            mo.md("\n".join(mapping_info)),
            kind="success",
            title="✅ 映射配置有效",
        )
    
    return mo.md("*请配置列映射*")



# ============================================================================
# 增强的数据预览和统计展示
# ============================================================================

def create_numeric_stats_table(df: pd.DataFrame) -> Any:
    """创建数值列统计表格
    
    Args:
        df: 数据 DataFrame
        
    Returns:
        Marimo 表格组件
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    numeric_cols = df.select_dtypes(include=['number']).columns.tolist()
    
    if not numeric_cols:
        return mo.md("*没有数值列*")
    
    # 计算统计信息
    stats_data = []
    for col in numeric_cols:
        col_data = df[col].dropna()
        if len(col_data) == 0:
            continue
        
        stats_data.append({
            "列名": col,
            "最小值": f"{col_data.min():.4f}",
            "最大值": f"{col_data.max():.4f}",
            "均值": f"{col_data.mean():.4f}",
            "中位数": f"{col_data.median():.4f}",
            "标准差": f"{col_data.std():.4f}",
            "缺失数": int(df[col].isna().sum()),
        })
    
    if not stats_data:
        return mo.md("*没有有效的数值数据*")
    
    return mo.ui.table(
        pd.DataFrame(stats_data),
        selection=None,
        pagination=False,
        label="数值列统计",
    )


def create_data_quality_summary(df: pd.DataFrame) -> Any:
    """创建数据质量摘要
    
    Args:
        df: 数据 DataFrame
        
    Returns:
        Marimo 展示组件
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    total_cells = df.size
    missing_cells = df.isna().sum().sum()
    missing_pct = (missing_cells / total_cells * 100) if total_cells > 0 else 0
    
    # 检查重复行
    duplicate_rows = df.duplicated().sum()
    
    # 检查数据类型
    dtype_counts = df.dtypes.value_counts().to_dict()
    dtype_summary = ", ".join([f"{k}: {v}" for k, v in dtype_counts.items()])
    
    quality_items = []
    
    # 缺失值状态
    if missing_pct == 0:
        quality_items.append(mo.callout("✅ 无缺失值", kind="success"))
    elif missing_pct < 5:
        quality_items.append(mo.callout(
            f"⚠️ 缺失值: {missing_cells} ({missing_pct:.2f}%)",
            kind="warn"
        ))
    else:
        quality_items.append(mo.callout(
            f"❌ 缺失值较多: {missing_cells} ({missing_pct:.2f}%)",
            kind="danger"
        ))
    
    # 重复行状态
    if duplicate_rows == 0:
        quality_items.append(mo.callout("✅ 无重复行", kind="success"))
    else:
        quality_items.append(mo.callout(
            f"⚠️ 重复行: {duplicate_rows}",
            kind="warn"
        ))
    
    # 数据类型摘要
    quality_items.append(mo.callout(
        f"📊 数据类型: {dtype_summary}",
        kind="neutral"
    ))
    
    return mo.vstack(quality_items)


def create_full_data_preview(
    df: pd.DataFrame,
    stats: Optional[DataStats] = None,
    preview_rows: int = 20,
    show_numeric_stats: bool = True,
    show_quality_summary: bool = True,
) -> Any:
    """创建完整的数据预览展示
    
    Args:
        df: 数据 DataFrame
        stats: 数据统计信息（可选，会自动计算）
        preview_rows: 预览行数
        show_numeric_stats: 是否显示数值统计
        show_quality_summary: 是否显示质量摘要
        
    Returns:
        Marimo 展示组件
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    if stats is None:
        stats = compute_data_stats(df)
    
    sections = []
    
    # 基本统计
    sections.append(mo.md("### 📊 基本信息"))
    sections.append(create_stats_display(stats))
    
    # 数据质量
    if show_quality_summary:
        sections.append(mo.md("### 🔍 数据质量"))
        sections.append(create_data_quality_summary(df))
    
    # 数值统计
    if show_numeric_stats:
        sections.append(mo.md("### 📈 数值统计"))
        sections.append(create_numeric_stats_table(df))
    
    # 数据预览
    sections.append(mo.md("### 📋 数据预览"))
    sections.append(create_data_preview_table(df, preview_rows))
    
    # 列信息
    sections.append(mo.md("### 📝 列信息"))
    sections.append(create_column_info_table(stats))
    
    return mo.vstack(sections)


@dataclass
class DataPreviewConfig:
    """数据预览配置
    
    Attributes:
        preview_rows: 预览行数
        show_numeric_stats: 是否显示数值统计
        show_quality_summary: 是否显示质量摘要
        show_column_info: 是否显示列信息
    """
    preview_rows: int = 20
    show_numeric_stats: bool = True
    show_quality_summary: bool = True
    show_column_info: bool = True


def create_preview_config_form() -> Dict[str, Any]:
    """创建预览配置表单
    
    Returns:
        配置表单组件字典
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    return {
        "preview_rows": mo.ui.slider(
            start=5,
            stop=100,
            step=5,
            value=20,
            label="预览行数",
        ),
        "show_numeric_stats": mo.ui.checkbox(
            value=True,
            label="显示数值统计",
        ),
        "show_quality_summary": mo.ui.checkbox(
            value=True,
            label="显示质量摘要",
        ),
        "show_column_info": mo.ui.checkbox(
            value=True,
            label="显示列信息",
        ),
    }


def get_preview_config_from_form(form: Dict[str, Any]) -> DataPreviewConfig:
    """从表单获取预览配置
    
    Args:
        form: 表单组件字典
        
    Returns:
        DataPreviewConfig
    """
    return DataPreviewConfig(
        preview_rows=form["preview_rows"].value,
        show_numeric_stats=form["show_numeric_stats"].value,
        show_quality_summary=form["show_quality_summary"].value,
        show_column_info=form["show_column_info"].value,
    )


# ============================================================================
# 完整数据加载页面组件
# ============================================================================

@dataclass
class DataLoadPageComponents:
    """数据加载页面完整组件集合
    
    Attributes:
        loader: 数据加载器组件
        mapping: 列映射组件（加载后创建）
        preview_config: 预览配置表单
    """
    loader: DataLoaderComponents
    mapping: Optional[ColumnMappingComponents] = None
    preview_config: Optional[Dict[str, Any]] = None


def create_data_load_page_components() -> DataLoadPageComponents:
    """创建数据加载页面所有组件
    
    Returns:
        DataLoadPageComponents
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    return DataLoadPageComponents(
        loader=create_data_loader_components(),
        mapping=None,  # 数据加载后创建
        preview_config=create_preview_config_form(),
    )


def render_data_load_page(
    components: DataLoadPageComponents,
    load_result: Optional[DataLoadResult] = None,
) -> Any:
    """渲染完整的数据加载页面
    
    Args:
        components: 页面组件
        load_result: 数据加载结果
        
    Returns:
        Marimo 渲染结果
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    sections = []
    
    # 数据加载区域
    sections.append(mo.md("## 📁 数据加载"))
    sections.append(render_data_loader_ui(components.loader))
    
    # 如果有加载结果
    if load_result:
        if load_result.success and load_result.data is not None:
            # 列映射区域
            if components.mapping:
                sections.append(mo.md("---"))
                sections.append(render_column_mapping_ui(components.mapping))
            
            # 预览配置
            sections.append(mo.md("---"))
            sections.append(mo.md("## ⚙️ 预览设置"))
            if components.preview_config:
                sections.append(mo.hstack([
                    components.preview_config["preview_rows"],
                    components.preview_config["show_numeric_stats"],
                    components.preview_config["show_quality_summary"],
                    components.preview_config["show_column_info"],
                ], justify="start", gap=2))
            
            # 数据预览
            sections.append(mo.md("---"))
            config = get_preview_config_from_form(components.preview_config) if components.preview_config else DataPreviewConfig()
            sections.append(create_full_data_preview(
                load_result.data,
                load_result.stats,
                preview_rows=config.preview_rows,
                show_numeric_stats=config.show_numeric_stats,
                show_quality_summary=config.show_quality_summary,
            ))
        else:
            # 显示错误
            sections.append(mo.md("---"))
            sections.append(render_load_result(load_result, show_preview=False))
    
    return mo.vstack(sections)
