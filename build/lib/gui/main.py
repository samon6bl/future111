"""
VBT Backtest GUI - Marimo Application

量化回测可视化 GUI 主应用入口。

使用方式:
- 应用模式: marimo run src/gui/main.py
- 编辑模式: marimo edit src/gui/main.py
- 指定端口: marimo run src/gui/main.py --port 8080 --host 0.0.0.0
"""

import marimo

__generated_with = "0.10.0"
app = marimo.App(width="full")


@app.cell
def _imports():
    """导入依赖"""
    import marimo as mo
    import os
    import sys
    from pathlib import Path
    
    # 确保 src 目录在 Python 路径中
    src_path = Path(__file__).parent.parent
    if str(src_path) not in sys.path:
        sys.path.insert(0, str(src_path))
    
    return mo, os, sys, Path


@app.cell
def _init_config(mo):
    """初始化配置"""
    from gui.utils.config import AppConfig, load_config, save_config
    
    # 加载配置
    config = load_config()
    
    return config, AppConfig, load_config, save_config


@app.cell
def _init_state(mo, config):
    """初始化应用状态"""
    from gui.app import AppState, detect_database, connect_database
    
    # 检测数据库
    db_exists, db_path = detect_database(config)
    
    # 创建状态
    _initial_state = AppState(
        config=config,
        db_connected=db_exists,
        db_path=db_path if db_exists else config.factor_db_path,
    )
    
    # 如果数据库存在，尝试连接
    if db_exists:
        success, message = connect_database(db_path)
        _initial_state.db_connected = success
        if not success:
            _initial_state.error_message = message
    
    # mo.state 返回 (getter, setter) tuple
    get_state, set_state = mo.state(_initial_state)
    
    return get_state, set_state, detect_database, connect_database


@app.cell
def _sidebar_components(mo, config):
    """创建侧边栏组件"""
    # 数据库路径输入
    db_path_input = mo.ui.text(
        value=config.factor_db_path,
        placeholder="factors.db",
        label="因子数据库路径",
        full_width=True,
    )
    
    # 连接按钮
    connect_button = mo.ui.button(
        label="🔗 连接数据库",
        kind="neutral",
    )
    
    # 默认配置
    init_cash_input = mo.ui.number(
        value=config.default_init_cash,
        start=1000.0,
        stop=100000000.0,
        step=10000.0,
        label="默认初始资金",
    )
    
    fees_input = mo.ui.number(
        value=config.default_fees,
        start=0.0,
        stop=0.1,
        step=0.0001,
        label="默认手续费率",
    )
    
    slippage_input = mo.ui.number(
        value=config.default_slippage,
        start=0.0,
        stop=0.1,
        step=0.0001,
        label="默认滑点",
    )
    
    save_config_button = mo.ui.button(
        label="💾 保存配置",
        kind="success",
    )
    
    return (
        db_path_input, connect_button,
        init_cash_input, fees_input, slippage_input,
        save_config_button,
    )


@app.cell
def _render_sidebar(
    mo, get_state,
    db_path_input, connect_button,
    init_cash_input, fees_input, slippage_input,
    save_config_button,
):
    """渲染侧边栏"""
    _state = get_state()
    
    # 数据库连接状态
    if _state.db_connected:
        db_status = mo.callout(
            f"✅ 已连接: {_state.db_path}",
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
        db_path_input,
        connect_button,
        db_status,
    ], gap=1)
    
    # 默认配置区域
    config_section = mo.vstack([
        mo.md("### ⚙️ 默认配置"),
        init_cash_input,
        fees_input,
        slippage_input,
        save_config_button,
    ], gap=1)
    
    # 应用信息
    info_section = mo.vstack([
        mo.md("### ℹ️ 关于"),
        mo.md("**VBT Backtest GUI**"),
        mo.md("_量化回测可视化工具_"),
        mo.md("v0.1.0"),
    ], gap=0.5)
    
    sidebar_content = mo.vstack([
        mo.md("# 🎯 设置"),
        mo.md("---"),
        db_section,
        mo.md("---"),
        config_section,
        mo.md("---"),
        info_section,
    ], gap=1)
    
    return sidebar_content,


# ============================================================================
# 回测页面 - 分离组件创建和值访问
# ============================================================================

@app.cell
def _backtest_data_loader(mo):
    """回测页面 - 数据加载组件"""
    # 文件上传组件
    file_upload = mo.ui.file(
        filetypes=[".csv", ".parquet"],
        label="上传价格数据文件 (CSV/Parquet)",
    )
    
    return file_upload,


