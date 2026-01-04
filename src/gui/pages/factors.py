"""
Factors Page Module

Marimo 因子管理页面，提供：
- 因子列表 UI（筛选、搜索、表格展示）
- 因子详情 UI（属性、回测历史）
- 因子 CRUD UI（创建、编辑、删除）
- 分类管理 UI（分类树、CRUD）
- 批量操作 UI（多选、批量删除、批量移动）
- 导入导出 UI（文件上传、下载）
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Tuple

import pandas as pd

try:
    import marimo as mo
    HAS_MARIMO = True
except ImportError:
    HAS_MARIMO = False
    mo = None

from gui.services.factor_service import (
    BacktestRecordInfo,
    CategoryInfo,
    FactorInfo,
    FactorService,
)
from gui.components.charts import (
    ChartConfig,
    create_distribution_chart,
    create_empty_chart,
    create_trend_chart,
)
from gui.components.result_table import (
    ColumnFormat,
    TableConfig,
    dataframe_to_display_df,
    filter_by_range,
    sort_by_column,
    create_comparison_table,
)


# ============================================================================
# 因子页面状态
# ============================================================================

@dataclass
class FactorPageState:
    """因子管理页面状态
    
    Attributes:
        factors: 因子列表
        categories: 分类列表
        selected_factor_id: 选中的因子ID
        selected_factor: 选中的因子详情
        selected_category_id: 选中的分类ID
        backtest_history: 当前因子的回测历史
        selected_record_ids: 选中的回测记录ID列表（用于对比）
        selected_factor_ids: 选中的因子ID列表（用于批量操作）
        filter_category_id: 筛选分类ID
        filter_status: 筛选状态
        search_keyword: 搜索关键词
        sort_column: 排序列
        sort_ascending: 是否升序
        is_loading: 是否正在加载
        error_message: 错误消息
        success_message: 成功消息
    """
    factors: List[FactorInfo] = field(default_factory=list)
    categories: List[CategoryInfo] = field(default_factory=list)
    selected_factor_id: Optional[str] = None
    selected_factor: Optional[FactorInfo] = None
    selected_category_id: Optional[str] = None
    backtest_history: List[BacktestRecordInfo] = field(default_factory=list)
    selected_record_ids: List[str] = field(default_factory=list)
    selected_factor_ids: List[str] = field(default_factory=list)
    filter_category_id: Optional[str] = None
    filter_status: Optional[str] = None
    search_keyword: str = ""
    sort_column: str = "updated_at"
    sort_ascending: bool = False
    is_loading: bool = False
    error_message: str = ""
    success_message: str = ""


# ============================================================================
# 因子列表 UI 组件 (Task 18.1)
# ============================================================================

@dataclass
class FactorListComponents:
    """因子列表组件集合
    
    Attributes:
        category_filter: 分类筛选下拉框
        status_filter: 状态筛选下拉框
        search_input: 搜索输入框
        search_button: 搜索按钮
        refresh_button: 刷新按钮
        factor_table: 因子表格
        select_all_checkbox: 全选复选框
    """
    category_filter: Any = None
    status_filter: Any = None
    search_input: Any = None
    search_button: Any = None
    refresh_button: Any = None
    factor_table: Any = None
    select_all_checkbox: Any = None


def create_category_filter(categories: List[CategoryInfo]) -> Any:
    """创建分类筛选下拉框
    
    Args:
        categories: 分类列表
        
    Returns:
        mo.ui.dropdown 组件
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    options = {"": "全部分类"}
    
    def add_category_options(cats: List[CategoryInfo], prefix: str = ""):
        for cat in cats:
            display_name = f"{prefix}{cat.name} ({cat.factor_count})"
            options[cat.id] = display_name
            if cat.children:
                add_category_options(cat.children, prefix + "  ")
    
    add_category_options(categories)
    
    return mo.ui.dropdown(
        options=options,
        value="",
        label="分类筛选",
    )


def create_status_filter() -> Any:
    """创建状态筛选下拉框
    
    Returns:
        mo.ui.dropdown 组件
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    return mo.ui.dropdown(
        options={
            "": "全部状态",
            "draft": "草稿",
            "active": "活跃",
            "deprecated": "已废弃",
            "archived": "已归档",
        },
        value="",
        label="状态筛选",
    )


def create_search_input() -> Any:
    """创建搜索输入框
    
    Returns:
        mo.ui.text 组件
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    return mo.ui.text(
        value="",
        placeholder="输入关键词搜索因子...",
        label="搜索",
        full_width=True,
    )


def create_factor_list_components(
    categories: List[CategoryInfo],
) -> FactorListComponents:
    """创建因子列表组件集合
    
    Args:
        categories: 分类列表
        
    Returns:
        FactorListComponents 组件集合
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    return FactorListComponents(
        category_filter=create_category_filter(categories),
        status_filter=create_status_filter(),
        search_input=create_search_input(),
        search_button=mo.ui.button(label="🔍 搜索", kind="neutral"),
        refresh_button=mo.ui.button(label="🔄 刷新", kind="neutral"),
        select_all_checkbox=mo.ui.checkbox(value=False, label="全选"),
    )


def get_filter_values(components: FactorListComponents) -> Dict[str, Any]:
    """从组件获取筛选条件
    
    Args:
        components: 因子列表组件
        
    Returns:
        筛选条件字典
    """
    return {
        "category_id": components.category_filter.value if components.category_filter.value else None,
        "status": components.status_filter.value if components.status_filter.value else None,
        "search": components.search_input.value if components.search_input.value else None,
    }


def factors_to_dataframe(factors: List[FactorInfo]) -> pd.DataFrame:
    """将因子列表转换为 DataFrame
    
    Args:
        factors: 因子列表
        
    Returns:
        DataFrame
    """
    if not factors:
        return pd.DataFrame(columns=[
            "id", "name", "description", "category_name", "status",
            "backtest_count", "latest_return", "latest_sharpe",
            "created_at", "updated_at"
        ])
    
    rows = []
    for f in factors:
        latest_return = None
        latest_sharpe = None
        if f.latest_backtest:
            latest_return = f.latest_backtest.get("total_return")
            latest_sharpe = f.latest_backtest.get("sharpe_ratio")
        
        rows.append({
            "id": f.id,
            "name": f.name,
            "description": f.description[:50] + "..." if len(f.description) > 50 else f.description,
            "category_name": f.category_name or "未分类",
            "status": f.status,
            "backtest_count": f.backtest_count,
            "latest_return": latest_return,
            "latest_sharpe": latest_sharpe,
            "created_at": f.created_at.strftime("%Y-%m-%d %H:%M") if f.created_at else "",
            "updated_at": f.updated_at.strftime("%Y-%m-%d %H:%M") if f.updated_at else "",
        })
    
    return pd.DataFrame(rows)


def get_factor_table_config() -> TableConfig:
    """获取因子表格配置
    
    Returns:
        TableConfig
    """
    return TableConfig(
        columns=["name", "category_name", "status", "backtest_count", 
                 "latest_return", "latest_sharpe", "updated_at"],
        column_formats={
            "name": ColumnFormat(name="name", display_name="因子名称", format_type="text"),
            "category_name": ColumnFormat(name="category_name", display_name="分类", format_type="text"),
            "status": ColumnFormat(name="status", display_name="状态", format_type="text"),
            "backtest_count": ColumnFormat(name="backtest_count", display_name="回测次数", format_type="number", decimals=0),
            "latest_return": ColumnFormat(name="latest_return", display_name="最新收益", format_type="percent", decimals=2),
            "latest_sharpe": ColumnFormat(name="latest_sharpe", display_name="最新夏普", format_type="number", decimals=2),
            "updated_at": ColumnFormat(name="updated_at", display_name="更新时间", format_type="text"),
        },
        sortable=True,
        filterable=True,
        selectable=True,
        page_size=20,
    )


def format_status_display(status: str) -> str:
    """格式化状态显示
    
    Args:
        status: 状态值
        
    Returns:
        格式化后的状态显示
    """
    status_map = {
        "draft": "📝 草稿",
        "active": "✅ 活跃",
        "deprecated": "⚠️ 已废弃",
        "archived": "📦 已归档",
    }
    return status_map.get(status, status)


def render_factor_list_filters(components: FactorListComponents) -> Any:
    """渲染因子列表筛选区域
    
    Args:
        components: 因子列表组件
        
    Returns:
        Marimo HTML
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    return mo.hstack([
        mo.vstack([
            components.category_filter,
        ], align="start"),
        mo.vstack([
            components.status_filter,
        ], align="start"),
        mo.vstack([
            components.search_input,
        ], align="start", gap=0),
        mo.vstack([
            mo.md(""),  # 占位
            mo.hstack([
                components.search_button,
                components.refresh_button,
            ], gap=1),
        ], align="end"),
    ], justify="space-between", gap=2)


