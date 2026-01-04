"""
Causal Analysis Page Module

Marimo 因果分析页面，提供：
- 数据加载（复用数据加载组件）
- 变量选择 UI
- 因果分析参数配置 UI
- 因果分析执行和结果展示
- Alpha 因子展示
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

import pandas as pd
import numpy as np

try:
    import marimo as mo
    HAS_MARIMO = True
except ImportError:
    HAS_MARIMO = False
    mo = None

from gui.components.data_loader import (
    ColumnMapping,
    ColumnMappingComponents,
    DataLoaderComponents,
    DataLoaderState,
    DataLoadResult,
    create_column_mapping_components,
    create_data_loader_components,
    get_mapping_from_components,
    process_data_load,
    render_column_mapping_ui,
    render_data_loader_ui,
    render_load_result,
    render_mapping_validation,
    create_data_preview_table,
    create_stats_display,
)
from gui.components.charts import (
    ChartConfig,
    create_causal_network,
    create_distribution_chart,
    create_empty_chart,
    create_multi_curve_chart,
    create_trend_chart,
)
from gui.services.causal_service import (
    CausalAnalysisSummary,
    CausalAnalysisServiceResult,
    CausalEdgeInfo,
    CausalService,
    compute_alpha_target_correlation,
    compute_lagged_correlation,
    find_optimal_lag,
    format_summary_text,
    generate_edge_statistics,
    generate_variable_importance,
)
from gui.utils.data_utils import (
    compute_data_stats,
)


# ============================================================================
# 因果分析页面状态
# ============================================================================

@dataclass
class CausalPageState:
    """因果分析页面状态
    
    Attributes:
        data_loaded: 数据是否已加载
        data: 加载的数据 DataFrame
        load_result: 数据加载结果
        selected_variables: 选中的分析变量列表
        target_variable: 目标变量
        is_running: 是否正在运行分析
        progress: 分析进度 (0.0 - 1.0)
        result: 因果分析结果
        error_message: 错误消息
    """
    data_loaded: bool = False
    data: Optional[pd.DataFrame] = None
    load_result: Optional[DataLoadResult] = None
    selected_variables: List[str] = field(default_factory=list)
    target_variable: str = ""
    is_running: bool = False
    progress: float = 0.0
    result: Optional[CausalAnalysisServiceResult] = None
    error_message: str = ""


# ============================================================================
# 17.1 因果分析数据加载 UI
# ============================================================================

@dataclass
class CausalDataLoaderComponents:
    """因果分析数据加载组件集合
    
    Attributes:
        data_loader: 数据加载组件
        variable_checkboxes: 变量选择复选框字典
        target_dropdown: 目标变量下拉框
        select_all_button: 全选按钮
        clear_all_button: 清除按钮
        confirm_button: 确认按钮
    """
    data_loader: Optional[DataLoaderComponents] = None
    variable_checkboxes: Dict[str, Any] = field(default_factory=dict)
    target_dropdown: Any = None
    select_all_button: Any = None
    clear_all_button: Any = None
    confirm_button: Any = None


def create_causal_data_loader_components() -> CausalDataLoaderComponents:
    """创建因果分析数据加载组件
    
    Returns:
        CausalDataLoaderComponents 对象
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    return CausalDataLoaderComponents(
        data_loader=create_data_loader_components(),
        variable_checkboxes={},
        target_dropdown=None,
        select_all_button=mo.ui.button(
            label="✅ 全选",
            kind="neutral",
        ),
        clear_all_button=mo.ui.button(
            label="❌ 清除",
            kind="neutral",
        ),
        confirm_button=mo.ui.button(
            label="📊 确认选择",
            kind="success",
        ),
    )


def create_variable_selection_ui(
    columns: List[str],
    numeric_columns: List[str],
    default_selected: Optional[List[str]] = None,
    default_target: Optional[str] = None,
) -> Tuple[Dict[str, Any], Any]:
    """创建变量选择 UI 组件
    
    Args:
        columns: 所有列名列表
        numeric_columns: 数值列名列表
        default_selected: 默认选中的变量
        default_target: 默认目标变量
        
    Returns:
        (变量复选框字典, 目标变量下拉框)
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    # 只允许选择数值列
    selectable_columns = numeric_columns if numeric_columns else columns
    
    # 创建复选框
    checkboxes = {}
    for col in selectable_columns:
        is_selected = default_selected and col in default_selected
        checkboxes[col] = mo.ui.checkbox(
            value=is_selected,
            label=col,
        )
    
    # 创建目标变量下拉框
    target_options = {"": "-- 请选择目标变量 --"}
    for col in selectable_columns:
        target_options[col] = col
    
    target_dropdown = mo.ui.dropdown(
        options=target_options,
        value=default_target or "",
        label="目标变量",
    )
    
    return checkboxes, target_dropdown


def update_variable_selection_components(
    components: CausalDataLoaderComponents,
    data: pd.DataFrame,
) -> CausalDataLoaderComponents:
    """更新变量选择组件
    
    Args:
        components: 数据加载组件
        data: 加载的数据
        
    Returns:
        更新后的组件
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    # 获取数值列
    numeric_columns = data.select_dtypes(include=[np.number]).columns.tolist()
    all_columns = data.columns.tolist()
    
    # 创建变量选择组件
    checkboxes, target_dropdown = create_variable_selection_ui(
        columns=all_columns,
        numeric_columns=numeric_columns,
    )
    
    components.variable_checkboxes = checkboxes
    components.target_dropdown = target_dropdown
    
    return components