@app.cell
def _backtest_form_components(mo):
    """回测页面 - 表单组件（只创建，不访问值）"""
    # 基础配置
    init_cash = mo.ui.number(
        value=100000.0,
        start=1000.0,
        stop=100000000.0,
        step=10000.0,
        label="初始资金",
    )
    
    fees = mo.ui.number(
        value=0.001,
        start=0.0,
        stop=0.1,
        step=0.0001,
        label="手续费率",
    )
    
    slippage = mo.ui.number(
        value=0.001,
        start=0.0,
        stop=0.1,
        step=0.0001,
        label="滑点",
    )
    
    direction = mo.ui.dropdown(
        options={
            "longonly": "仅做多",
            "shortonly": "仅做空",
            "both": "多空双向",
        },
        value="longonly",
        label="交易方向",
    )
    
    # 策略选择
    strategy = mo.ui.dropdown(
        options={
            "": "-- 请选择策略 --",
            "ma_crossover": "均线交叉策略",
            "rsi": "RSI 策略",
            "bollinger": "布林带策略",
        },
        value="",
        label="选择策略",
    )
    
    # 运行按钮
    run_button = mo.ui.button(
        label="🚀 运行回测",
        kind="success",
    )
    
    return init_cash, fees, slippage, direction, strategy, run_button


@app.cell
def _backtest_page_render(mo, file_upload, init_cash, fees, slippage, direction, strategy, run_button):
    """回测页面 - 渲染（在另一个 cell 中访问值）"""
    
    # 数据加载区域
    _bt_data_section = mo.vstack([
        mo.md("## 📁 数据加载"),
        file_upload,
    ], gap=1)
    
    # 基础配置区域
    _bt_config_section = mo.vstack([
        mo.md("## ⚙️ 基础配置"),
        mo.hstack([init_cash, fees, slippage, direction], gap=1),
    ], gap=1)
    
    # 策略选择区域
    _bt_strategy_section = mo.vstack([
        mo.md("## 📊 策略选择"),
        strategy,
    ], gap=1)
    
    # 运行按钮区域
    _bt_button_section = mo.hstack([run_button], gap=1)
    
    # 组装回测页面
    backtest_content = mo.vstack([
        _bt_data_section,
        mo.md("---"),
        _bt_config_section,
        mo.md("---"),
        _bt_strategy_section,
        mo.md("---"),
        _bt_button_section,
    ], gap=1)
    
    return backtest_content,


# ============================================================================
# 因果分析页面
# ============================================================================

@app.cell
def _causal_components(mo):
    """因果分析页面 - 组件"""
    # 数据上传
    causal_file_upload = mo.ui.file(
        filetypes=[".csv", ".parquet"],
        label="上传 Tick 数据文件",
    )
    
    # 分析方法选择
    causal_method = mo.ui.dropdown(
        options={
            "pcmci": "PCMCI (精确但慢)",
            "granger": "Granger (快速但简单)",
            "hybrid": "Hybrid (平衡)",
            "dynotears": "DYNOTEARS (非线性)",
        },
        value="granger",
        label="分析方法",
    )
    
    # 运行按钮
    causal_run_button = mo.ui.button(
        label="🔬 运行因果分析",
        kind="success",
    )
    
    return causal_file_upload, causal_method, causal_run_button


@app.cell
def _causal_page_render(mo, causal_file_upload, causal_method, causal_run_button):
    """因果分析页面 - 渲染"""
    
    causal_content = mo.vstack([
        mo.md("## 📁 数据加载"),
        causal_file_upload,
        mo.md("---"),
        mo.md("## 🔬 分析配置"),
        causal_method,
        mo.md("---"),
        causal_run_button,
    ], gap=1)
    
    return causal_content,


# ============================================================================
# 因子管理页面 - 分离 tabs 创建和值访问
# ============================================================================

@app.cell
def _factor_tabs(mo):
    """因子管理页面 - tabs 组件（只创建，不访问值）"""
    factor_tabs = mo.ui.tabs({
        "factors": "📊 因子列表",
        "categories": "📂 分类管理",
        "import_export": "📦 导入导出",
    })
    return factor_tabs,