def render_factor_table(
    factors: List[FactorInfo],
    selected_ids: List[str],
    on_select: Optional[Callable[[List[str]], None]] = None,
) -> Any:
    """渲染因子表格
    
    Args:
        factors: 因子列表
        selected_ids: 已选中的因子ID列表
        on_select: 选择回调
        
    Returns:
        Marimo HTML
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    if not factors:
        return mo.callout(
            mo.md("暂无因子数据，请先创建因子或调整筛选条件。"),
            kind="info",
        )
    
    # 转换为 DataFrame
    df = factors_to_dataframe(factors)
    
    # 格式化状态列
    df["status"] = df["status"].apply(format_status_display)
    
    # 格式化收益率
    df["latest_return"] = df["latest_return"].apply(
        lambda x: f"{x*100:.2f}%" if pd.notna(x) else "-"
    )
    
    # 格式化夏普比率
    df["latest_sharpe"] = df["latest_sharpe"].apply(
        lambda x: f"{x:.2f}" if pd.notna(x) else "-"
    )
    
    # 重命名列
    display_df = df[["name", "category_name", "status", "backtest_count", 
                     "latest_return", "latest_sharpe", "updated_at"]].copy()
    display_df.columns = ["因子名称", "分类", "状态", "回测次数", 
                          "最新收益", "最新夏普", "更新时间"]
    
    # 创建表格
    return mo.ui.table(
        display_df,
        selection="multi",
        page_size=20,
        label="因子列表",
    )


def render_factor_list_ui(
    components: FactorListComponents,
    factors: List[FactorInfo],
    selected_ids: List[str],
) -> Any:
    """渲染完整的因子列表 UI
    
    Args:
        components: 因子列表组件
        factors: 因子列表
        selected_ids: 已选中的因子ID列表
        
    Returns:
        Marimo HTML
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    return mo.vstack([
        mo.md("## 📊 因子列表"),
        render_factor_list_filters(components),
        mo.md("---"),
        render_factor_table(factors, selected_ids),
    ], gap=2)



# ============================================================================
# 因子详情 UI 组件 (Task 18.2)
# ============================================================================

@dataclass
class FactorDetailComponents:
    """因子详情组件集合
    
    Attributes:
        edit_button: 编辑按钮
        delete_button: 删除按钮
        run_backtest_button: 运行回测按钮
        export_history_button: 导出历史按钮
        history_filter_start: 历史筛选开始日期
        history_filter_end: 历史筛选结束日期
        history_sort_dropdown: 历史排序下拉框
        compare_button: 对比按钮
    """
    edit_button: Any = None
    delete_button: Any = None
    run_backtest_button: Any = None
    export_history_button: Any = None
    history_filter_start: Any = None
    history_filter_end: Any = None
    history_sort_dropdown: Any = None
    compare_button: Any = None


def create_factor_detail_components() -> FactorDetailComponents:
    """创建因子详情组件集合
    
    Returns:
        FactorDetailComponents 组件集合
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    return FactorDetailComponents(
        edit_button=mo.ui.button(label="✏️ 编辑", kind="neutral"),
        delete_button=mo.ui.button(label="🗑️ 删除", kind="danger"),
        run_backtest_button=mo.ui.button(label="▶️ 运行回测", kind="success"),
        export_history_button=mo.ui.button(label="📥 导出历史", kind="neutral"),
        history_sort_dropdown=mo.ui.dropdown(
            options={
                "timestamp_desc": "时间倒序",
                "timestamp_asc": "时间正序",
                "sharpe_desc": "夏普比率降序",
                "sharpe_asc": "夏普比率升序",
                "return_desc": "收益率降序",
                "return_asc": "收益率升序",
            },
            value="timestamp_desc",
            label="排序方式",
        ),
        compare_button=mo.ui.button(label="📊 对比选中", kind="neutral"),
    )


def render_factor_attributes(factor: FactorInfo) -> Any:
    """渲染因子属性信息
    
    Args:
        factor: 因子信息
        
    Returns:
        Marimo HTML
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    # 基本信息
    basic_info = mo.vstack([
        mo.md(f"**名称**: {factor.name}"),
        mo.md(f"**描述**: {factor.description or '无'}"),
        mo.md(f"**分类**: {factor.category_name or '未分类'}"),
        mo.md(f"**状态**: {format_status_display(factor.status)}"),
        mo.md(f"**创建时间**: {factor.created_at.strftime('%Y-%m-%d %H:%M') if factor.created_at else '-'}"),
        mo.md(f"**更新时间**: {factor.updated_at.strftime('%Y-%m-%d %H:%M') if factor.updated_at else '-'}"),
    ], gap=1)
    
    # 公式信息
    formula_info = None
    if factor.formula:
        formula_info = mo.vstack([
            mo.md("**计算公式**:"),
            mo.md(f"```\n{factor.formula}\n```"),
        ], gap=1)
    
    # 参数信息
    params_info = None
    if factor.parameters:
        params_md = "\n".join([f"- **{k}**: {v}" for k, v in factor.parameters.items()])
        params_info = mo.vstack([
            mo.md("**参数配置**:"),
            mo.md(params_md),
        ], gap=1)
    
    # 最新回测指标
    metrics_info = None
    if factor.latest_backtest:
        metrics = factor.latest_backtest
        metrics_info = mo.hstack([
            mo.stat(
                value=f"{metrics.get('total_return', 0)*100:.2f}%",
                label="总收益率",
            ),
            mo.stat(
                value=f"{metrics.get('sharpe_ratio', 0):.2f}",
                label="夏普比率",
            ),
            mo.stat(
                value=f"{metrics.get('max_drawdown', 0)*100:.2f}%",
                label="最大回撤",
            ),
            mo.stat(
                value=str(factor.backtest_count),
                label="回测次数",
            ),
        ], gap=2)
    
    # 组合所有信息
    sections = [basic_info]
    if formula_info:
        sections.append(formula_info)
    if params_info:
        sections.append(params_info)
    if metrics_info:
        sections.append(mo.md("---"))
        sections.append(mo.md("**最新回测指标**:"))
        sections.append(metrics_info)
    
    return mo.vstack(sections, gap=2)