def get_selected_variables(
    checkboxes: Dict[str, Any],
) -> List[str]:
    """从复选框获取选中的变量
    
    Args:
        checkboxes: 变量复选框字典
        
    Returns:
        选中的变量列表
    """
    selected = []
    for col, checkbox in checkboxes.items():
        if checkbox.value:
            selected.append(col)
    return selected


def render_variable_selection_ui(
    components: CausalDataLoaderComponents,
    data: Optional[pd.DataFrame] = None,
) -> Any:
    """渲染变量选择 UI
    
    Args:
        components: 数据加载组件
        data: 加载的数据（用于显示统计信息）
        
    Returns:
        Marimo 渲染结果
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    if not components.variable_checkboxes:
        return mo.callout(
            "请先加载数据",
            kind="neutral",
        )
    
    # 变量复选框网格
    checkbox_items = list(components.variable_checkboxes.values())
    
    # 分成多列显示
    n_cols = 4
    rows = []
    for i in range(0, len(checkbox_items), n_cols):
        row_items = checkbox_items[i:i+n_cols]
        rows.append(mo.hstack(row_items, gap=2))
    
    checkboxes_ui = mo.vstack(rows, gap=0.5)
    
    # 获取当前选中数量
    selected = get_selected_variables(components.variable_checkboxes)
    selected_count = len(selected)
    total_count = len(components.variable_checkboxes)
    
    # 目标变量选择
    target_ui = components.target_dropdown
    
    # 按钮区域
    buttons_ui = mo.hstack([
        components.select_all_button,
        components.clear_all_button,
        components.confirm_button,
    ], gap=1)
    
    # 选择状态
    status_text = f"已选择 {selected_count}/{total_count} 个变量"
    if components.target_dropdown and components.target_dropdown.value:
        status_text += f"，目标变量: {components.target_dropdown.value}"
    
    return mo.vstack([
        mo.md("### 📊 变量选择"),
        mo.md("选择要进行因果分析的变量（仅显示数值列）"),
        mo.md("---"),
        mo.md("#### 分析变量"),
        checkboxes_ui,
        mo.md("---"),
        mo.md("#### 目标变量"),
        target_ui,
        mo.md("---"),
        buttons_ui,
        mo.callout(status_text, kind="info"),
    ], gap=1)


def render_causal_data_loader_ui(
    components: CausalDataLoaderComponents,
    state: CausalPageState,
) -> Any:
    """渲染因果分析数据加载完整 UI
    
    Args:
        components: 数据加载组件
        state: 页面状态
        
    Returns:
        Marimo 渲染结果
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    # 数据加载区域
    data_loader_ui = mo.vstack([
        mo.md("## 📁 数据加载"),
        render_data_loader_ui(components.data_loader),
    ])
    
    # 加载结果展示
    if state.load_result:
        result_ui = render_load_result(state.load_result, show_preview=True)
    else:
        result_ui = None
    
    # 变量选择区域（数据加载后显示）
    if state.data_loaded and state.data is not None:
        variable_ui = render_variable_selection_ui(components, state.data)
    else:
        variable_ui = mo.callout(
            "请先加载多变量时序数据",
            kind="neutral",
        )
    
    return mo.vstack([
        data_loader_ui,
        result_ui,
        mo.md("---"),
        variable_ui,
    ], gap=1)


def validate_variable_selection(
    selected_variables: List[str],
    target_variable: str,
) -> Tuple[bool, str]:
    """验证变量选择
    
    Args:
        selected_variables: 选中的变量列表
        target_variable: 目标变量
        
    Returns:
        (是否有效, 错误消息)
    """
    if not selected_variables:
        return False, "请至少选择一个分析变量"
    
    if not target_variable:
        return False, "请选择目标变量"
    
    if target_variable not in selected_variables:
        return False, "目标变量必须在选中的分析变量中"
    
    if len(selected_variables) < 2:
        return False, "因果分析至少需要 2 个变量"
    
    return True, ""



# ============================================================================
# 17.2 因果分析参数配置 UI
# ============================================================================

@dataclass
class CausalAnalysisConfig:
    """因果分析配置
    
    Attributes:
        max_lag: 最大滞后阶数
        significance_level: 显著性水平
        min_frequency: 最小出现频率（稳定性筛选）
        data_period: 数据周期
        generate_report: 是否生成报告
        generate_alpha: 是否生成 Alpha 因子
    """
    max_lag: int = 10
    significance_level: float = 0.05
    min_frequency: float = 0.8
    data_period: str = "5min"
    generate_report: bool = True
    generate_alpha: bool = True


@dataclass
class CausalParamComponents:
    """因果分析参数组件集合
    
    Attributes:
        max_lag_slider: 最大滞后阶数滑块
        significance_level: 显著性水平输入
        min_frequency_slider: 最小出现频率滑块
        data_period_dropdown: 数据周期下拉框
        generate_report_checkbox: 生成报告复选框
        generate_alpha_checkbox: 生成 Alpha 因子复选框
        run_button: 运行按钮
        cancel_button: 取消按钮
    """
    max_lag_slider: Any = None
    significance_level: Any = None
    min_frequency_slider: Any = None
    data_period_dropdown: Any = None
    generate_report_checkbox: Any = None
    generate_alpha_checkbox: Any = None
    run_button: Any = None
    cancel_button: Any = None


