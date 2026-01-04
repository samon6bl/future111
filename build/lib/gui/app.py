"""
Visualization GUI Main Application

基于 Marimo 框架的量化回测可视化 GUI 主入口。
提供回测、因果分析、因子管理三大功能模块的交互式界面。

使用方式:
- 应用模式: marimo run src/gui/app.py
- 编辑模式: marimo edit src/gui/app.py
- 指定端口: marimo run src/gui/app.py --port 8080
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Optional

# 确保 src 目录在 Python 路径中
src_path = Path(__file__).parent.parent
if str(src_path) not in sys.path:
    sys.path.insert(0, str(src_path))

try:
    import marimo as mo
    HAS_MARIMO = True
except ImportError:
    HAS_MARIMO = False
    mo = None

from gui.utils.config import (
    AppConfig,
    load_config,
    save_config,
)


# ============================================================================
# 应用全局状态
# ============================================================================

@dataclass
class AppState:
    """应用全局状态
    
    Attributes:
        config: 应用配置
        current_tab: 当前选中的标签页
        sidebar_collapsed: 侧边栏是否折叠
        db_connected: 数据库是否已连接
        db_path: 数据库路径
        error_message: 全局错误消息
        info_message: 全局信息消息
    """
    config: AppConfig = field(default_factory=AppConfig)
    current_tab: str = "backtest"
    sidebar_collapsed: bool = False
    db_connected: bool = False
    db_path: str = ""
    error_message: str = ""
    info_message: str = ""


# ============================================================================
# 侧边栏组件
# ============================================================================

@dataclass
class SidebarComponents:
    """侧边栏组件集合
    
    Attributes:
        db_path_input: 数据库路径输入
        connect_button: 连接按钮
        init_cash_input: 默认初始资金
        fees_input: 默认手续费率
        slippage_input: 默认滑点
        save_config_button: 保存配置按钮
    """
    db_path_input: Any = None
    connect_button: Any = None
    init_cash_input: Any = None
    fees_input: Any = None
    slippage_input: Any = None
    save_config_button: Any = None


def create_sidebar_components(config: AppConfig) -> SidebarComponents:
    """创建侧边栏组件
    
    Args:
        config: 应用配置
        
    Returns:
        SidebarComponents 对象
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    return SidebarComponents(
        db_path_input=mo.ui.text(
            value=config.factor_db_path,
            placeholder="factors.db",
            label="因子数据库路径",
            full_width=True,
        ),
        connect_button=mo.ui.button(
            label="🔗 连接数据库",
            kind="neutral",
        ),
        init_cash_input=mo.ui.number(
            value=config.default_init_cash,
            start=1000.0,
            stop=100000000.0,
            step=10000.0,
            label="默认初始资金",
        ),
        fees_input=mo.ui.number(
            value=config.default_fees,
            start=0.0,
            stop=0.1,
            step=0.0001,
            label="默认手续费率",
        ),
        slippage_input=mo.ui.number(
            value=config.default_slippage,
            start=0.0,
            stop=0.1,
            step=0.0001,
            label="默认滑点",
        ),
        save_config_button=mo.ui.button(
            label="💾 保存配置",
            kind="success",
        ),
    )