def backtest_history_to_dataframe(records: List[BacktestRecordInfo]) -> pd.DataFrame:
    """将回测历史转换为 DataFrame
    
    Args:
        records: 回测记录列表
        
    Returns:
        DataFrame
    """
    if not records:
        return pd.DataFrame(columns=[
            "id", "timestamp", "total_return", "sharpe_ratio", 
            "max_drawdown", "win_rate", "trade_count",
            "rank_ic_mean", "rank_ic_ir", "notes"
        ])
    
    rows = []
    for r in records:
        rows.append({
            "id": r.id,
            "timestamp": r.timestamp.strftime("%Y-%m-%d %H:%M") if r.timestamp else "",
            "total_return": r.total_return,
            "sharpe_ratio": r.sharpe_ratio,
            "max_drawdown": r.max_drawdown,
            "win_rate": r.win_rate,
            "trade_count": r.trade_count,
            "rank_ic_mean": r.rank_ic_mean,
            "rank_ic_ir": r.rank_ic_ir,
            "notes": r.notes[:30] + "..." if r.notes and len(r.notes) > 30 else (r.notes or ""),
        })
    
    return pd.DataFrame(rows)


def sort_backtest_history(
    records: List[BacktestRecordInfo],
    sort_key: str,
) -> List[BacktestRecordInfo]:
    """排序回测历史
    
    Args:
        records: 回测记录列表
        sort_key: 排序键
        
    Returns:
        排序后的列表
    """
    if not records:
        return records
    
    sort_map = {
        "timestamp_desc": ("timestamp", True),
        "timestamp_asc": ("timestamp", False),
        "sharpe_desc": ("sharpe_ratio", True),
        "sharpe_asc": ("sharpe_ratio", False),
        "return_desc": ("total_return", True),
        "return_asc": ("total_return", False),
    }
    
    attr, reverse = sort_map.get(sort_key, ("timestamp", True))
    
    return sorted(
        records,
        key=lambda r: getattr(r, attr) or (datetime.min if attr == "timestamp" else 0),
        reverse=reverse,
    )


def render_backtest_history_table(
    records: List[BacktestRecordInfo],
    selected_ids: List[str],
) -> Any:
    """渲染回测历史表格
    
    Args:
        records: 回测记录列表
        selected_ids: 已选中的记录ID列表
        
    Returns:
        Marimo HTML
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    if not records:
        return mo.callout(
            mo.md("暂无回测历史记录。"),
            kind="info",
        )
    
    # 转换为 DataFrame
    df = backtest_history_to_dataframe(records)
    
    # 格式化数值列
    df["total_return"] = df["total_return"].apply(lambda x: f"{x*100:.2f}%")
    df["sharpe_ratio"] = df["sharpe_ratio"].apply(lambda x: f"{x:.2f}")
    df["max_drawdown"] = df["max_drawdown"].apply(lambda x: f"{x*100:.2f}%")
    df["win_rate"] = df["win_rate"].apply(lambda x: f"{x*100:.1f}%")
    df["rank_ic_mean"] = df["rank_ic_mean"].apply(
        lambda x: f"{x:.4f}" if pd.notna(x) else "-"
    )
    df["rank_ic_ir"] = df["rank_ic_ir"].apply(
        lambda x: f"{x:.2f}" if pd.notna(x) else "-"
    )
    
    # 选择显示列并重命名
    display_df = df[["timestamp", "total_return", "sharpe_ratio", "max_drawdown",
                     "win_rate", "trade_count", "rank_ic_mean", "notes"]].copy()
    display_df.columns = ["时间", "收益率", "夏普比率", "最大回撤",
                          "胜率", "交易次数", "RankIC均值", "备注"]
    
    return mo.ui.table(
        display_df,
        selection="multi",
        page_size=10,
        label="回测历史",
    )


def render_backtest_trend_chart(records: List[BacktestRecordInfo]) -> Any:
    """渲染回测指标趋势图
    
    Args:
        records: 回测记录列表
        
    Returns:
        Plotly Figure 或 Marimo HTML
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    if not records or len(records) < 2:
        return mo.callout(
            mo.md("需要至少2条回测记录才能显示趋势图。"),
            kind="info",
        )
    
    # 按时间排序
    sorted_records = sorted(records, key=lambda r: r.timestamp or datetime.min)
    
    # 准备数据
    timestamps = [r.timestamp for r in sorted_records]
    sharpe_values = [r.sharpe_ratio for r in sorted_records]
    return_values = [r.total_return * 100 for r in sorted_records]  # 转为百分比
    
    # 创建趋势图
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots
    
    fig = make_subplots(
        rows=2, cols=1,
        subplot_titles=("夏普比率趋势", "收益率趋势 (%)"),
        vertical_spacing=0.15,
    )
    
    # 夏普比率趋势
    fig.add_trace(
        go.Scatter(
            x=timestamps,
            y=sharpe_values,
            mode="lines+markers",
            name="夏普比率",
            line=dict(color="#1f77b4"),
        ),
        row=1, col=1,
    )
    
    # 收益率趋势
    fig.add_trace(
        go.Scatter(
            x=timestamps,
            y=return_values,
            mode="lines+markers",
            name="收益率",
            line=dict(color="#2ca02c"),
        ),
        row=2, col=1,
    )
    
    fig.update_layout(
        height=400,
        showlegend=False,
        template="plotly_white",
    )
    
    return fig


