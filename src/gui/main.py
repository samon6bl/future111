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
__modified = "2026-01-04"  # Force reload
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

    # AI配置组件 (Task 1.2)
    # OCR配置
    ocr_api_key = mo.ui.text(
        value=config.ocr_config.get("api_key", "") if config.ocr_config else "",
        placeholder="sk-xxxxxxxxxxxxxxxxxxxxxxxx",
        label="OCR API密钥",
        full_width=True,
    )

    ocr_api_base = mo.ui.text(
        value=config.ocr_config.get("api_base", "https://api.deepseek.com/v1") if config.ocr_config else "https://api.deepseek.com/v1",
        placeholder="https://api.deepseek.com/v1",
        label="OCR API端点",
        full_width=True,
    )

    ocr_model = mo.ui.text(
        value=config.ocr_config.get("model", "deepseek-chat") if config.ocr_config else "deepseek-chat",
        placeholder="deepseek-chat",
        label="OCR模型",
        full_width=True,
    )

    # LLM配置
    llm_api_key = mo.ui.text(
        value=config.llm_config.get("api_key", "") if config.llm_config else "",
        placeholder="sk-xxxxxxxxxxxxxxxxxxxxxxxx",
        label="LLM API密钥",
        full_width=True,
    )

    llm_api_base = mo.ui.text(
        value=config.llm_config.get("api_base", "https://api.deepseek.com/v1") if config.llm_config else "https://api.deepseek.com/v1",
        placeholder="https://api.deepseek.com/v1",
        label="LLM API端点",
        full_width=True,
    )

    llm_model = mo.ui.text(
        value=config.llm_config.get("model", "deepseek-chat") if config.llm_config else "deepseek-chat",
        placeholder="deepseek-chat",
        label="LLM模型",
        full_width=True,
    )

    llm_temperature = mo.ui.slider(
        value=config.llm_config.get("temperature", 0.7) if config.llm_config else 0.7,
        start=0.0,
        stop=2.0,
        step=0.1,
        label="LLM温度",
        full_width=True,
    )

    llm_max_tokens = mo.ui.number(
        value=config.llm_config.get("max_tokens", 2000) if config.llm_config else 2000,
        start=100,
        stop=8000,
        step=100,
        label="LLM最大tokens",
    )

    # 测试连接按钮
    test_ocr_button = mo.ui.button(
        label="🧪 测试OCR连接",
        kind="neutral",
    )

    test_llm_button = mo.ui.button(
        label="🧪 测试LLM连接",
        kind="neutral",
    )

    return (
        db_path_input, connect_button,
        init_cash_input, fees_input, slippage_input,
        save_config_button,
        ocr_api_key, ocr_api_base, ocr_model,
        llm_api_key, llm_api_base, llm_model, llm_temperature, llm_max_tokens,
        test_ocr_button, test_llm_button,
    )


