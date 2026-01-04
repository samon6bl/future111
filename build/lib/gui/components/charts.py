"""
Charts Module

图表组件模块，提供：
- 净值曲线图
- 参数热力图
- RankIC 时间序列图
- 分布直方图
- 因果网络图
- 趋势图
- 多曲线对比图
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple, Union

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots


# ============================================================================
# 配置常量
# ============================================================================

# 默认颜色方案
DEFAULT_COLORS = [
    "#1f77b4",  # 蓝色
    "#ff7f0e",  # 橙色
    "#2ca02c",  # 绿色
    "#d62728",  # 红色
    "#9467bd",  # 紫色
    "#8c564b",  # 棕色
    "#e377c2",  # 粉色
    "#7f7f7f",  # 灰色
    "#bcbd22",  # 黄绿色
    "#17becf",  # 青色
]

# 默认图表配置
DEFAULT_LAYOUT = dict(
    template="plotly_white",
    hovermode="x unified",
    legend=dict(
        orientation="h",
        yanchor="bottom",
        y=1.02,
        xanchor="right",
        x=1
    ),
    margin=dict(l=60, r=40, t=60, b=40),
)


# ============================================================================
# 数据类
# ============================================================================

@dataclass
class ChartConfig:
    """图表配置
    
    Attributes:
        width: 图表宽度
        height: 图表高度
        title: 图表标题
        show_legend: 是否显示图例
        colors: 颜色列表
    """
    width: Optional[int] = None
    height: int = 400
    title: Optional[str] = None
    show_legend: bool = True
    colors: List[str] = None
    
    def __post_init__(self):
        if self.colors is None:
            self.colors = DEFAULT_COLORS.copy()


@dataclass
class CausalEdge:
    """因果边信息
    
    Attributes:
        source: 源节点
        target: 目标节点
        weight: 边权重（因果强度）
        lag: 滞后阶数
        p_value: p值
    """
    source: str
    target: str
    weight: float
    lag: int = 0
    p_value: float = 0.0


# ============================================================================
# 净值曲线图
# ============================================================================

def create_equity_curve(
    equity: pd.Series,
    benchmark: Optional[pd.Series] = None,
    title: str = "净值曲线",
    config: Optional[ChartConfig] = None,
) -> go.Figure:
    """创建净值曲线图
    
    Args:
        equity: 净值序列（DatetimeIndex）
        benchmark: 基准净值序列（可选）
        title: 图表标题
        config: 图表配置
        
    Returns:
        Plotly Figure 对象
    """
    cfg = config or ChartConfig()
    colors = cfg.colors
    
    fig = go.Figure()
    
    # 添加策略净值曲线
    fig.add_trace(go.Scatter(
        x=equity.index,
        y=equity.values,
        mode="lines",
        name="策略净值",
        line=dict(color=colors[0], width=2),
        hovertemplate="日期: %{x}<br>净值: %{y:.4f}<extra></extra>"
    ))
    
    # 添加基准曲线
    if benchmark is not None:
        fig.add_trace(go.Scatter(
            x=benchmark.index,
            y=benchmark.values,
            mode="lines",
            name="基准",
            line=dict(color=colors[1], width=2, dash="dash"),
            hovertemplate="日期: %{x}<br>基准: %{y:.4f}<extra></extra>"
        ))
    
    # 更新布局
    fig.update_layout(
        **DEFAULT_LAYOUT,
        title=dict(text=title or cfg.title, x=0.5),
        xaxis_title="日期",
        yaxis_title="净值",
        height=cfg.height,
        width=cfg.width,
        showlegend=cfg.show_legend,
    )
    
    return fig



# ============================================================================
# 参数热力图
# ============================================================================

def create_heatmap(
    data: pd.DataFrame,
    x_col: str,
    y_col: str,
    value_col: str,
    title: str = "参数热力图",
    config: Optional[ChartConfig] = None,
    colorscale: str = "RdYlGn",
    show_values: bool = True,
) -> go.Figure:
    """创建参数热力图
    
    Args:
        data: 数据 DataFrame，包含 x_col, y_col, value_col 列
        x_col: X 轴列名
        y_col: Y 轴列名
        value_col: 值列名
        title: 图表标题
        config: 图表配置
        colorscale: 颜色比例尺
        show_values: 是否在单元格中显示数值
        
    Returns:
        Plotly Figure 对象
    """
    cfg = config or ChartConfig()
    
    # 创建透视表
    pivot = data.pivot_table(
        values=value_col,
        index=y_col,
        columns=x_col,
        aggfunc="mean"
    )
    
    # 创建热力图
    fig = go.Figure(data=go.Heatmap(
        z=pivot.values,
        x=[str(x) for x in pivot.columns],
        y=[str(y) for y in pivot.index],
        colorscale=colorscale,
        colorbar=dict(title=value_col),
        hovertemplate=(
            f"{x_col}: %{{x}}<br>"
            f"{y_col}: %{{y}}<br>"
            f"{value_col}: %{{z:.4f}}<extra></extra>"
        ),
        text=pivot.values.round(4) if show_values else None,
        texttemplate="%{text:.3f}" if show_values else None,
        textfont=dict(size=10),
    ))
    
    # 更新布局
    fig.update_layout(
        **DEFAULT_LAYOUT,
        title=dict(text=title or cfg.title, x=0.5),
        xaxis_title=x_col,
        yaxis_title=y_col,
        height=cfg.height,
        width=cfg.width,
    )
    
    return fig


# ============================================================================
# RankIC 时间序列图
# ============================================================================

def create_rank_ic_chart(
    rank_ic_series: pd.Series,
    title: str = "RankIC 时间序列",
    config: Optional[ChartConfig] = None,
    show_mean_line: bool = True,
    show_std_band: bool = True,
) -> go.Figure:
    """创建 RankIC 时间序列图
    
    Args:
        rank_ic_series: RankIC 序列（DatetimeIndex）
        title: 图表标题
        config: 图表配置
        show_mean_line: 是否显示均值线
        show_std_band: 是否显示标准差带
        
    Returns:
        Plotly Figure 对象
    """
    cfg = config or ChartConfig()
    colors = cfg.colors
    
    fig = go.Figure()
    
    # 计算统计量
    mean_val = rank_ic_series.mean()
    std_val = rank_ic_series.std()
    
    # 添加标准差带
    if show_std_band:
        fig.add_trace(go.Scatter(
            x=list(rank_ic_series.index) + list(rank_ic_series.index[::-1]),
            y=[mean_val + std_val] * len(rank_ic_series) + [mean_val - std_val] * len(rank_ic_series),
            fill="toself",
            fillcolor="rgba(31, 119, 180, 0.1)",
            line=dict(color="rgba(255,255,255,0)"),
            name="±1 标准差",
            showlegend=True,
            hoverinfo="skip"
        ))
    
    # 添加 RankIC 柱状图（正负值不同颜色）
    positive_mask = rank_ic_series >= 0
    
    fig.add_trace(go.Bar(
        x=rank_ic_series.index[positive_mask],
        y=rank_ic_series.values[positive_mask],
        name="RankIC (正)",
        marker_color=colors[2],  # 绿色
        hovertemplate="日期: %{x}<br>RankIC: %{y:.4f}<extra></extra>"
    ))
    
    fig.add_trace(go.Bar(
        x=rank_ic_series.index[~positive_mask],
        y=rank_ic_series.values[~positive_mask],
        name="RankIC (负)",
        marker_color=colors[3],  # 红色
        hovertemplate="日期: %{x}<br>RankIC: %{y:.4f}<extra></extra>"
    ))
    
    # 添加均值线
    if show_mean_line:
        fig.add_hline(
            y=mean_val,
            line_dash="dash",
            line_color=colors[0],
            annotation_text=f"均值: {mean_val:.4f}",
            annotation_position="right"
        )
    
    # 添加零线
    fig.add_hline(y=0, line_color="gray", line_width=1)
    
    # 更新布局
    fig.update_layout(
        **DEFAULT_LAYOUT,
        title=dict(text=title or cfg.title, x=0.5),
        xaxis_title="日期",
        yaxis_title="RankIC",
        height=cfg.height,
        width=cfg.width,
        showlegend=cfg.show_legend,
        barmode="overlay",
    )
    
    return fig



# ============================================================================
# 分布直方图
# ============================================================================

def create_distribution_chart(
    values: pd.Series,
    title: str = "分布图",
    config: Optional[ChartConfig] = None,
    bins: int = 50,
    show_stats: bool = True,
    show_kde: bool = False,
) -> go.Figure:
    """创建分布直方图
    
    Args:
        values: 数值序列
        title: 图表标题
        config: 图表配置
        bins: 分箱数量
        show_stats: 是否显示统计信息
        show_kde: 是否显示核密度估计曲线
        
    Returns:
        Plotly Figure 对象
    """
    cfg = config or ChartConfig()
    colors = cfg.colors
    
    # 清理数据
    clean_values = values.dropna()
    
    fig = go.Figure()
    
    # 添加直方图
    fig.add_trace(go.Histogram(
        x=clean_values,
        nbinsx=bins,
        name="分布",
        marker_color=colors[0],
        opacity=0.7,
        hovertemplate="区间: %{x}<br>频数: %{y}<extra></extra>"
    ))
    
    # 计算统计量
    mean_val = clean_values.mean()
    median_val = clean_values.median()
    std_val = clean_values.std()
    
    # 添加均值线
    if show_stats:
        fig.add_vline(
            x=mean_val,
            line_dash="dash",
            line_color=colors[3],  # 红色
            annotation_text=f"均值: {mean_val:.4f}",
            annotation_position="top"
        )
        
        fig.add_vline(
            x=median_val,
            line_dash="dot",
            line_color=colors[2],  # 绿色
            annotation_text=f"中位数: {median_val:.4f}",
            annotation_position="bottom"
        )
    
    # 构建统计信息文本
    stats_text = (
        f"样本数: {len(clean_values)}<br>"
        f"均值: {mean_val:.4f}<br>"
        f"中位数: {median_val:.4f}<br>"
        f"标准差: {std_val:.4f}<br>"
        f"最小值: {clean_values.min():.4f}<br>"
        f"最大值: {clean_values.max():.4f}"
    )
    
    # 更新布局
    layout_updates = {
        **DEFAULT_LAYOUT,
        "title": dict(text=title or cfg.title, x=0.5),
        "xaxis_title": "值",
        "yaxis_title": "频数",
        "height": cfg.height,
        "width": cfg.width,
        "showlegend": False,
    }
    
    # 添加统计信息注释
    if show_stats:
        layout_updates["annotations"] = [
            dict(
                x=0.98,
                y=0.98,
                xref="paper",
                yref="paper",
                text=stats_text,
                showarrow=False,
                font=dict(size=10),
                align="right",
                bgcolor="rgba(255,255,255,0.8)",
                bordercolor="gray",
                borderwidth=1,
                borderpad=4,
            )
        ]
    
    fig.update_layout(**layout_updates)
    
    return fig



# ============================================================================
# 因果网络图
# ============================================================================

def create_causal_network(
    edges: List[Union[CausalEdge, Dict[str, Any]]],
    nodes: Optional[List[str]] = None,
    title: str = "因果网络图",
    config: Optional[ChartConfig] = None,
    node_size_range: Tuple[int, int] = (20, 50),
    edge_width_range: Tuple[float, float] = (1.0, 5.0),
) -> go.Figure:
    """创建因果网络图
    
    Args:
        edges: 边列表，每个边包含 source, target, weight, lag
        nodes: 节点列表（可选，自动从边中提取）
        title: 图表标题
        config: 图表配置
        node_size_range: 节点大小范围 (min, max)
        edge_width_range: 边宽度范围 (min, max)
        
    Returns:
        Plotly Figure 对象
    """
    cfg = config or ChartConfig()
    colors = cfg.colors
    
    # 标准化边数据
    normalized_edges = []
    for edge in edges:
        if isinstance(edge, dict):
            normalized_edges.append(CausalEdge(
                source=edge.get("source", edge.get("cause", "")),
                target=edge.get("target", edge.get("effect", "")),
                weight=edge.get("weight", edge.get("strength", 1.0)),
                lag=edge.get("lag", 0),
                p_value=edge.get("p_value", 0.0),
            ))
        else:
            normalized_edges.append(edge)
    
    # 提取节点
    if nodes is None:
        node_set = set()
        for edge in normalized_edges:
            node_set.add(edge.source)
            node_set.add(edge.target)
        nodes = sorted(list(node_set))
    
    if not nodes:
        # 返回空图
        fig = go.Figure()
        fig.update_layout(
            title=dict(text=title, x=0.5),
            annotations=[dict(
                text="无因果关系数据",
                xref="paper", yref="paper",
                x=0.5, y=0.5, showarrow=False
            )]
        )
        return fig
    
    # 计算节点位置（圆形布局）
    n_nodes = len(nodes)
    node_positions = {}
    for i, node in enumerate(nodes):
        angle = 2 * np.pi * i / n_nodes
        node_positions[node] = (np.cos(angle), np.sin(angle))
    
    # 计算节点重要性（入度 + 出度）
    node_importance = {node: 0 for node in nodes}
    for edge in normalized_edges:
        node_importance[edge.source] = node_importance.get(edge.source, 0) + abs(edge.weight)
        node_importance[edge.target] = node_importance.get(edge.target, 0) + abs(edge.weight)
    
    # 归一化节点大小
    max_importance = max(node_importance.values()) if node_importance else 1
    min_importance = min(node_importance.values()) if node_importance else 0
    importance_range = max_importance - min_importance if max_importance != min_importance else 1
    
    node_sizes = []
    for node in nodes:
        normalized = (node_importance[node] - min_importance) / importance_range
        size = node_size_range[0] + normalized * (node_size_range[1] - node_size_range[0])
        node_sizes.append(size)
    
    fig = go.Figure()
    
    # 绘制边
    max_weight = max(abs(e.weight) for e in normalized_edges) if normalized_edges else 1
    min_weight = min(abs(e.weight) for e in normalized_edges) if normalized_edges else 0
    weight_range = max_weight - min_weight if max_weight != min_weight else 1
    
    for edge in normalized_edges:
        x0, y0 = node_positions.get(edge.source, (0, 0))
        x1, y1 = node_positions.get(edge.target, (0, 0))
        
        # 计算边宽度
        normalized_weight = (abs(edge.weight) - min_weight) / weight_range
        width = edge_width_range[0] + normalized_weight * (edge_width_range[1] - edge_width_range[0])
        
        # 边颜色：正相关为蓝色，负相关为红色
        edge_color = colors[0] if edge.weight >= 0 else colors[3]
        
        # 计算箭头位置（在目标节点附近）
        dx = x1 - x0
        dy = y1 - y0
        length = np.sqrt(dx**2 + dy**2)
        if length > 0:
            # 缩短边以避免覆盖节点
            shrink = 0.15
            x0_adj = x0 + dx * shrink
            y0_adj = y0 + dy * shrink
            x1_adj = x1 - dx * shrink
            y1_adj = y1 - dy * shrink
        else:
            x0_adj, y0_adj = x0, y0
            x1_adj, y1_adj = x1, y1
        
        # 添加边线
        fig.add_trace(go.Scatter(
            x=[x0_adj, x1_adj],
            y=[y0_adj, y1_adj],
            mode="lines",
            line=dict(color=edge_color, width=width),
            hoverinfo="text",
            hovertext=f"{edge.source} → {edge.target}<br>强度: {edge.weight:.4f}<br>滞后: {edge.lag}<br>p值: {edge.p_value:.4f}",
            showlegend=False,
        ))
        
        # 添加箭头（使用注释）
        fig.add_annotation(
            x=x1_adj,
            y=y1_adj,
            ax=x0_adj,
            ay=y0_adj,
            xref="x",
            yref="y",
            axref="x",
            ayref="y",
            showarrow=True,
            arrowhead=2,
            arrowsize=1.5,
            arrowwidth=width,
            arrowcolor=edge_color,
            opacity=0.7,
        )
    
    # 绘制节点
    node_x = [node_positions[node][0] for node in nodes]
    node_y = [node_positions[node][1] for node in nodes]
    
    fig.add_trace(go.Scatter(
        x=node_x,
        y=node_y,
        mode="markers+text",
        marker=dict(
            size=node_sizes,
            color=colors[0],
            line=dict(color="white", width=2),
        ),
        text=nodes,
        textposition="top center",
        hoverinfo="text",
        hovertext=[f"{node}<br>重要性: {node_importance[node]:.4f}" for node in nodes],
        showlegend=False,
    ))
    
    # 更新布局 - 因果网络使用 closest 模式
    layout = {k: v for k, v in DEFAULT_LAYOUT.items() if k != "hovermode"}
    fig.update_layout(
        **layout,
        title=dict(text=title or cfg.title, x=0.5),
        height=cfg.height,
        width=cfg.width,
        xaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
        yaxis=dict(showgrid=False, zeroline=False, showticklabels=False, scaleanchor="x"),
        hovermode="closest",
    )
    
    return fig



# ============================================================================
# 趋势图
# ============================================================================

def create_trend_chart(
    data: pd.DataFrame,
    x_col: str,
    y_cols: List[str],
    title: str = "趋势图",
    config: Optional[ChartConfig] = None,
    y_labels: Optional[Dict[str, str]] = None,
    show_markers: bool = True,
) -> go.Figure:
    """创建趋势图
    
    显示指标随时间变化的趋势。
    
    Args:
        data: 数据 DataFrame
        x_col: X 轴列名（通常是时间）
        y_cols: Y 轴列名列表（要显示的指标）
        title: 图表标题
        config: 图表配置
        y_labels: Y 轴标签映射 {列名: 显示名称}
        show_markers: 是否显示数据点标记
        
    Returns:
        Plotly Figure 对象
    """
    cfg = config or ChartConfig()
    colors = cfg.colors
    y_labels = y_labels or {}
    
    fig = go.Figure()
    
    for i, col in enumerate(y_cols):
        if col not in data.columns:
            continue
        
        label = y_labels.get(col, col)
        color = colors[i % len(colors)]
        
        fig.add_trace(go.Scatter(
            x=data[x_col],
            y=data[col],
            mode="lines+markers" if show_markers else "lines",
            name=label,
            line=dict(color=color, width=2),
            marker=dict(size=6) if show_markers else None,
            hovertemplate=f"{label}: %{{y:.4f}}<br>%{{x}}<extra></extra>"
        ))
    
    # 更新布局
    fig.update_layout(
        **DEFAULT_LAYOUT,
        title=dict(text=title or cfg.title, x=0.5),
        xaxis_title=x_col,
        yaxis_title="值",
        height=cfg.height,
        width=cfg.width,
        showlegend=cfg.show_legend,
    )
    
    return fig


def create_metric_trend_chart(
    records: List[Dict[str, Any]],
    metrics: List[str],
    timestamp_key: str = "timestamp",
    title: str = "指标趋势",
    config: Optional[ChartConfig] = None,
) -> go.Figure:
    """创建指标趋势图（从记录列表）
    
    Args:
        records: 记录列表，每条记录包含时间戳和指标值
        metrics: 要显示的指标列表
        timestamp_key: 时间戳字段名
        title: 图表标题
        config: 图表配置
        
    Returns:
        Plotly Figure 对象
    """
    if not records:
        fig = go.Figure()
        fig.update_layout(
            title=dict(text=title, x=0.5),
            annotations=[dict(
                text="无数据",
                xref="paper", yref="paper",
                x=0.5, y=0.5, showarrow=False
            )]
        )
        return fig
    
    # 转换为 DataFrame
    df = pd.DataFrame(records)
    
    # 确保时间戳列存在
    if timestamp_key not in df.columns:
        # 使用索引作为 X 轴
        df[timestamp_key] = range(len(df))
    
    # 过滤存在的指标列
    valid_metrics = [m for m in metrics if m in df.columns]
    
    if not valid_metrics:
        fig = go.Figure()
        fig.update_layout(
            title=dict(text=title, x=0.5),
            annotations=[dict(
                text="无有效指标数据",
                xref="paper", yref="paper",
                x=0.5, y=0.5, showarrow=False
            )]
        )
        return fig
    
    return create_trend_chart(
        data=df,
        x_col=timestamp_key,
        y_cols=valid_metrics,
        title=title,
        config=config,
    )



# ============================================================================
# 多曲线对比图
# ============================================================================

def create_multi_curve_chart(
    curves: Dict[str, pd.Series],
    title: str = "多曲线对比",
    config: Optional[ChartConfig] = None,
    normalize: bool = False,
    y_label: str = "值",
) -> go.Figure:
    """创建多曲线对比图
    
    支持多组数据叠加显示。
    
    Args:
        curves: 曲线字典 {名称: 数据序列}
        title: 图表标题
        config: 图表配置
        normalize: 是否归一化（起始值为1）
        y_label: Y 轴标签
        
    Returns:
        Plotly Figure 对象
    """
    cfg = config or ChartConfig()
    colors = cfg.colors
    
    fig = go.Figure()
    
    for i, (name, series) in enumerate(curves.items()):
        if series is None or len(series) == 0:
            continue
        
        # 归一化处理
        if normalize and len(series) > 0:
            first_valid = series.dropna().iloc[0] if len(series.dropna()) > 0 else 1
            if first_valid != 0:
                series = series / first_valid
            else:
                series = series.copy()
        
        color = colors[i % len(colors)]
        
        fig.add_trace(go.Scatter(
            x=series.index,
            y=series.values,
            mode="lines",
            name=name,
            line=dict(color=color, width=2),
            hovertemplate=f"{name}<br>%{{x}}<br>值: %{{y:.4f}}<extra></extra>"
        ))
    
    # 更新布局
    fig.update_layout(
        **DEFAULT_LAYOUT,
        title=dict(text=title or cfg.title, x=0.5),
        xaxis_title="日期",
        yaxis_title=y_label,
        height=cfg.height,
        width=cfg.width,
        showlegend=cfg.show_legend,
    )
    
    return fig


def create_rank_ic_comparison_chart(
    rank_ic_curves: Dict[str, pd.Series],
    title: str = "RankIC 对比",
    config: Optional[ChartConfig] = None,
) -> go.Figure:
    """创建 RankIC 多曲线对比图
    
    专门用于对比多个参数组合的 RankIC 曲线。
    
    Args:
        rank_ic_curves: RankIC 曲线字典 {参数组合名称: RankIC 序列}
        title: 图表标题
        config: 图表配置
        
    Returns:
        Plotly Figure 对象
    """
    cfg = config or ChartConfig()
    colors = cfg.colors
    
    fig = go.Figure()
    
    # 添加零线
    fig.add_hline(y=0, line_color="gray", line_width=1, line_dash="dash")
    
    for i, (name, series) in enumerate(rank_ic_curves.items()):
        if series is None or len(series) == 0:
            continue
        
        color = colors[i % len(colors)]
        mean_val = series.mean()
        
        fig.add_trace(go.Scatter(
            x=series.index,
            y=series.values,
            mode="lines",
            name=f"{name} (均值: {mean_val:.4f})",
            line=dict(color=color, width=1.5),
            hovertemplate=f"{name}<br>%{{x}}<br>RankIC: %{{y:.4f}}<extra></extra>"
        ))
    
    # 更新布局
    fig.update_layout(
        **DEFAULT_LAYOUT,
        title=dict(text=title or cfg.title, x=0.5),
        xaxis_title="日期",
        yaxis_title="RankIC",
        height=cfg.height,
        width=cfg.width,
        showlegend=cfg.show_legend,
    )
    
    return fig



# ============================================================================
# 辅助函数
# ============================================================================

def create_empty_chart(
    message: str = "无数据",
    title: Optional[str] = None,
    config: Optional[ChartConfig] = None,
) -> go.Figure:
    """创建空图表（用于无数据时显示）
    
    Args:
        message: 显示的消息
        title: 图表标题
        config: 图表配置
        
    Returns:
        Plotly Figure 对象
    """
    cfg = config or ChartConfig()
    
    fig = go.Figure()
    fig.update_layout(
        title=dict(text=title or "", x=0.5),
        height=cfg.height,
        width=cfg.width,
        annotations=[dict(
            text=message,
            xref="paper",
            yref="paper",
            x=0.5,
            y=0.5,
            showarrow=False,
            font=dict(size=16, color="gray")
        )],
        xaxis=dict(showgrid=False, showticklabels=False, zeroline=False),
        yaxis=dict(showgrid=False, showticklabels=False, zeroline=False),
    )
    
    return fig


def validate_chart_data(
    data: Union[pd.Series, pd.DataFrame, List, Dict],
    min_length: int = 1,
) -> Tuple[bool, str]:
    """验证图表数据
    
    Args:
        data: 要验证的数据
        min_length: 最小数据长度
        
    Returns:
        (是否有效, 错误消息)
    """
    if data is None:
        return False, "数据为空"
    
    if isinstance(data, (pd.Series, pd.DataFrame)):
        if len(data) < min_length:
            return False, f"数据长度不足: {len(data)} < {min_length}"
        if data.empty:
            return False, "数据为空"
    elif isinstance(data, (list, dict)):
        if len(data) < min_length:
            return False, f"数据长度不足: {len(data)} < {min_length}"
    else:
        return False, f"不支持的数据类型: {type(data)}"
    
    return True, ""


# ============================================================================
# 导出
# ============================================================================

__all__ = [
    # 配置类
    "ChartConfig",
    "CausalEdge",
    # 净值曲线
    "create_equity_curve",
    # 热力图
    "create_heatmap",
    # RankIC 图表
    "create_rank_ic_chart",
    "create_rank_ic_comparison_chart",
    # 分布图
    "create_distribution_chart",
    # 因果网络
    "create_causal_network",
    # 趋势图
    "create_trend_chart",
    "create_metric_trend_chart",
    # 多曲线对比
    "create_multi_curve_chart",
    # 辅助函数
    "create_empty_chart",
    "validate_chart_data",
    # 常量
    "DEFAULT_COLORS",
    "DEFAULT_LAYOUT",
]