def render_backtest_comparison(
    records: List[BacktestRecordInfo],
    record_ids: List[str],
) -> Any:
    """渲染回测记录对比表格
    
    Args:
        records: 所有回测记录
        record_ids: 要对比的记录ID列表
        
    Returns:
        Marimo HTML
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    if len(record_ids) < 2:
        return mo.callout(
            mo.md("请选择至少2条记录进行对比。"),
            kind="info",
        )
    
    # 获取选中的记录
    selected_records = [r for r in records if r.id in record_ids]
    
    if len(selected_records) < 2:
        return mo.callout(
            mo.md("未找到足够的记录进行对比。"),
            kind="warning",
        )
    
    # 构建对比数据
    metrics = [
        ("时间", lambda r: r.timestamp.strftime("%Y-%m-%d %H:%M") if r.timestamp else "-"),
        ("总收益率", lambda r: f"{r.total_return*100:.2f}%"),
        ("夏普比率", lambda r: f"{r.sharpe_ratio:.2f}"),
        ("最大回撤", lambda r: f"{r.max_drawdown*100:.2f}%"),
        ("胜率", lambda r: f"{r.win_rate*100:.1f}%"),
        ("交易次数", lambda r: str(r.trade_count)),
        ("RankIC均值", lambda r: f"{r.rank_ic_mean:.4f}" if r.rank_ic_mean else "-"),
        ("RankIC IR", lambda r: f"{r.rank_ic_ir:.2f}" if r.rank_ic_ir else "-"),
    ]
    
    # 构建表格数据
    rows = []
    for metric_name, getter in metrics:
        row = {"指标": metric_name}
        for i, record in enumerate(selected_records[:4]):  # 最多对比4条
            row[f"记录{i+1}"] = getter(record)
        rows.append(row)
    
    df = pd.DataFrame(rows)
    
    return mo.ui.table(df, selection=None, label="回测对比")


def render_factor_detail_ui(
    factor: Optional[FactorInfo],
    components: FactorDetailComponents,
    backtest_history: List[BacktestRecordInfo],
    selected_record_ids: List[str],
) -> Any:
    """渲染完整的因子详情 UI
    
    Args:
        factor: 因子信息
        components: 因子详情组件
        backtest_history: 回测历史
        selected_record_ids: 选中的记录ID列表
        
    Returns:
        Marimo HTML
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    if factor is None:
        return mo.callout(
            mo.md("请从左侧列表选择一个因子查看详情。"),
            kind="info",
        )
    
    # 操作按钮
    action_buttons = mo.hstack([
        components.edit_button,
        components.delete_button,
        components.run_backtest_button,
    ], gap=1)
    
    # 因子属性
    attributes_section = mo.vstack([
        mo.md(f"## 📋 {factor.name}"),
        action_buttons,
        mo.md("---"),
        render_factor_attributes(factor),
    ], gap=2)
    
    # 回测历史
    history_controls = mo.hstack([
        components.history_sort_dropdown,
        components.compare_button,
        components.export_history_button,
    ], gap=1)
    
    history_section = mo.vstack([
        mo.md("## 📈 回测历史"),
        history_controls,
        render_backtest_history_table(backtest_history, selected_record_ids),
    ], gap=2)
    
    # 趋势图
    trend_section = mo.vstack([
        mo.md("### 指标趋势"),
        render_backtest_trend_chart(backtest_history),
    ], gap=1)
    
    # 对比表格（如果有选中记录）
    comparison_section = None
    if len(selected_record_ids) >= 2:
        comparison_section = mo.vstack([
            mo.md("### 记录对比"),
            render_backtest_comparison(backtest_history, selected_record_ids),
        ], gap=1)
    
    # 组合所有部分
    sections = [
        attributes_section,
        mo.md("---"),
        history_section,
        trend_section,
    ]
    
    if comparison_section:
        sections.append(comparison_section)
    
    return mo.vstack(sections, gap=3)



# ============================================================================
# 因子 CRUD UI 组件 (Task 18.3)
# ============================================================================

@dataclass
class FactorFormComponents:
    """因子表单组件集合
    
    Attributes:
        name_input: 名称输入
        description_input: 描述输入
        category_dropdown: 分类选择
        formula_input: 公式输入
        status_dropdown: 状态选择
        params_input: 参数输入（JSON格式）
        save_button: 保存按钮
        cancel_button: 取消按钮
    """
    name_input: Any = None
    description_input: Any = None
    category_dropdown: Any = None
    formula_input: Any = None
    status_dropdown: Any = None
    params_input: Any = None
    save_button: Any = None
    cancel_button: Any = None


def create_factor_form_components(
    categories: List[CategoryInfo],
    factor: Optional[FactorInfo] = None,
) -> FactorFormComponents:
    """创建因子表单组件
    
    Args:
        categories: 分类列表
        factor: 要编辑的因子（None 表示创建新因子）
        
    Returns:
        FactorFormComponents 组件集合
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    # 构建分类选项
    category_options = {"": "未分类"}
    
    def add_category_options(cats: List[CategoryInfo], prefix: str = ""):
        for cat in cats:
            category_options[cat.id] = f"{prefix}{cat.name}"
            if cat.children:
                add_category_options(cat.children, prefix + "  ")
    
    add_category_options(categories)
    
    # 默认值
    default_name = factor.name if factor else ""
    default_desc = factor.description if factor else ""
    default_category = factor.category_id if factor and factor.category_id else ""
    default_formula = factor.formula if factor and factor.formula else ""
    default_status = factor.status if factor else "draft"
    default_params = ""
    if factor and factor.parameters:
        import json
        default_params = json.dumps(factor.parameters, indent=2, ensure_ascii=False)
    
    return FactorFormComponents(
        name_input=mo.ui.text(
            value=default_name,
            placeholder="输入因子名称",
            label="因子名称 *",
            full_width=True,
        ),
        description_input=mo.ui.text_area(
            value=default_desc,
            placeholder="输入因子描述",
            label="描述",
            full_width=True,
            rows=3,
        ),
        category_dropdown=mo.ui.dropdown(
            options=category_options,
            value=default_category,
            label="所属分类",
        ),
        formula_input=mo.ui.text_area(
            value=default_formula,
            placeholder="输入因子计算公式（可选）",
            label="计算公式",
            full_width=True,
            rows=4,
        ),
        status_dropdown=mo.ui.dropdown(
            options={
                "draft": "草稿",
                "active": "活跃",
                "deprecated": "已废弃",
                "archived": "已归档",
            },
            value=default_status,
            label="状态",
        ),
        params_input=mo.ui.text_area(
            value=default_params,
            placeholder='输入参数配置（JSON格式），例如:\n{"period": 20, "threshold": 0.5}',
            label="参数配置 (JSON)",
            full_width=True,
            rows=4,
        ),
        save_button=mo.ui.button(
            label="💾 保存" if factor else "➕ 创建",
            kind="success",
        ),
        cancel_button=mo.ui.button(label="取消", kind="neutral"),
    )


def get_factor_form_data(components: FactorFormComponents) -> Dict[str, Any]:
    """从表单组件获取因子数据
    
    Args:
        components: 因子表单组件
        
    Returns:
        因子数据字典
    """
    import json
    
    # 解析参数 JSON
    parameters = {}
    params_text = components.params_input.value.strip()
    if params_text:
        try:
            parameters = json.loads(params_text)
        except json.JSONDecodeError:
            pass  # 忽略无效 JSON
    
    return {
        "name": components.name_input.value.strip(),
        "description": components.description_input.value.strip(),
        "category_id": components.category_dropdown.value if components.category_dropdown.value else None,
        "formula": components.formula_input.value.strip() if components.formula_input.value else None,
        "status": components.status_dropdown.value,
        "parameters": parameters,
    }


def validate_factor_form(data: Dict[str, Any]) -> Tuple[bool, str]:
    """验证因子表单数据
    
    Args:
        data: 因子数据字典
        
    Returns:
        (是否有效, 错误消息)
    """
    if not data.get("name"):
        return False, "因子名称不能为空"
    
    if len(data["name"]) > 100:
        return False, "因子名称不能超过100个字符"
    
    return True, ""


def render_factor_form_ui(
    components: FactorFormComponents,
    is_edit: bool = False,
    error_message: str = "",
) -> Any:
    """渲染因子表单 UI
    
    Args:
        components: 因子表单组件
        is_edit: 是否为编辑模式
        error_message: 错误消息
        
    Returns:
        Marimo HTML
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    title = "编辑因子" if is_edit else "创建因子"
    
    # 错误提示
    error_callout = None
    if error_message:
        error_callout = mo.callout(mo.md(error_message), kind="danger")
    
    # 表单内容
    form_content = mo.vstack([
        components.name_input,
        components.description_input,
        mo.hstack([
            components.category_dropdown,
            components.status_dropdown,
        ], gap=2),
        components.formula_input,
        components.params_input,
    ], gap=2)
    
    # 按钮
    buttons = mo.hstack([
        components.save_button,
        components.cancel_button,
    ], gap=1)
    
    sections = [mo.md(f"## {title}")]
    if error_callout:
        sections.append(error_callout)
    sections.extend([form_content, mo.md("---"), buttons])
    
    return mo.vstack(sections, gap=2)


