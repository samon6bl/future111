# Marimo 开发经验

## 关键规则

### 1. 变量名必须全局唯一
- Marimo 中所有 cell 的 **返回变量名** 必须唯一
- 如果需要在不同 cell 中使用相同名称，使用下划线前缀 `_` 表示私有变量（不会被返回）
- 推荐使用模块前缀区分，如 `_bt_config_section`（回测）、`_cs_config_section`（因果分析）

```python
# ❌ 错误：不同 cell 中返回相同变量名
@app.cell
def _sidebar():
    config_section = mo.vstack([...])
    return config_section,  # 第一次定义

@app.cell  
def _backtest():
    config_section = mo.vstack([...])
    return config_section,  # 冲突！

# ✅ 正确：使用前缀区分或私有变量
@app.cell
def _sidebar():
    _sidebar_config = mo.vstack([...])  # 私有变量，不返回
    return sidebar_content,

@app.cell
def _backtest():
    _bt_config = mo.vstack([...])  # 私有变量，不返回
    return backtest_content,
```

### 2. 不能在创建 UI 元素的同一 cell 中访问其值
- 创建 `mo.ui.*` 组件和访问 `.value` 必须在不同 cell
- 组件创建 cell 返回组件对象，渲染 cell 接收组件并访问值
- **这也适用于从外部模块调用的函数**：如果函数内部创建了 UI 组件并访问其 `.value`，同样会报错

```python
# ❌ 错误：同一 cell 创建并访问值
@app.cell
def _form():
    dropdown = mo.ui.dropdown(options={"a": "A"}, value="a")
    selected = dropdown.value  # 错误！报错: Accessing the value of a UIElement in the cell that created it is not allowed
    return dropdown,

# ✅ 正确：分离创建和访问
@app.cell
def _create_components():
    dropdown = mo.ui.dropdown(options={"a": "A"}, value="a")
    return dropdown,

@app.cell
def _render(dropdown):
    selected = dropdown.value  # 在另一个 cell 中访问
    mo.md(f"Selected: {selected}")
```

### 3. 外部模块函数的限制
- 如果从外部 Python 模块导入函数，该函数内部不能同时创建 UI 组件并访问其 `.value`
- 解决方案：将 UI 组件创建和值访问分离到不同的 Marimo cell 中

```python
# ❌ 错误：外部模块中的函数
# pages/factors.py
def render_factor_page(components):
    tabs = mo.ui.tabs({...})  # 创建
    current_tab = tabs.value  # 访问 - 报错！
    return content

# ✅ 正确：在 Marimo cell 中分离
@app.cell
def _create_tabs(mo):
    tabs = mo.ui.tabs({...})
    return tabs,

@app.cell
def _render_page(tabs):
    current_tab = tabs.value  # 安全访问
    # 渲染逻辑...
```

### 4. Cell 输出显示规则
- Cell 的最后一个表达式会被自动显示
- 不要用 `return` 来显示内容，直接写表达式
- `return` 用于将变量传递给其他 cell

```python
# ❌ 错误：return 不会显示内容
@app.cell
def _main():
    content = mo.md("Hello")
    return content  # 不会显示，只是传递变量

# ✅ 正确：最后表达式自动显示
@app.cell
def _main():
    content = mo.md("Hello")
    content  # 会显示
```

### 5. 侧边栏使用
```python
@app.cell
def _render_main(sidebar_content, main_content):
    mo.sidebar(sidebar_content)  # 设置侧边栏
    main_content  # 显示主内容
```

### 6. mo.ui.tabs 的正确用法
- tabs 组件将内容作为字典值传入，切换时自动显示对应内容
- 如果需要根据 tab 值动态渲染，必须分离创建和访问

```python
# 方式1：静态内容（推荐）
@app.cell
def _tabs(mo, content1, content2):
    tabs = mo.ui.tabs({
        "Tab1": content1,
        "Tab2": content2,
    })
    tabs  # 直接显示

# 方式2：动态内容（需要分离）
@app.cell
def _create_tabs(mo):
    tabs = mo.ui.tabs({"a": "A", "b": "B"})
    return tabs,

@app.cell
def _render_by_tab(mo, tabs):
    if tabs.value == "a":
        content = mo.md("Content A")
    else:
        content = mo.md("Content B")
    mo.vstack([tabs, content])
```

## 命名约定

| 前缀 | 用途 |
|------|------|
| `_bt_` | 回测页面私有变量 |
| `_cs_` | 因果分析页面私有变量 |
| `_fc_` | 因子管理页面私有变量 |
| `_sidebar_` | 侧边栏私有变量 |
| `_chat_` | LLM对话页面私有变量 |
| `_note_` | 笔记管理页面私有变量 |
| `_settings_` | 设置页面私有变量 |

## 常见错误

| 错误信息 | 原因 | 解决方案 |
|---------|------|---------|
| `Accessing the value of a UIElement in the cell that created it is not allowed` | 在同一 cell 中创建 UI 组件并访问 `.value` | 分离到不同 cell |
| `Multiple definitions` | 多个 cell 返回相同变量名 | 使用唯一变量名或私有变量 |