def create_causal_param_components(
    default_config: Optional[CausalAnalysisConfig] = None,
) -> CausalParamComponents:
    """创建因果分析参数组件
    
    Args:
        default_config: 默认配置
        
    Returns:
        CausalParamComponents 对象
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    config = default_config or CausalAnalysisConfig()
    
    return CausalParamComponents(
        max_lag_slider=mo.ui.slider(
            value=config.max_lag,
            start=1,
            stop=30,
            step=1,
            label="最大滞后阶数",
            show_value=True,
        ),
        significance_level=mo.ui.number(
            value=config.significance_level,
            start=0.001,
            stop=0.2,
            step=0.01,
            label="显著性水平 (α)",
        ),
        min_frequency_slider=mo.ui.slider(
            value=config.min_frequency,
            start=0.5,
            stop=1.0,
            step=0.05,
            label="最小出现频率",
            show_value=True,
        ),
        data_period_dropdown=mo.ui.dropdown(
            options={
                "1s": "1秒",
                "5s": "5秒",
                "15s": "15秒",
                "30s": "30秒",
                "1min": "1分钟",
                "5min": "5分钟",
                "15min": "15分钟",
                "30min": "30分钟",
                "1h": "1小时",
                "daily": "日线",
            },
            value=config.data_period,
            label="数据周期",
        ),
        generate_report_checkbox=mo.ui.checkbox(
            value=config.generate_report,
            label="生成分析报告",
        ),
        generate_alpha_checkbox=mo.ui.checkbox(
            value=config.generate_alpha,
            label="生成 Alpha 因子",
        ),
        run_button=mo.ui.button(
            label="🚀 运行因果分析",
            kind="success",
        ),
        cancel_button=mo.ui.button(
            label="⏹️ 取消",
            kind="danger",
        ),
    )


def get_causal_config_from_components(
    components: CausalParamComponents,
) -> CausalAnalysisConfig:
    """从组件获取因果分析配置
    
    Args:
        components: 参数组件
        
    Returns:
        CausalAnalysisConfig 对象
    """
    return CausalAnalysisConfig(
        max_lag=int(components.max_lag_slider.value),
        significance_level=float(components.significance_level.value),
        min_frequency=float(components.min_frequency_slider.value),
        data_period=components.data_period_dropdown.value,
        generate_report=components.generate_report_checkbox.value,
        generate_alpha=components.generate_alpha_checkbox.value,
    )


def render_causal_param_ui(
    components: CausalParamComponents,
) -> Any:
    """渲染因果分析参数配置 UI
    
    Args:
        components: 参数组件
        
    Returns:
        Marimo 渲染结果
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    # PCMCI 参数区域
    pcmci_params = mo.vstack([
        mo.md("#### PCMCI 参数"),
        mo.hstack([
            components.max_lag_slider,
            components.significance_level,
        ], gap=2),
        mo.md("_最大滞后阶数决定分析的时间范围，显著性水平决定因果关系的判定阈值_"),
    ])
    
    # 稳定性参数区域
    stability_params = mo.vstack([
        mo.md("#### 稳定性参数"),
        mo.hstack([
            components.min_frequency_slider,
            components.data_period_dropdown,
        ], gap=2),
        mo.md("_最小出现频率用于筛选稳定的因果关系_"),
    ])
    
    # 输出选项
    output_options = mo.vstack([
        mo.md("#### 输出选项"),
        mo.hstack([
            components.generate_report_checkbox,
            components.generate_alpha_checkbox,
        ], gap=2),
    ])
    
    # 按钮区域
    buttons_ui = mo.hstack([
        components.run_button,
        components.cancel_button,
    ], gap=1)
    
    return mo.vstack([
        mo.md("### ⚙️ 因果分析参数"),
        pcmci_params,
        mo.md("---"),
        stability_params,
        mo.md("---"),
        output_options,
        mo.md("---"),
        buttons_ui,
    ], gap=1)


def render_param_summary(config: CausalAnalysisConfig) -> Any:
    """渲染参数摘要
    
    Args:
        config: 因果分析配置
        
    Returns:
        Marimo 渲染结果
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    summary_items = [
        f"最大滞后: {config.max_lag}",
        f"显著性水平: {config.significance_level}",
        f"最小频率: {config.min_frequency}",
        f"数据周期: {config.data_period}",
    ]
    
    if config.generate_report:
        summary_items.append("✅ 生成报告")
    if config.generate_alpha:
        summary_items.append("✅ 生成 Alpha")
    
    return mo.callout(
        " | ".join(summary_items),
        kind="info",
    )



# ============================================================================
# 17.3 因果分析执行和结果展示
# ============================================================================

@dataclass
class CausalExecutionState:
    """因果分析执行状态
    
    Attributes:
        is_running: 是否正在运行
        progress: 当前进度 (0.0 - 1.0)
        status_message: 状态消息
        result: 分析结果
        error: 错误信息
    """
    is_running: bool = False
    progress: float = 0.0
    status_message: str = ""
    result: Optional[CausalAnalysisServiceResult] = None
    error: Optional[str] = None


def render_causal_progress_ui(
    state: CausalExecutionState,
) -> Any:
    """渲染因果分析进度 UI
    
    Args:
        state: 执行状态
        
    Returns:
        Marimo 渲染结果
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    if not state.is_running and state.result is None and state.error is None:
        return mo.callout(
            "点击「运行因果分析」按钮开始",
            kind="neutral",
        )
    
    if state.is_running:
        # 进度条
        progress_bar = mo.status.progress_bar(
            value=state.progress,
            title="因果分析进度",
            subtitle=state.status_message or "分析中...",
        )
        
        # 进度阶段说明
        stages = [
            ("数据预处理", 0.1),
            ("PCMCI 分析", 0.5),
            ("稳定性检验", 0.7),
            ("网络构建", 0.85),
            ("Alpha 生成", 0.95),
            ("完成", 1.0),
        ]
        
        current_stage = "准备中"
        for stage_name, threshold in stages:
            if state.progress >= threshold:
                current_stage = stage_name
        
        return mo.vstack([
            mo.md("### ⏳ 因果分析执行中..."),
            progress_bar,
            mo.callout(f"当前阶段: {current_stage}", kind="info"),
        ])
    
    if state.error:
        return mo.callout(
            f"❌ 分析失败: {state.error}",
            kind="danger",
        )
    
    if state.result and state.result.success:
        edge_count = len(state.result.stable_edges)
        return mo.callout(
            f"✅ 分析完成，发现 {edge_count} 条稳定因果关系",
            kind="success",
        )
    
    if state.result and not state.result.success:
        return mo.callout(
            f"❌ 分析失败: {state.result.error_message}",
            kind="danger",
        )
    
    return mo.md("*未知状态*")