@dataclass
class DeleteConfirmComponents:
    """删除确认组件集合
    
    Attributes:
        confirm_button: 确认删除按钮
        cancel_button: 取消按钮
    """
    confirm_button: Any = None
    cancel_button: Any = None


def create_delete_confirm_components() -> DeleteConfirmComponents:
    """创建删除确认组件
    
    Returns:
        DeleteConfirmComponents 组件集合
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    return DeleteConfirmComponents(
        confirm_button=mo.ui.button(label="⚠️ 确认删除", kind="danger"),
        cancel_button=mo.ui.button(label="取消", kind="neutral"),
    )


def render_delete_confirm_ui(
    factor: FactorInfo,
    components: DeleteConfirmComponents,
) -> Any:
    """渲染删除确认 UI
    
    Args:
        factor: 要删除的因子
        components: 删除确认组件
        
    Returns:
        Marimo HTML
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    return mo.vstack([
        mo.callout(
            mo.vstack([
                mo.md(f'**确定要删除因子 "{factor.name}" 吗？**'),
                mo.md("此操作将同时删除该因子的所有回测记录，且无法撤销。"),
            ]),
            kind="danger",
        ),
        mo.hstack([
            components.confirm_button,
            components.cancel_button,
        ], gap=1),
    ], gap=2)



# ============================================================================
# 分类管理 UI 组件 (Task 18.4)
# ============================================================================

@dataclass
class CategoryManageComponents:
    """分类管理组件集合
    
    Attributes:
        add_button: 添加分类按钮
        edit_button: 编辑分类按钮
        delete_button: 删除分类按钮
        name_input: 名称输入
        description_input: 描述输入
        parent_dropdown: 父分类选择
        save_button: 保存按钮
        cancel_button: 取消按钮
    """
    add_button: Any = None
    edit_button: Any = None
    delete_button: Any = None
    name_input: Any = None
    description_input: Any = None
    parent_dropdown: Any = None
    save_button: Any = None
    cancel_button: Any = None


def create_category_manage_components(
    categories: List[CategoryInfo],
    editing_category: Optional[CategoryInfo] = None,
) -> CategoryManageComponents:
    """创建分类管理组件
    
    Args:
        categories: 分类列表
        editing_category: 正在编辑的分类
        
    Returns:
        CategoryManageComponents 组件集合
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    # 构建父分类选项（排除自身及其子分类）
    parent_options = {"": "顶级分类"}
    
    def add_parent_options(cats: List[CategoryInfo], prefix: str = "", exclude_id: Optional[str] = None):
        for cat in cats:
            if exclude_id and cat.id == exclude_id:
                continue
            parent_options[cat.id] = f"{prefix}{cat.name}"
            if cat.children:
                add_parent_options(cat.children, prefix + "  ", exclude_id)
    
    exclude_id = editing_category.id if editing_category else None
    add_parent_options(categories, exclude_id=exclude_id)
    
    # 默认值
    default_name = editing_category.name if editing_category else ""
    default_desc = editing_category.description if editing_category else ""
    default_parent = editing_category.parent_id if editing_category and editing_category.parent_id else ""
    
    return CategoryManageComponents(
        add_button=mo.ui.button(label="➕ 新建分类", kind="neutral"),
        edit_button=mo.ui.button(label="✏️ 编辑", kind="neutral"),
        delete_button=mo.ui.button(label="🗑️ 删除", kind="danger"),
        name_input=mo.ui.text(
            value=default_name,
            placeholder="输入分类名称",
            label="分类名称 *",
            full_width=True,
        ),
        description_input=mo.ui.text_area(
            value=default_desc,
            placeholder="输入分类描述（可选）",
            label="描述",
            full_width=True,
            rows=2,
        ),
        parent_dropdown=mo.ui.dropdown(
            options=parent_options,
            value=default_parent,
            label="父分类",
        ),
        save_button=mo.ui.button(
            label="💾 保存" if editing_category else "➕ 创建",
            kind="success",
        ),
        cancel_button=mo.ui.button(label="取消", kind="neutral"),
    )


def get_category_form_data(components: CategoryManageComponents) -> Dict[str, Any]:
    """从表单组件获取分类数据
    
    Args:
        components: 分类管理组件
        
    Returns:
        分类数据字典
    """
    return {
        "name": components.name_input.value.strip(),
        "description": components.description_input.value.strip(),
        "parent_id": components.parent_dropdown.value if components.parent_dropdown.value else None,
    }


def validate_category_form(data: Dict[str, Any]) -> Tuple[bool, str]:
    """验证分类表单数据
    
    Args:
        data: 分类数据字典
        
    Returns:
        (是否有效, 错误消息)
    """
    if not data.get("name"):
        return False, "分类名称不能为空"
    
    if len(data["name"]) > 50:
        return False, "分类名称不能超过50个字符"
    
    return True, ""


def render_category_tree_item(
    category: CategoryInfo,
    level: int = 0,
    selected_id: Optional[str] = None,
) -> Any:
    """渲染分类树项
    
    Args:
        category: 分类信息
        level: 层级深度
        selected_id: 选中的分类ID
        
    Returns:
        Marimo HTML
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    indent = "  " * level
    icon = "📁" if category.children else "📄"
    selected_mark = "▶ " if category.id == selected_id else ""
    
    item_text = f"{indent}{selected_mark}{icon} {category.name} ({category.factor_count})"
    
    items = [mo.md(item_text)]
    
    # 递归渲染子分类
    for child in category.children:
        items.append(render_category_tree_item(child, level + 1, selected_id))
    
    return mo.vstack(items, gap=0)


def render_category_tree(
    categories: List[CategoryInfo],
    selected_id: Optional[str] = None,
) -> Any:
    """渲染分类树
    
    Args:
        categories: 分类列表
        selected_id: 选中的分类ID
        
    Returns:
        Marimo HTML
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    if not categories:
        return mo.callout(
            mo.md("暂无分类，请先创建分类。"),
            kind="info",
        )
    
    items = []
    for category in categories:
        items.append(render_category_tree_item(category, 0, selected_id))
    
    return mo.vstack(items, gap=1)


def categories_to_dataframe(categories: List[CategoryInfo]) -> pd.DataFrame:
    """将分类列表转换为扁平化 DataFrame
    
    Args:
        categories: 分类列表
        
    Returns:
        DataFrame
    """
    rows = []
    
    def flatten_categories(cats: List[CategoryInfo], parent_name: str = ""):
        for cat in cats:
            rows.append({
                "id": cat.id,
                "name": cat.name,
                "description": cat.description,
                "parent_name": parent_name or "顶级",
                "factor_count": cat.factor_count,
            })
            if cat.children:
                flatten_categories(cat.children, cat.name)
    
    flatten_categories(categories)
    
    if not rows:
        return pd.DataFrame(columns=["id", "name", "description", "parent_name", "factor_count"])
    
    return pd.DataFrame(rows)


def render_category_table(categories: List[CategoryInfo]) -> Any:
    """渲染分类表格
    
    Args:
        categories: 分类列表
        
    Returns:
        Marimo HTML
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    df = categories_to_dataframe(categories)
    
    if df.empty:
        return mo.callout(
            mo.md("暂无分类数据。"),
            kind="info",
        )
    
    # 选择显示列并重命名
    display_df = df[["name", "parent_name", "factor_count", "description"]].copy()
    display_df.columns = ["分类名称", "父分类", "因子数量", "描述"]
    
    return mo.ui.table(
        display_df,
        selection="single",
        page_size=10,
        label="分类列表",
    )


