"""
Causal Network Builder

因果网络构建器，将稳定因果边构建为NetworkX有向图并可视化。

Requirements:
- 5.1: 构建NetworkX有向图
- 5.2: 按因果强度设置边的宽度
- 5.3: 在边上标注滞后阶数和因果强度
- 5.4: 支持将因果网络图保存为PNG文件
- 5.5: 无稳定因果边时跳过可视化并提示用户
"""

from __future__ import annotations

from typing import Optional, List, Any
import io
import base64

from .models import (
    CausalNetworkConfig,
    StableCausalEdge,
)


class CausalNetworkBuilder:
    """
    因果网络构建器
    
    将稳定因果边构建为NetworkX有向图并可视化。
    
    通过以下步骤构建和可视化因果网络：
    1. 从稳定因果边列表构建NetworkX有向图
    2. 为每条边设置lag、strength、freq属性
    3. 按因果强度设置边宽度进行可视化
    4. 支持保存为PNG或返回Base64编码
    
    Usage:
        builder = CausalNetworkBuilder()
        graph = builder.build_graph(stable_edges)
        base64_img = builder.visualize(graph)
        
        # 保存为PNG文件
        builder.visualize(graph, save_path="causal_network.png")
        
        # 使用自定义配置
        config = CausalNetworkConfig(node_size=4000, edge_width_scale=8.0)
        builder = CausalNetworkBuilder(config)
    
    Attributes:
        config: 因果网络配置
    """
    
    def __init__(self, config: Optional[CausalNetworkConfig] = None):
        """
        初始化因果网络构建器
        
        Args:
            config: 因果网络配置，包含节点大小、颜色、边宽度缩放等参数
        """
        self.config = config or CausalNetworkConfig()
    
    def build_graph(self, stable_edges: List[StableCausalEdge]) -> Any:
        """
        构建因果网络图
        
        从稳定因果边列表构建NetworkX有向图，为每条边设置：
        - lag: 滞后阶数
        - strength: 平均因果强度
        - freq: 出现频率
        
        Args:
            stable_edges: 稳定因果边列表
            
        Returns:
            nx.DiGraph: NetworkX有向图，如果没有稳定边则返回空图
        """
        import networkx as nx
        
        G = nx.DiGraph()
        
        for edge in stable_edges:
            # 添加有向边，设置属性
            G.add_edge(
                edge.cause,
                edge.effect,
                lag=edge.lag,
                strength=edge.avg_strength,
                freq=edge.occurrence_freq,
            )
        
        return G
    
    def visualize(
        self,
        graph: Any,
        title: str = "期货因果网络",
        save_path: Optional[str] = None,
    ) -> Optional[str]:
        """
        可视化因果网络
        
        按因果强度设置边宽度，在边上标注滞后阶数和因果强度。
        支持保存为PNG文件或返回Base64编码的图片。
        
        Args:
            graph: NetworkX有向图
            title: 图标题
            save_path: 保存路径，如果提供则保存为PNG文件
            
        Returns:
            Optional[str]: Base64编码的图片（如果不保存文件），
                          如果图为空或保存文件则返回None
        """
        import matplotlib
        matplotlib.use('Agg')  # Use non-interactive backend
        import matplotlib.pyplot as plt
        
        # 设置中文字体支持
        matplotlib.rcParams['font.sans-serif'] = ['SimHei', 'DejaVu Sans', 'Arial']
        matplotlib.rcParams['axes.unicode_minus'] = False
        
        # 检查图是否为空
        if graph is None or len(graph.nodes) == 0:
            return None
        
        import networkx as nx
        
        fig, ax = plt.subplots(figsize=self.config.figsize)
        
        # 使用spring布局
        pos = nx.spring_layout(graph, k=3, seed=42)
        
        # 绘制节点
        nx.draw_networkx_nodes(
            graph, pos,
            node_size=self.config.node_size,
            node_color=self.config.node_color,
            alpha=0.8,
            ax=ax,
        )
        
        # 绘制边（按强度设置宽度）
        edges = list(graph.edges(data=True))
        if edges:
            edge_widths = [
                max(0.5, abs(d.get('strength', 0.5)) * self.config.edge_width_scale)
                for (u, v, d) in edges
            ]
            nx.draw_networkx_edges(
                graph, pos,
                width=edge_widths,
                alpha=0.6,
                arrowstyle='->',
                arrowsize=20,
                ax=ax,
                connectionstyle='arc3,rad=0.1',  # 添加弧度避免重叠
            )
        
        # 绘制节点标签
        nx.draw_networkx_labels(
            graph, pos,
            font_size=self.config.font_size,
            font_weight='bold',
            ax=ax,
        )
        
        # 绘制边属性标签（滞后阶数和因果强度）
        if edges:
            edge_labels = {
                (u, v): f"lag={d.get('lag', 0)}\nstr={d.get('strength', 0):.3f}"
                for (u, v, d) in edges
            }
            nx.draw_networkx_edge_labels(
                graph, pos, edge_labels,
                font_size=max(8, self.config.font_size - 2),
                ax=ax,
            )
        
        ax.set_title(title, fontsize=16)
        ax.axis('off')
        
        plt.tight_layout()
        
        if save_path:
            plt.savefig(save_path, dpi=300, bbox_inches='tight')
            plt.close(fig)
            return None
        else:
            # 返回Base64编码
            buf = io.BytesIO()
            plt.savefig(buf, format='png', dpi=150, bbox_inches='tight')
            plt.close(fig)
            buf.seek(0)
            return base64.b64encode(buf.read()).decode('utf-8')
    
    def get_graph_statistics(self, graph: Any) -> dict:
        """
        获取因果网络统计信息
        
        Args:
            graph: NetworkX有向图
            
        Returns:
            dict: 包含节点数、边数、平均强度等统计信息
        """
        if graph is None or len(graph.nodes) == 0:
            return {
                'node_count': 0,
                'edge_count': 0,
                'avg_strength': 0.0,
                'avg_lag': 0.0,
                'density': 0.0,
            }
        
        import networkx as nx
        
        edges = list(graph.edges(data=True))
        strengths = [abs(d.get('strength', 0)) for (u, v, d) in edges]
        lags = [d.get('lag', 0) for (u, v, d) in edges]
        
        return {
            'node_count': len(graph.nodes),
            'edge_count': len(edges),
            'avg_strength': sum(strengths) / len(strengths) if strengths else 0.0,
            'avg_lag': sum(lags) / len(lags) if lags else 0.0,
            'density': nx.density(graph),
        }
    
    def get_node_importance(self, graph: Any) -> dict:
        """
        计算节点重要性（基于入度和出度）
        
        Args:
            graph: NetworkX有向图
            
        Returns:
            dict: 节点名 -> 重要性得分的映射
        """
        if graph is None or len(graph.nodes) == 0:
            return {}
        
        import networkx as nx
        
        importance = {}
        for node in graph.nodes:
            in_degree = graph.in_degree(node)
            out_degree = graph.out_degree(node)
            # 重要性 = 入度 + 出度（作为因果关系的参与度）
            importance[node] = in_degree + out_degree
        
        return importance
    
    def filter_edges_by_strength(
        self,
        stable_edges: List[StableCausalEdge],
        min_strength: float = 0.0,
    ) -> List[StableCausalEdge]:
        """
        按因果强度筛选边
        
        Args:
            stable_edges: 稳定因果边列表
            min_strength: 最小因果强度阈值
            
        Returns:
            List[StableCausalEdge]: 筛选后的稳定因果边列表
        """
        return [
            edge for edge in stable_edges
            if abs(edge.avg_strength) >= min_strength
        ]
    
    def get_edges_to_target(
        self,
        graph: Any,
        target: str,
    ) -> List[tuple]:
        """
        获取指向目标节点的所有边
        
        Args:
            graph: NetworkX有向图
            target: 目标节点名
            
        Returns:
            List[tuple]: (source, target, data) 元组列表
        """
        if graph is None or target not in graph.nodes:
            return []
        
        return [
            (u, v, d) for u, v, d in graph.edges(data=True)
            if v == target
        ]