def run_causal_analysis(
    service: CausalService,
    data: pd.DataFrame,
    target_col: str,
    var_names: List[str],
    config: CausalAnalysisConfig,
    progress_callback: Optional[Callable[[float], None]] = None,
) -> CausalAnalysisServiceResult:
    """执行因果分析
    
    Args:
        service: 因果分析服务
        data: 多变量时序数据
        target_col: 目标变量列名
        var_names: 分析变量列表
        config: 分析配置
        progress_callback: 进度回调
        
    Returns:
        因果分析结果
    """
    return service.analyze(
        data=data,
        target_col=target_col,
        var_names=var_names,
        max_lag=config.max_lag,
        significance_level=config.significance_level,
        data_period=config.data_period,
        generate_report=config.generate_report,
        progress_callback=progress_callback,
    )


def render_causal_summary_ui(
    summary: CausalAnalysisSummary,
    target_col: str,
) -> Any:
    """渲染因果分析摘要 UI
    
    Args:
        summary: 因果分析摘要
        target_col: 目标变量名
        
    Returns:
        Marimo 渲染结果
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    # 统计卡片
    stats = [
        mo.stat(
            value=f"{summary.stable_edges_count}",
            label="稳定因果边",
        ),
        mo.stat(
            value=f"{summary.stability_score:.2%}",
            label="稳定性得分",
        ),
        mo.stat(
            value=f"{summary.target_edges_count}",
            label=f"指向 {target_col} 的边",
        ),
        mo.stat(
            value=f"{summary.avg_strength:.4f}",
            label="平均因果强度",
        ),
        mo.stat(
            value=f"{summary.avg_lag:.1f}",
            label="平均滞后阶数",
        ),
    ]
    
    # 关键原因变量
    if summary.key_causes:
        key_causes_text = ", ".join(summary.key_causes[:5])
        key_causes_ui = mo.callout(
            f"🔑 关键原因变量: {key_causes_text}",
            kind="info",
        )
    else:
        key_causes_ui = None
    
    return mo.vstack([
        mo.md("### 📊 因果分析摘要"),
        mo.hstack(stats, justify="start", gap=2),
        key_causes_ui,
    ], gap=1)


def render_causal_edges_table(
    edges: List[CausalEdgeInfo],
    target_col: Optional[str] = None,
) -> Any:
    """渲染因果边表格
    
    Args:
        edges: 因果边信息列表
        target_col: 目标变量（用于高亮）
        
    Returns:
        Marimo 渲染结果
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    if not edges:
        return mo.callout("未发现稳定的因果关系", kind="neutral")
    
    # 转换为 DataFrame
    rows = []
    for edge in edges:
        is_target_edge = edge.effect == target_col
        rows.append({
            "原因变量": edge.cause,
            "结果变量": edge.effect,
            "滞后阶数": edge.lag,
            "因果强度": f"{edge.strength:.4f}",
            "p值": f"{edge.p_value:.4f}",
            "出现频率": f"{edge.occurrence_freq:.2%}",
            "指向目标": "✅" if is_target_edge else "",
        })
    
    df = pd.DataFrame(rows)
    
    # 按因果强度排序
    df["_strength_abs"] = df["因果强度"].apply(lambda x: abs(float(x)))
    df = df.sort_values("_strength_abs", ascending=False).drop(columns=["_strength_abs"])
    
    return mo.ui.table(
        df,
        selection=None,
        pagination=True,
        page_size=15,
        label="因果关系列表",
    )


def render_causal_network_chart(
    result: CausalAnalysisServiceResult,
    title: str = "因果网络图",
) -> Any:
    """渲染因果网络图
    
    Args:
        result: 因果分析结果
        title: 图表标题
        
    Returns:
        Plotly Figure 或 Marimo 组件
    """
    if not result.stable_edges:
        return create_empty_chart("无因果关系数据")
    
    # 转换边数据格式
    edges = [
        {
            "source": e.cause,
            "target": e.effect,
            "weight": e.strength,
            "lag": e.lag,
            "p_value": e.p_value,
        }
        for e in result.stable_edges
    ]
    
    return create_causal_network(
        edges=edges,
        title=title,
        config=ChartConfig(height=500),
    )