def render_category_form_ui(
    components: CategoryManageComponents,
    is_edit: bool = False,
    error_message: str = "",
) -> Any:
    """渲染分类表单 UI
    
    Args:
        components: 分类管理组件
        is_edit: 是否为编辑模式
        error_message: 错误消息
        
    Returns:
        Marimo HTML
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    title = "编辑分类" if is_edit else "新建分类"
    
    # 错误提示
    error_callout = None
    if error_message:
        error_callout = mo.callout(mo.md(error_message), kind="danger")
    
    # 表单内容
    form_content = mo.vstack([
        components.name_input,
        components.description_input,
        components.parent_dropdown,
    ], gap=2)
    
    # 按钮
    buttons = mo.hstack([
        components.save_button,
        components.cancel_button,
    ], gap=1)
    
    sections = [mo.md(f"### {title}")]
    if error_callout:
        sections.append(error_callout)
    sections.extend([form_content, buttons])
    
    return mo.vstack(sections, gap=2)


def render_category_manage_ui(
    categories: List[CategoryInfo],
    components: CategoryManageComponents,
    selected_category: Optional[CategoryInfo] = None,
    show_form: bool = False,
    is_edit: bool = False,
    error_message: str = "",
) -> Any:
    """渲染完整的分类管理 UI
    
    Args:
        categories: 分类列表
        components: 分类管理组件
        selected_category: 选中的分类
        show_form: 是否显示表单
        is_edit: 是否为编辑模式
        error_message: 错误消息
        
    Returns:
        Marimo HTML
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    # 操作按钮
    action_buttons = mo.hstack([
        components.add_button,
        components.edit_button if selected_category else None,
        components.delete_button if selected_category else None,
    ], gap=1)
    
    # 分类表格
    table_section = mo.vstack([
        mo.md("## 📂 分类管理"),
        action_buttons,
        mo.md("---"),
        render_category_table(categories),
    ], gap=2)
    
    # 表单（如果显示）
    form_section = None
    if show_form:
        form_section = render_category_form_ui(components, is_edit, error_message)
    
    sections = [table_section]
    if form_section:
        sections.append(mo.md("---"))
        sections.append(form_section)
    
    return mo.vstack(sections, gap=2)



# ============================================================================
# 批量操作 UI 组件 (Task 18.5)
# ============================================================================

@dataclass
class BatchOperationComponents:
    """批量操作组件集合
    
    Attributes:
        select_all_checkbox: 全选复选框
        batch_delete_button: 批量删除按钮
        batch_move_button: 批量移动按钮
        batch_status_button: 批量更新状态按钮
        target_category_dropdown: 目标分类下拉框
        target_status_dropdown: 目标状态下拉框
        confirm_button: 确认按钮
        cancel_button: 取消按钮
    """
    select_all_checkbox: Any = None
    batch_delete_button: Any = None
    batch_move_button: Any = None
    batch_status_button: Any = None
    target_category_dropdown: Any = None
    target_status_dropdown: Any = None
    confirm_button: Any = None
    cancel_button: Any = None


def create_batch_operation_components(
    categories: List[CategoryInfo],
) -> BatchOperationComponents:
    """创建批量操作组件
    
    Args:
        categories: 分类列表
        
    Returns:
        BatchOperationComponents 组件集合
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    # 构建分类选项
    category_options = {"": "未分类"}
    
    def add_category_options(cats: List[CategoryInfo], prefix: str = ""):
        for cat in cats:
            category_options[cat.id] = f"{prefix}{cat.name}"
            if cat.children:
                add_category_options(cat.children, prefix + "  ")
    
    add_category_options(categories)
    
    return BatchOperationComponents(
        select_all_checkbox=mo.ui.checkbox(value=False, label="全选"),
        batch_delete_button=mo.ui.button(label="🗑️ 批量删除", kind="danger"),
        batch_move_button=mo.ui.button(label="📁 批量移动", kind="neutral"),
        batch_status_button=mo.ui.button(label="🔄 批量更新状态", kind="neutral"),
        target_category_dropdown=mo.ui.dropdown(
            options=category_options,
            value="",
            label="目标分类",
        ),
        target_status_dropdown=mo.ui.dropdown(
            options={
                "draft": "草稿",
                "active": "活跃",
                "deprecated": "已废弃",
                "archived": "已归档",
            },
            value="draft",
            label="目标状态",
        ),
        confirm_button=mo.ui.button(label="✅ 确认", kind="success"),
        cancel_button=mo.ui.button(label="取消", kind="neutral"),
    )


def render_batch_operation_bar(
    components: BatchOperationComponents,
    selected_count: int,
) -> Any:
    """渲染批量操作工具栏
    
    Args:
        components: 批量操作组件
        selected_count: 已选中的因子数量
        
    Returns:
        Marimo HTML
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    if selected_count == 0:
        return mo.callout(
            mo.md("请先选择要操作的因子。"),
            kind="info",
        )
    
    return mo.hstack([
        mo.md(f"**已选择 {selected_count} 个因子**"),
        components.batch_delete_button,
        components.batch_move_button,
        components.batch_status_button,
    ], gap=2, justify="start")


def render_batch_delete_confirm(
    selected_count: int,
    components: BatchOperationComponents,
) -> Any:
    """渲染批量删除确认 UI
    
    Args:
        selected_count: 已选中的因子数量
        components: 批量操作组件
        
    Returns:
        Marimo HTML
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    return mo.vstack([
        mo.callout(
            mo.vstack([
                mo.md(f"**确定要删除选中的 {selected_count} 个因子吗？**"),
                mo.md("此操作将同时删除这些因子的所有回测记录，且无法撤销。"),
            ]),
            kind="danger",
        ),
        mo.hstack([
            components.confirm_button,
            components.cancel_button,
        ], gap=1),
    ], gap=2)


def render_batch_move_ui(
    selected_count: int,
    components: BatchOperationComponents,
) -> Any:
    """渲染批量移动 UI
    
    Args:
        selected_count: 已选中的因子数量
        components: 批量操作组件
        
    Returns:
        Marimo HTML
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    return mo.vstack([
        mo.md(f"**将 {selected_count} 个因子移动到：**"),
        components.target_category_dropdown,
        mo.hstack([
            components.confirm_button,
            components.cancel_button,
        ], gap=1),
    ], gap=2)


def render_batch_status_ui(
    selected_count: int,
    components: BatchOperationComponents,
) -> Any:
    """渲染批量更新状态 UI
    
    Args:
        selected_count: 已选中的因子数量
        components: 批量操作组件
        
    Returns:
        Marimo HTML
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    return mo.vstack([
        mo.md(f"**将 {selected_count} 个因子的状态更新为：**"),
        components.target_status_dropdown,
        mo.hstack([
            components.confirm_button,
            components.cancel_button,
        ], gap=1),
    ], gap=2)


def render_batch_operation_result(result: Dict[str, Any]) -> Any:
    """渲染批量操作结果
    
    Args:
        result: 操作结果字典
        
    Returns:
        Marimo HTML
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    success_count = result.get("success_count", 0)
    failed_count = result.get("failed_count", 0)
    
    if failed_count == 0:
        return mo.callout(
            mo.md(f"✅ 操作成功！共处理 {success_count} 个因子。"),
            kind="success",
        )
    else:
        errors = result.get("errors", {})
        error_msgs = "\n".join([f"- {fid}: {err}" for fid, err in errors.items()])
        return mo.callout(
            mo.vstack([
                mo.md(f"⚠️ 部分操作失败：成功 {success_count} 个，失败 {failed_count} 个"),
                mo.md(f"**错误详情：**\n{error_msgs}"),
            ]),
            kind="warning",
        )