def render_sidebar(
    components: SidebarComponents,
    state: AppState,
) -> Any:
    """渲染侧边栏
    
    Args:
        components: 侧边栏组件
        state: 应用状态
        
    Returns:
        Marimo 渲染结果
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    # 数据库连接状态
    if state.db_connected:
        db_status = mo.callout(
            f"✅ 已连接: {state.db_path}",
            kind="success",
        )
    else:
        db_status = mo.callout(
            "⚠️ 未连接数据库",
            kind="warn",
        )
    
    # 数据库配置区域
    db_section = mo.vstack([
        mo.md("### 📁 数据库"),
        components.db_path_input,
        components.connect_button,
        db_status,
    ], gap=1)
    
    # 默认配置区域
    config_section = mo.vstack([
        mo.md("### ⚙️ 默认配置"),
        components.init_cash_input,
        components.fees_input,
        components.slippage_input,
        components.save_config_button,
    ], gap=1)
    
    # 应用信息
    info_section = mo.vstack([
        mo.md("### ℹ️ 关于"),
        mo.md("**VBT Backtest GUI**"),
        mo.md("_量化回测可视化工具_"),
        mo.md("v0.1.0"),
    ], gap=0.5)
    
    return mo.vstack([
        mo.md("# 🎯 设置"),
        mo.md("---"),
        db_section,
        mo.md("---"),
        config_section,
        mo.md("---"),
        info_section,
    ], gap=1)


# ============================================================================
# 数据库检测和连接
# ============================================================================

def detect_database(config: AppConfig) -> tuple[bool, str]:
    """检测数据库是否存在
    
    Args:
        config: 应用配置
        
    Returns:
        (是否存在, 数据库路径)
    """
    db_path = config.factor_db_path
    
    # 检查配置的路径
    if os.path.exists(db_path):
        return True, db_path
    
    # 检查常见位置
    common_paths = [
        "factors.db",
        "./factors.db",
        "../factors.db",
        "data/factors.db",
        "./data/factors.db",
    ]
    
    for path in common_paths:
        if os.path.exists(path):
            return True, path
    
    return False, db_path


def connect_database(db_path: str) -> tuple[bool, str]:
    """连接数据库
    
    Args:
        db_path: 数据库路径
        
    Returns:
        (是否成功, 消息)
    """
    try:
        # 尝试导入因子管理模块
        from factor_management import FactorManagementSystem
        
        # 创建系统实例（会自动创建数据库）
        system = FactorManagementSystem(db_path)
        
        return True, f"成功连接到数据库: {db_path}"
    except ImportError:
        return False, "factor_management 模块未安装"
    except Exception as e:
        return False, f"连接失败: {str(e)}"


# ============================================================================
# 主应用组件
# ============================================================================

@dataclass
class MainAppComponents:
    """主应用组件集合
    
    Attributes:
        tabs: 顶部标签导航
        sidebar_components: 侧边栏组件
        backtest_components: 回测页面组件
        causal_components: 因果分析页面组件
        factor_components: 因子管理页面组件
    """
    tabs: Any = None
    sidebar_components: Optional[SidebarComponents] = None
    backtest_components: Any = None
    causal_components: Any = None
    factor_components: Any = None


def create_main_app_components(config: AppConfig) -> MainAppComponents:
    """创建主应用组件
    
    Args:
        config: 应用配置
        
    Returns:
        MainAppComponents 对象
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    # 创建标签导航
    tabs = mo.ui.tabs({
        "backtest": "📈 回测分析",
        "causal": "🔗 因果分析",
        "factors": "📊 因子管理",
    })
    
    return MainAppComponents(
        tabs=tabs,
        sidebar_components=create_sidebar_components(config),
        backtest_components=None,  # 延迟加载
        causal_components=None,    # 延迟加载
        factor_components=None,    # 延迟加载
    )


def get_or_create_page_components(
    app_components: MainAppComponents,
    tab_name: str,
    state: AppState,
):
    """获取或创建页面组件（延迟加载）
    
    Args:
        app_components: 主应用组件
        tab_name: 标签名称
        state: 应用状态
        
    Returns:
        页面组件
    """
    if tab_name == "backtest":
        if app_components.backtest_components is None:
            from gui.pages.backtest import create_backtest_page_components
            app_components.backtest_components = create_backtest_page_components()
        return app_components.backtest_components
    
    elif tab_name == "causal":
        if app_components.causal_components is None:
            from gui.pages.causal import create_causal_page_components
            app_components.causal_components = create_causal_page_components()
        return app_components.causal_components
    
    elif tab_name == "factors":
        if app_components.factor_components is None:
            from gui.pages.factors import (
                create_factor_page_components,
                FactorPageState,
            )
            from gui.services.factor_service import FactorService
            
            # 创建因子服务
            try:
                service = FactorService(state.config.factor_db_path)
                categories = service.list_categories()
            except Exception:
                categories = []
            
            app_components.factor_components = {
                "components": create_factor_page_components(categories),
                "state": FactorPageState(),
                "service": service if 'service' in dir() else None,
            }
        return app_components.factor_components
    
    return None