@dataclass
class CausalNetworkFilterComponents:
    """因果网络筛选组件
    
    Attributes:
        min_strength_slider: 最小强度滑块
        max_p_value_slider: 最大 p 值滑块
        target_only_checkbox: 仅显示指向目标的边
        apply_button: 应用筛选按钮
    """
    min_strength_slider: Any = None
    max_p_value_slider: Any = None
    target_only_checkbox: Any = None
    apply_button: Any = None


def create_network_filter_components() -> CausalNetworkFilterComponents:
    """创建网络筛选组件
    
    Returns:
        CausalNetworkFilterComponents 对象
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    return CausalNetworkFilterComponents(
        min_strength_slider=mo.ui.slider(
            value=0.0,
            start=0.0,
            stop=1.0,
            step=0.05,
            label="最小因果强度",
            show_value=True,
        ),
        max_p_value_slider=mo.ui.slider(
            value=0.05,
            start=0.001,
            stop=0.1,
            step=0.005,
            label="最大 p 值",
            show_value=True,
        ),
        target_only_checkbox=mo.ui.checkbox(
            value=False,
            label="仅显示指向目标变量的边",
        ),
        apply_button=mo.ui.button(
            label="🔍 应用筛选",
            kind="neutral",
        ),
    )


def filter_causal_edges(
    edges: List[CausalEdgeInfo],
    min_strength: float = 0.0,
    max_p_value: float = 0.05,
    target_only: bool = False,
    target_col: Optional[str] = None,
) -> List[CausalEdgeInfo]:
    """筛选因果边
    
    Args:
        edges: 因果边列表
        min_strength: 最小因果强度（绝对值）
        max_p_value: 最大 p 值
        target_only: 是否仅保留指向目标的边
        target_col: 目标变量名
        
    Returns:
        筛选后的因果边列表
    """
    filtered = edges
    
    # 按强度筛选
    if min_strength > 0:
        filtered = [e for e in filtered if abs(e.strength) >= min_strength]
    
    # 按 p 值筛选
    if max_p_value < 1.0:
        filtered = [e for e in filtered if e.p_value <= max_p_value]
    
    # 按目标变量筛选
    if target_only and target_col:
        filtered = [e for e in filtered if e.effect == target_col]
    
    return filtered


def render_network_filter_ui(
    components: CausalNetworkFilterComponents,
) -> Any:
    """渲染网络筛选 UI
    
    Args:
        components: 筛选组件
        
    Returns:
        Marimo 渲染结果
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    return mo.hstack([
        components.min_strength_slider,
        components.max_p_value_slider,
        components.target_only_checkbox,
        components.apply_button,
    ], gap=2)


def render_causal_report(
    result: CausalAnalysisServiceResult,
) -> Any:
    """渲染因果分析报告
    
    Args:
        result: 因果分析结果
        
    Returns:
        Marimo 渲染结果
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    if not result.report_markdown:
        return mo.callout("无分析报告", kind="neutral")
    
    return mo.vstack([
        mo.md("### 📝 分析报告"),
        mo.md(result.report_markdown),
    ])


def render_causal_results_section(
    result: CausalAnalysisServiceResult,
    target_col: str,
    filter_components: Optional[CausalNetworkFilterComponents] = None,
) -> Any:
    """渲染完整的因果分析结果区域
    
    Args:
        result: 因果分析结果
        target_col: 目标变量名
        filter_components: 网络筛选组件
        
    Returns:
        Marimo 渲染结果
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    if not result.success:
        return mo.callout(
            f"❌ 分析失败: {result.error_message}",
            kind="danger",
        )
    
    # 摘要
    summary_ui = render_causal_summary_ui(result.summary, target_col)
    
    # 筛选控件
    if filter_components:
        filter_ui = mo.vstack([
            mo.md("#### 🔍 筛选条件"),
            render_network_filter_ui(filter_components),
        ])
        
        # 应用筛选
        filtered_edges = filter_causal_edges(
            result.stable_edges,
            min_strength=filter_components.min_strength_slider.value,
            max_p_value=filter_components.max_p_value_slider.value,
            target_only=filter_components.target_only_checkbox.value,
            target_col=target_col,
        )
    else:
        filter_ui = None
        filtered_edges = result.stable_edges
    
    # 因果网络图
    network_chart = render_causal_network_chart(
        CausalAnalysisServiceResult(
            stable_edges=filtered_edges,
            edges=filtered_edges,
            summary=result.summary,
            success=True,
        ),
        title=f"因果网络图 ({len(filtered_edges)} 条边)",
    )
    
    # 因果边表格
    edges_table = render_causal_edges_table(filtered_edges, target_col)
    
    # 组装结果区域
    return mo.vstack([
        mo.md("## 📊 因果分析结果"),
        summary_ui,
        mo.md("---"),
        filter_ui,
        mo.md("---"),
        mo.md("### 🕸️ 因果网络"),
        network_chart,
        mo.md("---"),
        mo.md("### 📋 因果关系列表"),
        edges_table,
    ], gap=1)



# ============================================================================
# 17.4 Alpha 因子展示
# ============================================================================

