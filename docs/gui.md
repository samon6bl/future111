# GUI 可视化界面文档 (gui)

基于 Marimo 的交互式 Web 界面，提供因子管理、回测执行和因果分析的可视化操作。

## 安装

```bash
uv pip install -e ".[dev,gui]"
```

## 启动

```bash
# 开发模式（支持热重载）
uv run marimo edit src/gui/app.py

# 生产模式
uv run marimo run src/gui/app.py
```

## 页面功能

### 因子管理页面 (factors.py)

- 因子列表展示
- 创建新因子
- 编辑因子信息
- 删除因子
- 分类筛选

### 回测页面 (backtest.py)

- 数据加载（CSV/Parquet）
- 策略选择
- 参数配置
- 回测执行
- 结果展示（表格/图表）
- 结果导出

### 因果分析页面 (causal.py)

- 数据加载
- 分析方法选择（PCMCI/Granger/Hybrid/DYNOTEARS）
- 参数配置
- 分析执行
- 因果网络可视化
- Alpha 因子展示

## 组件

### DataLoader

数据加载组件，支持 CSV 和 Parquet 格式。

### ParameterForm

动态参数表单，根据策略自动生成输入控件。

### ResultTable

结果表格组件，支持排序、筛选和导出。

### Charts

图表组件，基于 Plotly 实现交互式图表。

## 服务层

### FactorService

封装因子管理系统调用。

### BacktestService

封装回测框架调用。

### CausalService

封装因果分析模块调用。