# ============================================================================
# 导入导出 UI 组件 (Task 18.6)
# ============================================================================

@dataclass
class ImportExportComponents:
    """导入导出组件集合
    
    Attributes:
        export_format_dropdown: 导出格式选择
        export_button: 导出按钮
        import_file: 导入文件选择
        import_mode_dropdown: 导入模式选择
        import_button: 导入按钮
        export_backtest_button: 导出回测记录按钮
        export_backtest_format: 回测记录导出格式
    """
    export_format_dropdown: Any = None
    export_button: Any = None
    import_file: Any = None
    import_mode_dropdown: Any = None
    import_button: Any = None
    export_backtest_button: Any = None
    export_backtest_format: Any = None


def create_import_export_components() -> ImportExportComponents:
    """创建导入导出组件
    
    Returns:
        ImportExportComponents 组件集合
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    return ImportExportComponents(
        export_format_dropdown=mo.ui.dropdown(
            options={
                "json": "JSON 格式",
            },
            value="json",
            label="导出格式",
        ),
        export_button=mo.ui.button(label="📤 导出因子库", kind="neutral"),
        import_file=mo.ui.file(
            filetypes=[".json"],
            label="选择导入文件",
            kind="area",
        ),
        import_mode_dropdown=mo.ui.dropdown(
            options={
                "merge": "合并（保留现有，添加新的）",
                "replace": "替换（清空现有，导入新的）",
                "skip": "跳过重复（只添加不存在的）",
            },
            value="merge",
            label="导入模式",
        ),
        import_button=mo.ui.button(label="📥 开始导入", kind="success"),
        export_backtest_button=mo.ui.button(label="📤 导出回测记录", kind="neutral"),
        export_backtest_format=mo.ui.dropdown(
            options={
                "csv": "CSV 格式",
                "json": "JSON 格式",
            },
            value="csv",
            label="导出格式",
        ),
    )


def render_export_ui(
    components: ImportExportComponents,
    factor_count: int,
) -> Any:
    """渲染导出 UI
    
    Args:
        components: 导入导出组件
        factor_count: 因子总数
        
    Returns:
        Marimo HTML
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    return mo.vstack([
        mo.md("### 📤 导出因子库"),
        mo.md(f"当前因子库共有 **{factor_count}** 个因子。"),
        mo.hstack([
            components.export_format_dropdown,
            components.export_button,
        ], gap=2),
    ], gap=2)


def render_import_ui(
    components: ImportExportComponents,
    import_preview: Optional[Dict[str, Any]] = None,
    error_message: str = "",
) -> Any:
    """渲染导入 UI
    
    Args:
        components: 导入导出组件
        import_preview: 导入预览信息
        error_message: 错误消息
        
    Returns:
        Marimo HTML
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    # 错误提示
    error_callout = None
    if error_message:
        error_callout = mo.callout(mo.md(error_message), kind="danger")
    
    # 导入预览
    preview_section = None
    if import_preview:
        preview_section = mo.callout(
            mo.vstack([
                mo.md("**导入预览：**"),
                mo.md(f"- 因子数量: {import_preview.get('factor_count', 0)}"),
                mo.md(f"- 分类数量: {import_preview.get('category_count', 0)}"),
                mo.md(f"- 回测记录: {import_preview.get('backtest_count', 0)}"),
            ]),
            kind="info",
        )
    
    sections = [
        mo.md("### 📥 导入因子库"),
        components.import_file,
        components.import_mode_dropdown,
    ]
    
    if error_callout:
        sections.append(error_callout)
    
    if preview_section:
        sections.append(preview_section)
    
    sections.append(components.import_button)
    
    return mo.vstack(sections, gap=2)


def render_import_result(result: Dict[str, int]) -> Any:
    """渲染导入结果
    
    Args:
        result: 导入结果统计
        
    Returns:
        Marimo HTML
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    factors_imported = result.get("factors_imported", 0)
    categories_imported = result.get("categories_imported", 0)
    backtests_imported = result.get("backtests_imported", 0)
    skipped = result.get("skipped", 0)
    
    return mo.callout(
        mo.vstack([
            mo.md("✅ **导入完成！**"),
            mo.md(f"- 导入因子: {factors_imported}"),
            mo.md(f"- 导入分类: {categories_imported}"),
            mo.md(f"- 导入回测记录: {backtests_imported}"),
            mo.md(f"- 跳过重复: {skipped}") if skipped > 0 else None,
        ]),
        kind="success",
    )


def render_export_backtest_ui(
    components: ImportExportComponents,
    factor: Optional[FactorInfo] = None,
    record_count: int = 0,
) -> Any:
    """渲染导出回测记录 UI
    
    Args:
        components: 导入导出组件
        factor: 当前因子
        record_count: 回测记录数量
        
    Returns:
        Marimo HTML
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    if factor is None:
        return mo.callout(
            mo.md("请先选择一个因子。"),
            kind="info",
        )
    
    return mo.vstack([
        mo.md(f"### 📤 导出 {factor.name} 的回测记录"),
        mo.md(f"共有 **{record_count}** 条回测记录。"),
        mo.hstack([
            components.export_backtest_format,
            components.export_backtest_button,
        ], gap=2),
    ], gap=2)


def render_import_export_ui(
    components: ImportExportComponents,
    factor_count: int,
    current_factor: Optional[FactorInfo] = None,
    backtest_count: int = 0,
    import_preview: Optional[Dict[str, Any]] = None,
    error_message: str = "",
) -> Any:
    """渲染完整的导入导出 UI
    
    Args:
        components: 导入导出组件
        factor_count: 因子总数
        current_factor: 当前选中的因子
        backtest_count: 当前因子的回测记录数量
        import_preview: 导入预览信息
        error_message: 错误消息
        
    Returns:
        Marimo HTML
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    return mo.vstack([
        mo.md("## 📦 数据导入导出"),
        mo.md("---"),
        render_export_ui(components, factor_count),
        mo.md("---"),
        render_import_ui(components, import_preview, error_message),
        mo.md("---"),
        render_export_backtest_ui(components, current_factor, backtest_count),
    ], gap=2)