def render_alpha_correlation_stats(
    result: CausalAnalysisServiceResult,
    target_series: Optional[pd.Series] = None,
) -> Any:
    """渲染 Alpha 因子相关性统计
    
    Args:
        result: 因果分析结果
        target_series: 目标变量序列（用于额外计算）
        
    Returns:
        Marimo 渲染结果
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    if result.alpha_factor is None:
        return mo.callout("未生成 Alpha 因子", kind="neutral")
    
    # 基本相关性
    correlation = result.alpha_correlation
    
    # 统计卡片
    stats = [
        mo.stat(
            value=f"{correlation:.4f}" if correlation is not None else "N/A",
            label="与目标相关性",
        ),
    ]
    
    # 如果提供了目标序列，计算更多指标
    if target_series is not None and result.alpha_factor is not None:
        try:
            # Pearson 相关性
            pearson_result = compute_alpha_target_correlation(
                result.alpha_factor,
                target_series,
                method="pearson",
            )
            if pearson_result.get("correlation") is not None:
                stats.append(mo.stat(
                    value=f"{pearson_result['correlation']:.4f}",
                    label="Pearson 相关",
                ))
                stats.append(mo.stat(
                    value=f"{pearson_result['p_value']:.4f}",
                    label="p 值",
                ))
            
            # Spearman 相关性
            spearman_result = compute_alpha_target_correlation(
                result.alpha_factor,
                target_series,
                method="spearman",
            )
            if spearman_result.get("correlation") is not None:
                stats.append(mo.stat(
                    value=f"{spearman_result['correlation']:.4f}",
                    label="Spearman 相关",
                ))
            
            # 样本数
            stats.append(mo.stat(
                value=f"{pearson_result.get('n_samples', 0):,}",
                label="有效样本数",
            ))
        except Exception:
            pass
    
    # Alpha 因子统计
    alpha = result.alpha_factor
    if alpha is not None and len(alpha) > 0:
        alpha_stats = [
            mo.stat(
                value=f"{alpha.mean():.4f}",
                label="Alpha 均值",
            ),
            mo.stat(
                value=f"{alpha.std():.4f}",
                label="Alpha 标准差",
            ),
            mo.stat(
                value=f"{len(alpha):,}",
                label="数据点数",
            ),
        ]
        stats.extend(alpha_stats)
    
    # 显著性判断
    is_significant = False
    if correlation is not None:
        is_significant = abs(correlation) > 0.1
    
    significance_ui = mo.callout(
        "✅ Alpha 因子与目标变量存在显著相关性" if is_significant else "⚠️ Alpha 因子与目标变量相关性较弱",
        kind="success" if is_significant else "warn",
    )
    
    return mo.vstack([
        mo.md("### 📈 Alpha 因子相关性"),
        mo.hstack(stats, justify="start", gap=2),
        significance_ui,
    ], gap=1)


def render_alpha_time_series_chart(
    result: CausalAnalysisServiceResult,
    title: str = "Alpha 因子时间序列",
) -> Any:
    """渲染 Alpha 因子时间序列图
    
    Args:
        result: 因果分析结果
        title: 图表标题
        
    Returns:
        Plotly Figure 或 Marimo 组件
    """
    if result.alpha_factor is None:
        return create_empty_chart("未生成 Alpha 因子")
    
    alpha = result.alpha_factor
    
    if len(alpha) == 0:
        return create_empty_chart("Alpha 因子数据为空")
    
    # 创建时间序列图
    return create_multi_curve_chart(
        curves={"Alpha 因子": alpha},
        title=title,
        config=ChartConfig(height=350),
        y_label="Alpha 值",
    )


def render_alpha_distribution_chart(
    result: CausalAnalysisServiceResult,
    title: str = "Alpha 因子分布",
) -> Any:
    """渲染 Alpha 因子分布直方图
    
    Args:
        result: 因果分析结果
        title: 图表标题
        
    Returns:
        Plotly Figure 或 Marimo 组件
    """
    if result.alpha_factor is None:
        return create_empty_chart("未生成 Alpha 因子")
    
    alpha = result.alpha_factor
    
    if len(alpha) == 0:
        return create_empty_chart("Alpha 因子数据为空")
    
    return create_distribution_chart(
        values=alpha,
        title=title,
        config=ChartConfig(height=350),
        bins=40,
    )


def render_alpha_target_comparison_chart(
    result: CausalAnalysisServiceResult,
    target_series: pd.Series,
    target_name: str = "目标变量",
) -> Any:
    """渲染 Alpha 因子与目标变量对比图
    
    Args:
        result: 因果分析结果
        target_series: 目标变量序列
        target_name: 目标变量名称
        
    Returns:
        Plotly Figure 或 Marimo 组件
    """
    if result.alpha_factor is None:
        return create_empty_chart("未生成 Alpha 因子")
    
    alpha = result.alpha_factor
    
    if len(alpha) == 0:
        return create_empty_chart("Alpha 因子数据为空")
    
    # 归一化显示
    return create_multi_curve_chart(
        curves={
            "Alpha 因子": alpha,
            target_name: target_series,
        },
        title=f"Alpha 因子 vs {target_name}",
        config=ChartConfig(height=400),
        normalize=True,
        y_label="归一化值",
    )


def render_lagged_correlation_chart(
    result: CausalAnalysisServiceResult,
    target_series: pd.Series,
    max_lag: int = 10,
) -> Any:
    """渲染滞后相关性图
    
    Args:
        result: 因果分析结果
        target_series: 目标变量序列
        max_lag: 最大滞后阶数
        
    Returns:
        Plotly Figure 或 Marimo 组件
    """
    if result.alpha_factor is None:
        return create_empty_chart("未生成 Alpha 因子")
    
    alpha = result.alpha_factor
    
    try:
        # 计算滞后相关性
        lagged_corr = compute_lagged_correlation(
            alpha,
            target_series,
            max_lag=max_lag,
        )
        
        if lagged_corr.empty:
            return create_empty_chart("无法计算滞后相关性")
        
        # 创建柱状图
        import plotly.graph_objects as go
        
        fig = go.Figure()
        
        # 添加柱状图
        colors = ["#2ca02c" if c >= 0 else "#d62728" for c in lagged_corr["correlation"]]
        
        fig.add_trace(go.Bar(
            x=lagged_corr["lag"],
            y=lagged_corr["correlation"],
            marker_color=colors,
            hovertemplate="滞后: %{x}<br>相关性: %{y:.4f}<extra></extra>",
        ))
        
        # 添加零线
        fig.add_hline(y=0, line_color="gray", line_width=1)
        
        # 更新布局
        fig.update_layout(
            title=dict(text="滞后相关性", x=0.5),
            xaxis_title="滞后阶数",
            yaxis_title="相关系数",
            height=350,
            template="plotly_white",
        )
        
        return fig
        
    except Exception as e:
        return create_empty_chart(f"计算滞后相关性失败: {str(e)}")


@dataclass
class AlphaExportComponents:
    """Alpha 因子导出组件
    
    Attributes:
        format_dropdown: 导出格式下拉框
        export_button: 导出按钮
    """
    format_dropdown: Any = None
    export_button: Any = None


def create_alpha_export_components() -> AlphaExportComponents:
    """创建 Alpha 因子导出组件
    
    Returns:
        AlphaExportComponents 对象
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    return AlphaExportComponents(
        format_dropdown=mo.ui.dropdown(
            options={
                "csv": "CSV 格式",
                "parquet": "Parquet 格式",
                "json": "JSON 格式",
            },
            value="csv",
            label="导出格式",
        ),
        export_button=mo.ui.button(
            label="📥 导出 Alpha 因子",
            kind="neutral",
        ),
    )


