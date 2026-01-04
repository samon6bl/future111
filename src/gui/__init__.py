"""
Visualization GUI Module

基于 Marimo 框架的量化回测可视化 GUI 界面。
提供回测、因果分析、因子管理三大功能模块的交互式界面。

使用方式:
- 应用模式: marimo run src/gui/main.py
- 编辑模式: marimo edit src/gui/main.py
- 指定端口: marimo run src/gui/main.py --port 8080 --host 0.0.0.0
"""

from __future__ import annotations

__version__ = "0.1.0"

# 导出主应用组件
from gui.app import (
    AppState,
    SidebarComponents,
    MainAppComponents,
    create_sidebar_components,
    create_main_app_components,
    render_sidebar,
    render_page_content,
    render_main_app,
    detect_database,
    connect_database,
    initialize_app,
    get_app_instance,
)

__all__ = [
    # 版本
    "__version__",
    # 状态类
    "AppState",
    # 组件类
    "SidebarComponents",
    "MainAppComponents",
    # 创建函数
    "create_sidebar_components",
    "create_main_app_components",
    # 渲染函数
    "render_sidebar",
    "render_page_content",
    "render_main_app",
    # 工具函数
    "detect_database",
    "connect_database",
    "initialize_app",
    "get_app_instance",
]