def create_download_content(
    content: str,
    filename: str,
    mime_type: str = "application/json",
) -> Any:
    """创建下载内容
    
    Args:
        content: 文件内容
        filename: 文件名
        mime_type: MIME 类型
        
    Returns:
        Marimo download 组件
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    return mo.download(
        data=content.encode("utf-8"),
        filename=filename,
        mimetype=mime_type,
        label=f"下载 {filename}",
    )



# ============================================================================
# 因子管理页面主组件
# ============================================================================

@dataclass
class FactorPageComponents:
    """因子管理页面组件集合
    
    Attributes:
        list_components: 因子列表组件
        detail_components: 因子详情组件
        form_components: 因子表单组件
        category_components: 分类管理组件
        batch_components: 批量操作组件
        import_export_components: 导入导出组件
        tab_selector: 标签选择器
    """
    list_components: FactorListComponents = field(default_factory=FactorListComponents)
    detail_components: FactorDetailComponents = field(default_factory=FactorDetailComponents)
    form_components: Optional[FactorFormComponents] = None
    category_components: Optional[CategoryManageComponents] = None
    batch_components: Optional[BatchOperationComponents] = None
    import_export_components: Optional[ImportExportComponents] = None
    tab_selector: Any = None


def create_factor_page_components(
    categories: List[CategoryInfo],
) -> FactorPageComponents:
    """创建因子管理页面组件
    
    Args:
        categories: 分类列表
        
    Returns:
        FactorPageComponents 组件集合
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    return FactorPageComponents(
        list_components=create_factor_list_components(categories),
        detail_components=create_factor_detail_components(),
        form_components=create_factor_form_components(categories),
        category_components=create_category_manage_components(categories),
        batch_components=create_batch_operation_components(categories),
        import_export_components=create_import_export_components(),
        tab_selector=mo.ui.tabs({
            "factors": "📊 因子列表",
            "categories": "📂 分类管理",
            "import_export": "📦 导入导出",
        }),
    )


def render_factor_page(
    state: FactorPageState,
    components: FactorPageComponents,
    service: Optional[FactorService] = None,
) -> Any:
    """渲染完整的因子管理页面
    
    Args:
        state: 页面状态
        components: 页面组件
        service: 因子服务
        
    Returns:
        Marimo HTML
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    # 消息提示
    messages = []
    if state.error_message:
        messages.append(mo.callout(mo.md(state.error_message), kind="danger"))
    if state.success_message:
        messages.append(mo.callout(mo.md(state.success_message), kind="success"))
    
    # 加载状态
    if state.is_loading:
        messages.append(mo.callout(mo.md("⏳ 加载中..."), kind="info"))
    
    # 标签页内容
    tab_content = None
    current_tab = components.tab_selector.value if components.tab_selector else "factors"
    
    if current_tab == "factors":
        # 因子列表和详情
        list_section = render_factor_list_ui(
            components.list_components,
            state.factors,
            state.selected_factor_ids,
        )
        
        # 批量操作栏
        batch_bar = None
        if state.selected_factor_ids:
            batch_bar = render_batch_operation_bar(
                components.batch_components,
                len(state.selected_factor_ids),
            )
        
        # 因子详情
        detail_section = render_factor_detail_ui(
            state.selected_factor,
            components.detail_components,
            state.backtest_history,
            state.selected_record_ids,
        )
        
        # 布局：左侧列表，右侧详情
        tab_content = mo.vstack([
            batch_bar,
            mo.hstack([
                mo.vstack([list_section], align="start"),
                mo.vstack([detail_section], align="start"),
            ], gap=4, widths=[1, 1]),
        ], gap=2)
    
    elif current_tab == "categories":
        tab_content = render_category_manage_ui(
            state.categories,
            components.category_components,
            selected_category=None,  # 可以从状态获取
            show_form=False,
        )
    
    elif current_tab == "import_export":
        tab_content = render_import_export_ui(
            components.import_export_components,
            factor_count=len(state.factors),
            current_factor=state.selected_factor,
            backtest_count=len(state.backtest_history),
        )
    
    # 组合页面
    page_sections = []
    page_sections.extend(messages)
    page_sections.append(components.tab_selector)
    page_sections.append(mo.md("---"))
    if tab_content:
        page_sections.append(tab_content)
    
    return mo.vstack(page_sections, gap=2)


# ============================================================================
# 辅助函数
# ============================================================================

def load_factor_page_data(
    service: FactorService,
    category_id: Optional[str] = None,
    status: Optional[str] = None,
    search: Optional[str] = None,
) -> Tuple[List[FactorInfo], List[CategoryInfo]]:
    """加载因子页面数据
    
    Args:
        service: 因子服务
        category_id: 分类筛选
        status: 状态筛选
        search: 搜索关键词
        
    Returns:
        (因子列表, 分类列表)
    """
    factors = service.list_factors(
        category_id=category_id,
        status=status,
        search=search,
    )
    categories = service.list_categories()
    
    return factors, categories


def load_factor_detail(
    service: FactorService,
    factor_id: str,
) -> Tuple[Optional[FactorInfo], List[BacktestRecordInfo]]:
    """加载因子详情
    
    Args:
        service: 因子服务
        factor_id: 因子ID
        
    Returns:
        (因子信息, 回测历史)
    """
    factor = service.get_factor(factor_id)
    backtest_history = []
    
    if factor:
        backtest_history = service.get_backtest_history(factor_id)
    
    return factor, backtest_history


def create_factor_from_form(
    service: FactorService,
    form_data: Dict[str, Any],
) -> Tuple[Optional[FactorInfo], str]:
    """从表单数据创建因子
    
    Args:
        service: 因子服务
        form_data: 表单数据
        
    Returns:
        (创建的因子, 错误消息)
    """
    # 验证
    is_valid, error = validate_factor_form(form_data)
    if not is_valid:
        return None, error
    
    try:
        factor = service.create_factor(
            name=form_data["name"],
            description=form_data.get("description", ""),
            category_id=form_data.get("category_id"),
            formula=form_data.get("formula"),
            parameters=form_data.get("parameters"),
            status=form_data.get("status", "draft"),
        )
        return factor, ""
    except Exception as e:
        return None, str(e)


def update_factor_from_form(
    service: FactorService,
    factor_id: str,
    form_data: Dict[str, Any],
) -> Tuple[Optional[FactorInfo], str]:
    """从表单数据更新因子
    
    Args:
        service: 因子服务
        factor_id: 因子ID
        form_data: 表单数据
        
    Returns:
        (更新后的因子, 错误消息)
    """
    # 验证
    is_valid, error = validate_factor_form(form_data)
    if not is_valid:
        return None, error
    
    try:
        factor = service.update_factor(
            factor_id=factor_id,
            name=form_data.get("name"),
            description=form_data.get("description"),
            category_id=form_data.get("category_id"),
            formula=form_data.get("formula"),
            parameters=form_data.get("parameters"),
            status=form_data.get("status"),
        )
        return factor, ""
    except Exception as e:
        return None, str(e)


def delete_factor_with_confirm(
    service: FactorService,
    factor_id: str,
) -> Tuple[bool, str]:
    """删除因子
    
    Args:
        service: 因子服务
        factor_id: 因子ID
        
    Returns:
        (是否成功, 错误消息)
    """
    try:
        success = service.delete_factor(factor_id)
        return success, "" if success else "删除失败"
    except Exception as e:
        return False, str(e)


def export_factor_library(
    service: FactorService,
    format: str = "json",
) -> Tuple[str, str]:
    """导出因子库
    
    Args:
        service: 因子服务
        format: 导出格式
        
    Returns:
        (导出内容, 文件名)
    """
    content = service.export_library(format)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"factor_library_{timestamp}.{format}"
    return content, filename


def import_factor_library(
    service: FactorService,
    data: str,
    mode: str = "merge",
) -> Tuple[Dict[str, int], str]:
    """导入因子库
    
    Args:
        service: 因子服务
        data: 导入数据
        mode: 导入模式
        
    Returns:
        (导入统计, 错误消息)
    """
    try:
        result = service.import_library(data, mode)
        return result, ""
    except Exception as e:
        return {}, str(e)