def render_alpha_export_ui(
    components: AlphaExportComponents,
) -> Any:
    """渲染 Alpha 因子导出 UI
    
    Args:
        components: 导出组件
        
    Returns:
        Marimo 渲染结果
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    return mo.hstack([
        components.format_dropdown,
        components.export_button,
    ], gap=1)


def export_alpha_factor(
    alpha_factor: pd.Series,
    format: str = "csv",
    filename: str = "alpha_factor",
) -> bytes:
    """导出 Alpha 因子
    
    Args:
        alpha_factor: Alpha 因子序列
        format: 导出格式 ("csv", "parquet", "json")
        filename: 文件名（不含扩展名）
        
    Returns:
        导出的字节数据
    """
    import io
    
    df = pd.DataFrame({"alpha_factor": alpha_factor})
    
    if format == "csv":
        buffer = io.StringIO()
        df.to_csv(buffer, index=True)
        return buffer.getvalue().encode("utf-8")
    
    elif format == "parquet":
        buffer = io.BytesIO()
        df.to_parquet(buffer, index=True)
        return buffer.getvalue()
    
    elif format == "json":
        buffer = io.StringIO()
        df.to_json(buffer, orient="index", date_format="iso")
        return buffer.getvalue().encode("utf-8")
    
    else:
        raise ValueError(f"不支持的导出格式: {format}")


def render_alpha_section(
    result: CausalAnalysisServiceResult,
    target_series: Optional[pd.Series] = None,
    target_name: str = "目标变量",
    export_components: Optional[AlphaExportComponents] = None,
) -> Any:
    """渲染完整的 Alpha 因子展示区域
    
    Args:
        result: 因果分析结果
        target_series: 目标变量序列
        target_name: 目标变量名称
        export_components: 导出组件
        
    Returns:
        Marimo 渲染结果
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    if not result.success:
        return mo.callout("因果分析未成功完成", kind="neutral")
    
    if result.alpha_factor is None:
        return mo.callout(
            "未生成 Alpha 因子。请在分析参数中启用「生成 Alpha 因子」选项。",
            kind="warn",
        )
    
    # 相关性统计
    correlation_ui = render_alpha_correlation_stats(result, target_series)
    
    # 时间序列图和分布图
    time_series_chart = render_alpha_time_series_chart(result)
    distribution_chart = render_alpha_distribution_chart(result)
    
    charts_row1 = mo.hstack([
        time_series_chart,
        distribution_chart,
    ], gap=1)
    
    # 与目标变量对比图和滞后相关性图
    if target_series is not None:
        comparison_chart = render_alpha_target_comparison_chart(
            result, target_series, target_name
        )
        lagged_corr_chart = render_lagged_correlation_chart(
            result, target_series, max_lag=15
        )
        
        charts_row2 = mo.hstack([
            comparison_chart,
            lagged_corr_chart,
        ], gap=1)
    else:
        charts_row2 = mo.callout(
            "💡 提供目标变量序列可查看更多对比分析",
            kind="info",
        )
    
    # 导出区域
    if export_components:
        export_ui = mo.vstack([
            mo.md("#### 📥 导出"),
            render_alpha_export_ui(export_components),
        ])
    else:
        export_ui = None
    
    return mo.vstack([
        mo.md("## 📈 Alpha 因子分析"),
        correlation_ui,
        mo.md("---"),
        mo.md("### 📊 Alpha 因子图表"),
        charts_row1,
        mo.md("---"),
        mo.md("### 🔗 与目标变量关系"),
        charts_row2,
        mo.md("---"),
        export_ui,
    ], gap=1)