@app.cell
def _factor_list_components(mo):
    """因子管理页面 - 列表组件"""
    # 搜索框
    factor_search = mo.ui.text(
        placeholder="搜索因子...",
        label="搜索",
        full_width=True,
    )
    
    # 状态筛选
    factor_status_filter = mo.ui.dropdown(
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
    
    # 新建因子按钮
    new_factor_button = mo.ui.button(
        label="➕ 新建因子",
        kind="success",
    )
    
    # 刷新按钮
    refresh_button = mo.ui.button(
        label="🔄 刷新",
        kind="neutral",
    )
    
    return factor_search, factor_status_filter, new_factor_button, refresh_button


@app.cell
def _factor_category_components(mo):
    """因子管理页面 - 分类管理组件"""
    # 新建分类按钮
    new_category_button = mo.ui.button(
        label="➕ 新建分类",
        kind="success",
    )
    
    # 分类名称输入
    category_name_input = mo.ui.text(
        placeholder="输入分类名称...",
        label="分类名称",
        full_width=True,
    )
    
    return new_category_button, category_name_input


@app.cell
def _factor_import_export_components(mo):
    """因子管理页面 - 导入导出组件"""
    # 导入文件上传
    import_file_upload = mo.ui.file(
        filetypes=[".json"],
        label="选择导入文件 (JSON)",
    )
    
    # 导出按钮
    export_all_button = mo.ui.button(
        label="📥 导出全部因子",
        kind="neutral",
    )
    
    return import_file_upload, export_all_button


@app.cell
def _factor_page_render(
    mo, 
    factor_tabs,
    factor_search, factor_status_filter, new_factor_button, refresh_button,
    new_category_button, category_name_input,
    import_file_upload, export_all_button,
    get_state
):
    """因子管理页面 - 渲染（在另一个 cell 中访问 tabs.value）"""
    _state = get_state()
    
    # 检查数据库连接
    if not _state.db_connected:
        factor_content = mo.vstack([
            factor_tabs,
            mo.md("---"),
            mo.callout("⚠️ 请先在侧边栏连接数据库", kind="warn"),
        ], gap=1)
    else:
        # 在这里访问 tabs.value 是安全的，因为 tabs 在另一个 cell 中创建
        _fc_current_tab = factor_tabs.value
        
        if _fc_current_tab == "factors":
            # 因子列表内容
            _fc_tab_content = mo.vstack([
                mo.hstack([
                    factor_search,
                    factor_status_filter,
                    new_factor_button,
                    refresh_button,
                ], justify="space-between", gap=1),
                mo.md("---"),
                mo.callout("因子列表将在此显示（连接数据库后加载）", kind="neutral"),
            ], gap=1)
        
        elif _fc_current_tab == "categories":
            # 分类管理内容
            _fc_tab_content = mo.vstack([
                mo.hstack([
                    category_name_input,
                    new_category_button,
                ], gap=1),
                mo.md("---"),
                mo.callout("分类树将在此显示", kind="neutral"),
            ], gap=1)
        
        else:  # import_export
            # 导入导出内容
            _fc_tab_content = mo.vstack([
                mo.md("### 📤 导入"),
                import_file_upload,
                mo.md("### 📥 导出"),
                export_all_button,
            ], gap=1)
        
        factor_content = mo.vstack([
            factor_tabs,
            mo.md("---"),
            _fc_tab_content,
        ], gap=1)
    
    return factor_content,


# ============================================================================
# 主页面渲染
# ============================================================================

@app.cell
def _render_main(mo, backtest_content, causal_content, factor_content, sidebar_content, get_state):
    """渲染主应用"""
    _state = get_state()
    
    # 全局消息
    _messages = []
    if _state.error_message:
        _messages.append(mo.callout(_state.error_message, kind="danger"))
    if _state.info_message:
        _messages.append(mo.callout(_state.info_message, kind="info"))
    
    # 使用 mo.ui.tabs 创建标签页导航
    _main_tabs = mo.ui.tabs({
        "📈 回测分析": backtest_content,
        "🔗 因果分析": causal_content,
        "📊 因子管理": factor_content,
    })
    
    # 主内容区域
    _main_content = mo.vstack([
        mo.md("# 📊 VBT Backtest GUI"),
        *_messages,
        _main_tabs,
    ], gap=1)
    
    # 创建侧边栏并显示（sidebar 返回 Html 对象，需要和主内容一起显示）
    mo.sidebar(sidebar_content)
    _main_content


if __name__ == "__main__":
    app.run()