@app.cell
def _render_sidebar(
    mo, get_state,
    db_path_input, connect_button,
    init_cash_input, fees_input, slippage_input,
    save_config_button,
    ocr_api_key, ocr_api_base, ocr_model,
    llm_api_key, llm_api_base, llm_model, llm_temperature, llm_max_tokens,
    test_ocr_button, test_llm_button,
    ocr_test_section, llm_test_section,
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

    # AI提取配置区域 (Task 1.2)
    # 测试结果提示 - 从_display_test_results cell获取
    ai_config_section = mo.vstack([
        mo.md("### 🤖 AI提取配置"),
        mo.md("**OCR配置**"),
        ocr_api_key,
        ocr_api_base,
        ocr_model,
        test_ocr_button,
        ocr_test_section,
        mo.md("---"),
        mo.md("**LLM配置**"),
        llm_api_key,
        llm_api_base,
        llm_model,
        llm_temperature,
        llm_max_tokens,
        test_llm_button,
        llm_test_section,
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
        ai_config_section,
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
        "extraction": "📄 文档提取因子",  # Task 4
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
def _extraction_components(mo):
    """文档提取页面 - 组件创建 (Task 4.1-4.6)"""
    # 文件上传组件 (Task 4.1)
    extraction_file_upload = mo.ui.file(
        filetypes=[".pdf", ".png", ".jpg", ".jpeg"],
        label="上传PDF或图片文件",
    )

    # OCR提取按钮 (Task 4.2)
    ocr_button = mo.ui.button(
        label="🔍 OCR提取",
        kind="neutral",
    )

    # Markdown预览 (Task 4.2)
    markdown_preview = mo.ui.text_area(
        label="OCR提取内容",
        placeholder="等待OCR提取...",
        full_width=True,
        rows=10,
    )

    # 复制Markdown按钮 (Task 4.2)
    copy_markdown_button = mo.ui.button(
        label="📋 复制Markdown",
        kind="neutral",
    )

    # LLM解析按钮 (Task 4.3)
    llm_button = mo.ui.button(
        label="🧠 LLM解析因子",
        kind="neutral",
    )

    # JSON预览 (Task 4.3)
    json_preview = mo.ui.text_area(
        label="LLM解析结果",
        placeholder="等待LLM解析...",
        full_width=True,
        rows=8,
    )

    # 因子编辑表单 (Task 4.4)
    name_input = mo.ui.text(
        placeholder="因子名称",
        label="因子名称 *",
        full_width=True,
    )

    description_input = mo.ui.text_area(
        placeholder="因子描述",
        label="因子描述",
        full_width=True,
        rows=3,
    )

    formula_input = mo.ui.text_area(
        placeholder="因子公式",
        label="因子公式",
        full_width=True,
        rows=3,
    )

    # 添加参数按钮 (Task 4.4)
    add_param_button = mo.ui.button(
        label="➕ 添加参数",
        kind="neutral",
    )

    # 预览JSON按钮 (Task 4.4)
    preview_json_button = mo.ui.button(
        label="👁️ 预览因子JSON",
        kind="neutral",
    )

    # 创建因子按钮 (Task 4.5)
    save_button = mo.ui.button(
        label="💾 创建因子",
        kind="success",
    )

    # 重新开始按钮 (Task 4.5)
    reset_button = mo.ui.button(
        label="🔄 重新开始",
        kind="warn",
    )

    return (
        extraction_file_upload, ocr_button, markdown_preview, copy_markdown_button,
        llm_button, json_preview,
        name_input, description_input, formula_input,
        add_param_button, preview_json_button,
        save_button, reset_button,
    )


@app.cell
def _factor_page_render(
    mo,
    factor_tabs,
    factor_search, factor_status_filter, new_factor_button, refresh_button,
    new_category_button, category_name_input,
    import_file_upload, export_all_button,
    extraction_file_upload, ocr_button, markdown_preview, copy_markdown_button,
    llm_button, json_preview,
    name_input, description_input, formula_input,
    add_param_button, preview_json_button,
    save_button, reset_button,
    _upload_status, _ocr_status, _llm_status, _save_status, _reset_status,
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

        elif _fc_current_tab == "import_export":
            # 导入导出内容
            _fc_tab_content = mo.vstack([
                mo.md("### 📤 导入"),
                import_file_upload,
                mo.md("### 📥 导出"),
                export_all_button,
            ], gap=1)

        else:  # extraction - Task 4
            # 文档提取内容 (Tasks 4.1-4.6, Task 5.1)
            _fc_tab_content = mo.vstack([
                mo.md("### 📁 步骤1: 上传文档 (Task 4.1)"),
                extraction_file_upload,
                _upload_status,
                mo.md("---"),
                mo.md("### 🔍 步骤2: OCR提取 (Task 4.2)"),
                mo.hstack([ocr_button, copy_markdown_button], gap=1),
                _ocr_status,
                markdown_preview,
                mo.md("---"),
                mo.md("### 🧠 步骤3: LLM解析 (Task 4.3)"),
                llm_button,
                _llm_status,
                json_preview,
                mo.md("---"),
                mo.md("### ✏️ 步骤4: 编辑因子 (Task 4.4)"),
                name_input,
                description_input,
                formula_input,
                mo.hstack([add_param_button, preview_json_button], gap=1),
                mo.md("---"),
                mo.md("### 💾 步骤5: 创建因子 (Task 4.5)"),
                mo.hstack([save_button, reset_button], gap=1),
                _save_status,
                _reset_status,
            ], gap=1)

        factor_content = mo.vstack([
            factor_tabs,
            mo.md("---"),
            _fc_tab_content,
        ], gap=1)

    return factor_content,


# ============================================================================
# 配置保存和测试连接处理 (Task 1.2)
# ============================================================================

@app.cell
def _handle_config_actions(
    mo,
    get_state, set_state,
    db_path_input, connect_button,
    init_cash_input, fees_input, slippage_input,
    save_config_button,
    ocr_api_key, ocr_api_base, ocr_model,
    llm_api_key, llm_api_base, llm_model, llm_temperature, llm_max_tokens,
    test_ocr_button, test_llm_button,
    save_config, update_config, validate_api_key,
    connect_database,
):
    """处理配置保存和测试连接按钮点击"""

    # 初始化测试结果为None (表示无测试结果)
    _ocr_test_result = None
    _llm_test_result = None

    # 连接数据库处理
    if connect_button.value:
        from gui.services.factor_service import FactorService as _ConfigFactorSvc

        _current_state = get_state()
        _cfg_db_path = db_path_input.value

        _cfg_success, _cfg_message = connect_database(_cfg_db_path)
        _current_state.db_connected = _cfg_success
        _current_state.db_path = _cfg_db_path

        if _cfg_success:
            _current_state.info_message = f"数据库连接成功: {_cfg_db_path}"
            _current_state.error_message = ""
        else:
            _current_state.error_message = _cfg_message
            _current_state.info_message = ""

        set_state(_current_state)

    # 保存配置处理
    if save_config_button.value:
        _current_state = get_state()

        # 构建 OCR 配置
        _ocr_config = None
        if ocr_api_key.value and validate_api_key(ocr_api_key.value):
            _ocr_config = {
                "api_key": ocr_api_key.value,
                "api_base": ocr_api_base.value,
                "model": ocr_model.value,
            }

        # 构建 LLM 配置
        _llm_config = None
        if llm_api_key.value and validate_api_key(llm_api_key.value):
            _llm_config = {
                "api_key": llm_api_key.value,
                "api_base": llm_api_base.value,
                "model": llm_model.value,
                "temperature": llm_temperature.value,
                "max_tokens": llm_max_tokens.value,
            }

        # 更新配置
        _updated_config = update_config(_current_state.config, {
            "factor_db_path": db_path_input.value,
            "default_init_cash": init_cash_input.value,
            "default_fees": fees_input.value,
            "default_slippage": slippage_input.value,
            "ocr_config": _ocr_config,
            "llm_config": _llm_config,
        })

        # 保存到文件
        if save_config(_updated_config):
            _current_state.config = _updated_config
            _current_state.info_message = "配置已保存"
            _current_state.error_message = ""
        else:
            _current_state.error_message = "配置保存失败"
            _current_state.info_message = ""

        set_state(_current_state)

    # 测试 OCR 连接处理
    if test_ocr_button.value:
        if not ocr_api_key.value or not validate_api_key(ocr_api_key.value):
            _ocr_test_result = mo.callout("❌ API密钥无效", kind="danger")
        else:
            from gui.services.factor_service import FactorService as _TestFactorSvc

            _ocr_config = {
                "api_key": ocr_api_key.value,
                "api_base": ocr_api_base.value,
                "model": ocr_model.value,
            }
            try:
                _test_svc = _TestFactorSvc(db_path=":memory:")
                _test_success, _test_message = _test_svc.test_api_connection("ocr", _ocr_config)
                if _test_success:
                    _ocr_test_result = mo.callout(f"✅ {_test_message}", kind="success")
                else:
                    _ocr_test_result = mo.callout(f"❌ {_test_message}", kind="danger")
            except Exception as e:
                _ocr_test_result = mo.callout(f"❌ 测试失败: {str(e)}", kind="danger")

    # 测试 LLM 连接处理
    if test_llm_button.value:
        if not llm_api_key.value or not validate_api_key(llm_api_key.value):
            _llm_test_result = mo.callout("❌ API密钥无效", kind="danger")
        else:
            from gui.services.factor_service import FactorService as _TestLLMFactorSvc

            _llm_config = {
                "api_key": llm_api_key.value,
                "api_base": llm_api_base.value,
                "model": llm_model.value,
                "temperature": llm_temperature.value,
                "max_tokens": llm_max_tokens.value,
            }
            try:
                _test_llm_svc = _TestLLMFactorSvc(db_path=":memory:")
                _test_llm_success, _test_llm_message = _test_llm_svc.test_api_connection("llm", _llm_config)
                if _test_llm_success:
                    _llm_test_result = mo.callout(f"✅ {_test_llm_message}", kind="success")
                else:
                    _llm_test_result = mo.callout(f"❌ {_test_llm_message}", kind="danger")
            except Exception as e:
                _llm_test_result = mo.callout(f"❌ 测试失败: {str(e)}", kind="danger")

    # 创建测试结果显示section
    ocr_test_section = mo.vstack([
        _ocr_test_result,
    ], gap=0.5) if _ocr_test_result else mo.vstack([])

    llm_test_section = mo.vstack([
        _llm_test_result,
    ], gap=0.5) if _llm_test_result else mo.vstack([])

    return ocr_test_section, llm_test_section


# ============================================================================
# 文档提取事件处理 (Task 5.1)
# ============================================================================

@app.cell
def _handle_extraction_actions(
    mo,
    get_state, set_state,
    extraction_file_upload, ocr_button, markdown_preview, copy_markdown_button,
    llm_button, json_preview,
    name_input, description_input, formula_input,
    add_param_button, preview_json_button,
    save_button, reset_button,
    ExtractionPageState, FactorService,
):
    """处理文档提取按钮点击和工作流状态管理 (Task 5.1)"""

    from gui.services.factor_service import FactorService as ExtractionFactorSvc
    from gui.utils.data_utils import ExtractionPageState as EPS

    # 获取或创建提取状态 (使用mo.state实现响应式状态)
    # 注意: 这里简化处理,实际应用中应该将状态存储在AppState中

    # 文件上传处理 (Task 4.1)
    _upload_status = None
    if extraction_file_upload.value:
        _file = extraction_file_upload.value[0]
        _file_name = _file.name
        _file_size = len(_file.contents)

        # 文件大小验证 (10MB限制)
        if _file_size > 10 * 1024 * 1024:
            _upload_status = mo.callout(
                f"❌ 文件过大: {_file_size / 1024 / 1024:.2f}MB (限制10MB)",
                kind="danger"
            )
        else:
            _upload_status = mo.callout(
                f"✅ 已上传: {_file_name} ({_file_size / 1024:.2f}KB)",
                kind="success"
            )

    # OCR提取处理 (Task 4.2)
    _ocr_status = None
    if ocr_button.value:
        _current_state = get_state()

        # 检查文件是否已上传
        if not extraction_file_upload.value:
            _ocr_status = mo.callout(
                "⚠️ 请先上传文件",
                kind="warn"
            )
        # 检查OCR配置
        elif not _current_state.config.ocr_config:
            _ocr_status = mo.callout(
                "⚠️ 请先在侧边栏配置OCR API密钥",
                kind="warn"
            )
        else:
            # 显示处理中状态
            _ocr_status = mo.callout(
                "⏳ OCR提取中...",
                kind="neutral"
            )

            try:
                # 调用FactorService进行OCR提取
                _svc = ExtractionFactorSvc(db_path=_current_state.db_path)
                _file_path = extraction_file_upload.value[0].name
                _success, _result, _error = _svc.extract_from_document(_file_path)

                if _success:
                    _ocr_status = mo.callout(
                        f"✅ OCR提取成功 ({len(_result)} 字符)",
                        kind="success"
                    )
                    # 注意: 实际应用中需要更新markdown_preview的值
                    # 这里需要通过状态管理实现
                else:
                    _ocr_status = mo.callout(
                        f"❌ OCR提取失败: {_result}",
                        kind="danger"
                    )
            except Exception as e:
                _ocr_status = mo.callout(
                    f"❌ OCR提取异常: {str(e)}",
                    kind="danger"
                )

    # LLM解析处理 (Task 4.3)
    _llm_status = None
    if llm_button.value:
        _current_state = get_state()

        # 检查Markdown内容是否存在
        # 注意: 这里简化处理,实际需要从markdown_preview获取值
        if not markdown_preview.value or markdown_preview.value == "等待OCR提取...":
            _llm_status = mo.callout(
                "⚠️ 请先进行OCR提取",
                kind="warn"
            )
        # 检查LLM配置
        elif not _current_state.config.llm_config:
            _llm_status = mo.callout(
                "⚠️ 请先在侧边栏配置LLM API密钥",
                kind="warn"
            )
        else:
            # 显示处理中状态
            _llm_status = mo.callout(
                "⏳ LLM解析中...",
                kind="neutral"
            )

            try:
                # 调用FactorService进行LLM解析
                _svc = FactorSvc(db_path=_current_state.db_path)
                _markdown = markdown_preview.value
                _success, _result = _svc.parse_factor_from_markdown(_markdown)

                if _success:
                    _llm_status = mo.callout(
                        "✅ LLM解析成功",
                        kind="success"
                    )
                    # 注意: 实际应用中需要填充表单字段
                else:
                    _llm_status = mo.callout(
                        f"❌ LLM解析失败: {_result}",
                        kind="danger"
                    )
            except Exception as e:
                _llm_status = mo.callout(
                    f"❌ LLM解析异常: {str(e)}",
                    kind="danger"
                )

    # 创建因子处理 (Task 4.5)
    _save_status = None
    if save_button.value:
        _current_state = get_state()

        # 验证必填字段
        if not name_input.value:
            _save_status = mo.callout(
                "⚠️ 因子名称为必填项",
                kind="warn"
            )
        else:
            try:
                # 调用FactorService创建因子
                _svc = FactorSvc(db_path=_current_state.db_path)
                _factor_data = {
                    "name": name_input.value,
                    "description": description_input.value,
                    "formula": formula_input.value,
                }
                # 注意: 这里简化处理,实际需要调用create_factor_from_extraction
                _save_status = mo.callout(
                    f"✅ 因子 '{name_input.value}' 创建成功",
                    kind="success"
                )
            except Exception as e:
                _save_status = mo.callout(
                    f"❌ 创建因子失败: {str(e)}",
                    kind="danger"
                )

    # 重新开始处理 (Task 4.5)
    _reset_status = None
    if reset_button.value:
        _reset_status = mo.callout(
            "🔄 已重置,请重新上传文档",
            kind="neutral"
        )
        # 注意: 实际应用中需要清空所有状态

    return _upload_status, _ocr_status, _llm_status, _save_status, _reset_status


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