def render_page_content(
    app_components: MainAppComponents,
    tab_name: str,
    state: AppState,
) -> Any:
    """渲染页面内容
    
    Args:
        app_components: 主应用组件
        tab_name: 标签名称
        state: 应用状态
        
    Returns:
        Marimo 渲染结果
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    if tab_name == "backtest":
        page_components = get_or_create_page_components(app_components, tab_name, state)
        if page_components:
            from gui.pages.backtest import render_backtest_page
            return render_backtest_page(page_components)
        return mo.callout("回测模块加载失败", kind="danger")
    
    elif tab_name == "causal":
        page_components = get_or_create_page_components(app_components, tab_name, state)
        if page_components:
            from gui.pages.causal import render_causal_page
            return render_causal_page(page_components)
        return mo.callout("因果分析模块加载失败", kind="danger")
    
    elif tab_name == "factors":
        page_data = get_or_create_page_components(app_components, tab_name, state)
        if page_data:
            from gui.pages.factors import render_factor_page
            return render_factor_page(
                page_data["state"],
                page_data["components"],
                page_data.get("service"),
            )
        return mo.callout("因子管理模块加载失败", kind="danger")
    
    return mo.callout("未知页面", kind="warn")


def render_main_app(
    app_components: MainAppComponents,
    state: AppState,
) -> Any:
    """渲染主应用
    
    Args:
        app_components: 主应用组件
        state: 应用状态
        
    Returns:
        Marimo 渲染结果
    """
    if not HAS_MARIMO:
        raise ImportError("marimo is required for UI components")
    
    # 全局消息
    messages = []
    if state.error_message:
        messages.append(mo.callout(state.error_message, kind="danger"))
    if state.info_message:
        messages.append(mo.callout(state.info_message, kind="info"))
    
    # 标题
    header = mo.md("# 📊 VBT Backtest GUI")
    
    # 标签导航
    tabs = app_components.tabs
    
    # 当前标签页内容
    current_tab = tabs.value if tabs else "backtest"
    page_content = render_page_content(app_components, current_tab, state)
    
    # 主内容区域
    main_content = mo.vstack([
        header,
        *messages,
        tabs,
        mo.md("---"),
        page_content,
    ], gap=1)
    
    # 侧边栏
    sidebar_content = render_sidebar(
        app_components.sidebar_components,
        state,
    )
    
    # 使用 sidebar 布局
    return mo.sidebar(
        sidebar_content,
        main_content,
    )


# ============================================================================
# Marimo 应用入口
# ============================================================================

# 全局状态和组件（在 Marimo 中会被 reactive cell 管理）
_app_config: Optional[AppConfig] = None
_app_state: Optional[AppState] = None
_app_components: Optional[MainAppComponents] = None


def initialize_app() -> tuple[AppConfig, AppState, MainAppComponents]:
    """初始化应用
    
    Returns:
        (配置, 状态, 组件)
    """
    global _app_config, _app_state, _app_components
    
    # 加载配置
    config = load_config()
    
    # 检测数据库
    db_exists, db_path = detect_database(config)
    
    # 创建状态
    state = AppState(
        config=config,
        db_connected=db_exists,
        db_path=db_path if db_exists else config.factor_db_path,
    )
    
    # 如果数据库存在，尝试连接
    if db_exists:
        success, message = connect_database(db_path)
        state.db_connected = success
        if not success:
            state.error_message = message
    
    # 创建组件
    components = create_main_app_components(config)
    
    _app_config = config
    _app_state = state
    _app_components = components
    
    return config, state, components


def get_app_instance() -> tuple[AppConfig, AppState, MainAppComponents]:
    """获取应用实例
    
    Returns:
        (配置, 状态, 组件)
    """
    global _app_config, _app_state, _app_components
    
    if _app_config is None or _app_state is None or _app_components is None:
        return initialize_app()
    
    return _app_config, _app_state, _app_components


# ============================================================================
# 导出
# ============================================================================

__all__ = [
    # 状态类
    "AppState",
    # 组件类
    "SidebarComponents",
    "MainAppComponents",
    # 创建函数
    "create_sidebar_components",
    "create_main_app_components",
    "get_or_create_page_components",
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


# ============================================================================
# Marimo 应用主入口
# ============================================================================

def main():
    """主入口函数
    
    用于在非 Marimo 环境下测试或作为模块导入时使用。
    """
    if not HAS_MARIMO:
        print("Error: marimo is required to run this application.")
        print("Install with: pip install marimo")
        return
    
    config, state, components = initialize_app()
    print(f"Application initialized with config: {config}")
    print(f"Database connected: {state.db_connected}")
    print(f"Database path: {state.db_path}")


if __name__ == "__main__":
    main()