# ============================================================================
# 完整因果分析页面组装
# ============================================================================

@dataclass
class CausalPageComponents:
    """因果分析页面完整组件集合
    
    Attributes:
        data_loader: 数据加载组件
        param_components: 参数配置组件
        filter_components: 网络筛选组件
        export_components: Alpha 导出组件
        service: 因果分析服务
        state: 页面状态
    """
    data_loader: Optional[CausalDataLoaderComponents] = None
    param_components: Optional[CausalParamComponents] = None
    filter_components: Optional[CausalNetworkFilterComponents] = None
    export_components: Optional[AlphaExportComponents] = None
    service: Optional[CausalService] = None
    state: CausalPageState = field(default_factory=CausalPageState)


def create_causal_page_components() -> CausalPageComponents:
    """创建因果分析页面所有组件
    
    Returns:
        CausalPageComponents 对象
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    return CausalPageComponents(
        data_loader=create_causal_data_loader_components(),
        param_components=create_causal_param_components(),
        filter_components=create_network_filter_components(),
        export_components=create_alpha_export_components(),
        service=CausalService(),
        state=CausalPageState(),
    )


def render_causal_page(
    components: CausalPageComponents,
) -> Any:
    """渲染完整的因果分析页面
    
    Args:
        components: 页面组件
        
    Returns:
        Marimo 渲染结果
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    state = components.state
    
    # 检查 PCMCI 是否可用
    if components.service and not components.service.is_pcmci_available:
        pcmci_warning = mo.callout(
            "⚠️ tigramite 库未安装，因果分析功能不可用。请运行: `pip install tigramite`",
            kind="danger",
        )
    else:
        pcmci_warning = None
    
    # 数据加载区域
    data_section = render_causal_data_loader_ui(
        components.data_loader,
        state,
    )
    
    # 参数配置区域（数据准备好后显示）
    if state.data_loaded and state.selected_variables and state.target_variable:
        param_section = mo.vstack([
            mo.md("---"),
            render_causal_param_ui(components.param_components),
        ])
    else:
        param_section = mo.callout(
            "请先加载数据并选择分析变量和目标变量",
            kind="neutral",
        )
    
    # 执行状态区域
    if state.is_running or state.result:
        execution_state = CausalExecutionState(
            is_running=state.is_running,
            progress=state.progress,
            result=state.result,
            error=state.error_message,
        )
        status_section = mo.vstack([
            mo.md("---"),
            render_causal_progress_ui(execution_state),
        ])
    else:
        status_section = None
    
    # 结果展示区域
    if state.result and state.result.success:
        results_section = mo.vstack([
            mo.md("---"),
            render_causal_results_section(
                state.result,
                state.target_variable,
                components.filter_components,
            ),
        ])
        
        # Alpha 因子区域
        target_series = None
        if state.data is not None and state.target_variable in state.data.columns:
            target_series = state.data[state.target_variable]
        
        alpha_section = mo.vstack([
            mo.md("---"),
            render_alpha_section(
                state.result,
                target_series=target_series,
                target_name=state.target_variable,
                export_components=components.export_components,
            ),
        ])
        
        # 报告区域
        if state.result.report_markdown:
            report_section = mo.vstack([
                mo.md("---"),
                render_causal_report(state.result),
            ])
        else:
            report_section = None
    else:
        results_section = None
        alpha_section = None
        report_section = None
    
    # 组装页面
    sections = [
        pcmci_warning,
        data_section,
        param_section,
        status_section,
        results_section,
        alpha_section,
        report_section,
    ]
    
    # 过滤 None
    sections = [s for s in sections if s is not None]
    
    return mo.vstack(sections, gap=2)


# ============================================================================
# 导出
# ============================================================================

__all__ = [
    # 状态类
    "CausalPageState",
    "CausalExecutionState",
    "CausalAnalysisConfig",
    # 数据加载组件
    "CausalDataLoaderComponents",
    "create_causal_data_loader_components",
    "create_variable_selection_ui",
    "update_variable_selection_components",
    "get_selected_variables",
    "render_variable_selection_ui",
    "render_causal_data_loader_ui",
    "validate_variable_selection",
    # 参数配置组件
    "CausalParamComponents",
    "create_causal_param_components",
    "get_causal_config_from_components",
    "render_causal_param_ui",
    "render_param_summary",
    # 执行和结果展示
    "render_causal_progress_ui",
    "run_causal_analysis",
    "render_causal_summary_ui",
    "render_causal_edges_table",
    "render_causal_network_chart",
    "CausalNetworkFilterComponents",
    "create_network_filter_components",
    "filter_causal_edges",
    "render_network_filter_ui",
    "render_causal_report",
    "render_causal_results_section",
    # Alpha 因子展示
    "render_alpha_correlation_stats",
    "render_alpha_time_series_chart",
    "render_alpha_distribution_chart",
    "render_alpha_target_comparison_chart",
    "render_lagged_correlation_chart",
    "AlphaExportComponents",
    "create_alpha_export_components",
    "render_alpha_export_ui",
    "export_alpha_factor",
    "render_alpha_section",
    # 页面组件
    "CausalPageComponents",
    "create_causal_page_components",
    "render_causal_page",
]
