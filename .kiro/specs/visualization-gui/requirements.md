# Requirements Document

## Introduction

为 VectorBT Backtest Framework 创建一个基于 Marimo 的可视化 GUI 界面，使量化研究员能够通过交互式界面进行参数网格搜索回测、查看因果分析结果、管理因子库。Marimo 是一个现代的 Python reactive notebook 框架，支持交互式 UI 组件和实时响应，非常适合量化分析场景。GUI 将以 Marimo app 形式运行，提供直观的数据可视化和交互体验。

## Glossary

- **Marimo_App**: 基于 Marimo 框架的交互式 Python 应用程序
- **Reactive_Cell**: Marimo 的响应式单元格，自动追踪依赖并更新
- **Dashboard**: 展示关键指标和图表的仪表板页面
- **Backtest_Panel**: 回测配置和执行面板
- **Causal_Panel**: 因果分析配置和结果展示面板
- **Factor_Panel**: 因子管理和浏览面板
- **Chart_Component**: 可视化图表组件（基于 Plotly/Altair）
- **Data_Uploader**: 数据上传和预览组件（mo.ui.file）
- **Parameter_Form**: 参数配置表单组件（mo.ui.slider, mo.ui.number 等）
- **Result_Table**: 结果数据表格组件（mo.ui.table）
- **Navigation_Tabs**: 导航标签组件（mo.ui.tabs）

## Requirements

### Requirement 1: 数据加载与预览

**User Story:** As a 量化研究员, I want to 通过多种方式加载价格数据并预览, so that 我可以灵活地使用不同来源的数据进行回测。

#### Acceptance Criteria

1. THE Data_Uploader SHALL 支持多种数据加载方式：CSV 文件上传、手动输入路径、示例数据
2. WHEN 用户上传或选择数据文件 THEN THE Data_Uploader SHALL 显示数据预览表格（前 20 行）
3. THE Data_Uploader SHALL 允许用户指定日期列、价格列（open/high/low/close/volume）的映射关系
4. WHEN 数据成功加载 THEN THE Data_Uploader SHALL 显示数据统计信息（行数、时间范围、数据频率）
5. THE Data_Uploader SHALL 支持数据预处理选项（缺失值处理、重采样频率）
6. IF 数据格式有问题 THEN THE Data_Uploader SHALL 显示具体问题并提供修复建议

### Requirement 2: 回测参数配置

**User Story:** As a 量化研究员, I want to 通过灵活的表单配置回测参数, so that 我可以快速设置各种策略参数。

#### Acceptance Criteria

1. THE Parameter_Form SHALL 提供基础回测配置：初始资金、手续费率、滑点、交易方向
2. THE Parameter_Form SHALL 支持选择内置策略（均线交叉、RSI、布林带等）或自定义策略
3. WHEN 用户选择策略 THEN THE Parameter_Form SHALL 动态生成该策略的参数输入控件
4. THE Parameter_Form SHALL 支持三种参数模式：单值、列表、范围（起始值-结束值-步长）
5. WHEN 用户修改参数 THEN THE Parameter_Form SHALL 实时计算并显示参数组合总数
6. THE Parameter_Form SHALL 支持保存和加载参数配置模板

### Requirement 3: 回测执行与进度

**User Story:** As a 量化研究员, I want to 执行回测并查看实时进度, so that 我可以了解回测执行状态。

#### Acceptance Criteria

1. WHEN 用户点击执行回测按钮 THEN THE Backtest_Panel SHALL 启动回测任务并显示进度条
2. WHILE 回测执行中 THE Backtest_Panel SHALL 显示已完成的参数组合数量和预计剩余时间
3. WHEN 回测完成 THEN THE Backtest_Panel SHALL 自动跳转到结果展示页面
4. IF 回测过程中发生错误 THEN THE Backtest_Panel SHALL 显示错误信息并允许用户重试
5. WHEN 用户点击取消按钮 THEN THE Backtest_Panel SHALL 终止回测任务并保留已完成的结果

### Requirement 4: 回测结果可视化

**User Story:** As a 量化研究员, I want to 通过图表和表格查看回测结果, so that 我可以直观地分析和比较不同参数组合的表现。

#### Acceptance Criteria

1. WHEN 回测完成 THEN THE Result_Table SHALL 显示所有参数组合的回测指标（收益率、夏普比率、最大回撤等）
2. THE Result_Table SHALL 支持按任意指标列排序和筛选
3. WHEN 用户选择一个参数组合 THEN THE Chart_Component SHALL 显示该组合的净值曲线图
4. THE Chart_Component SHALL 显示参数热力图，展示参数与收益率的关系
5. WHEN 用户点击导出按钮 THEN THE Dashboard SHALL 将结果导出为 CSV 文件

### Requirement 5: RankIC 指标展示

**User Story:** As a 量化研究员, I want to 查看 RankIC 系列指标, so that 我可以评估因子的预测能力。

#### Acceptance Criteria

1. WHEN 回测包含因子值 THEN THE Dashboard SHALL 显示 RankIC 均值、标准差、IR、正比例指标
2. THE Chart_Component SHALL 显示 RankIC 时间序列图
3. THE Chart_Component SHALL 显示 RankIC 分布直方图
4. WHEN 用户选择多个参数组合 THEN THE Chart_Component SHALL 在同一图表中对比显示各组合的 RankIC 曲线

### Requirement 6: 因果分析配置与执行

**User Story:** As a 量化研究员, I want to 配置并执行因果分析, so that 我可以发现变量间的因果关系。

#### Acceptance Criteria

1. THE Causal_Panel SHALL 支持加载多变量时序数据（CSV 上传或从回测数据派生）
2. THE Causal_Panel SHALL 允许用户选择要分析的变量列和目标变量
3. THE Causal_Panel SHALL 提供分析参数配置：最大滞后阶数、显著性水平、分析方法
4. WHEN 用户点击执行分析按钮 THEN THE Causal_Panel SHALL 启动分析并显示进度
5. WHEN 分析完成 THEN THE Causal_Panel SHALL 显示发现的因果关系摘要
6. THE Causal_Panel SHALL 支持保存分析结果供后续查看

### Requirement 7: 因果网络可视化

**User Story:** As a 量化研究员, I want to 通过网络图查看因果关系, so that 我可以直观理解变量间的因果结构。

#### Acceptance Criteria

1. WHEN 因果分析完成 THEN THE Chart_Component SHALL 显示因果网络有向图
2. THE Chart_Component SHALL 用节点大小表示变量重要性，用边粗细表示因果强度
3. WHEN 用户悬停在边上 THEN THE Chart_Component SHALL 显示该因果关系的详细信息（滞后阶数、强度、p值）
4. THE Chart_Component SHALL 支持拖拽节点调整布局
5. WHEN 用户点击筛选按钮 THEN THE Chart_Component SHALL 只显示稳定的因果关系

### Requirement 8: Alpha 因子展示

**User Story:** As a 量化研究员, I want to 查看生成的 Alpha 因子, so that 我可以评估因果关系转化为交易信号的效果。

#### Acceptance Criteria

1. WHEN 因果分析生成 Alpha 因子 THEN THE Causal_Panel SHALL 显示因子与目标变量的相关性
2. THE Chart_Component SHALL 显示 Alpha 因子值的时间序列图
3. THE Chart_Component SHALL 显示 Alpha 因子的分布直方图
4. WHEN 用户点击导出按钮 THEN THE Causal_Panel SHALL 将 Alpha 因子导出为 CSV 文件

### Requirement 9: 因子库浏览与管理

**User Story:** As a 量化研究员, I want to 浏览和管理因子库, so that 我可以组织和追踪我的因子研究。

#### Acceptance Criteria

1. THE Factor_Panel SHALL 显示因子列表，支持自定义显示列（名称、分类、创建时间、指标等）
2. THE Factor_Panel SHALL 支持多种筛选方式：按分类、按状态、按指标范围、关键词搜索
3. WHEN 用户点击因子 THEN THE Factor_Panel SHALL 显示因子详情和相关回测记录
4. THE Factor_Panel SHALL 支持因子的创建、编辑、删除、复制操作
5. THE Factor_Panel SHALL 支持分类的创建、编辑、删除和层级管理
6. THE Factor_Panel SHALL 支持批量操作（批量删除、批量移动分类）

### Requirement 10: 因子回测历史

**User Story:** As a 量化研究员, I want to 查看因子的回测历史记录, so that 我可以追踪因子表现的变化趋势。

#### Acceptance Criteria

1. WHEN 用户查看因子详情 THEN THE Factor_Panel SHALL 显示该因子的所有回测记录列表
2. THE Result_Table SHALL 按时间倒序显示回测记录
3. THE Chart_Component SHALL 显示关键指标（夏普比率、收益率）随时间的变化趋势图
4. WHEN 用户选择两条回测记录 THEN THE Factor_Panel SHALL 显示指标对比表格

### Requirement 11: 数据导入导出

**User Story:** As a 量化研究员, I want to 灵活地导入导出各类数据, so that 我可以备份数据、与团队共享或在其他工具中使用。

#### Acceptance Criteria

1. THE Factor_Panel SHALL 支持导出因子库为 JSON 或 CSV 格式
2. THE Factor_Panel SHALL 支持导入因子库，提供替换、合并、跳过重复三种模式
3. THE Dashboard SHALL 支持导出回测结果为 CSV、Excel 或 Parquet 格式
4. THE Causal_Panel SHALL 支持导出因果分析结果和 Alpha 因子数据
5. WHEN 导入数据 THEN THE Marimo_App SHALL 显示导入预览和冲突处理选项
6. THE Marimo_App SHALL 支持配置默认导出路径和格式偏好

### Requirement 12: 界面布局与导航

**User Story:** As a 量化研究员, I want to 通过清晰的导航在不同功能模块间切换, so that 我可以高效地使用各项功能。

#### Acceptance Criteria

1. THE Marimo_App SHALL 使用 mo.ui.tabs 提供顶部标签导航，包含回测、因果分析、因子管理三个主要入口
2. THE Marimo_App SHALL 在每个标签页内使用 mo.accordion 或 mo.vstack 组织子功能区域
3. THE Marimo_App SHALL 支持通过 mo.sidebar 显示全局配置和状态信息
4. THE Reactive_Cell SHALL 自动响应用户输入变化并更新相关图表和数据
5. WHEN 用户修改任意参数 THEN THE Marimo_App SHALL 仅重新计算受影响的单元格

### Requirement 13: Marimo 应用启动与部署

**User Story:** As a 量化研究员, I want to 通过简单命令启动 GUI 应用, so that 我可以快速开始使用。

#### Acceptance Criteria

1. THE Marimo_App SHALL 支持通过 `marimo run app.py` 命令以应用模式启动
2. THE Marimo_App SHALL 支持通过 `marimo edit app.py` 命令以编辑模式启动
3. THE Marimo_App SHALL 在启动时自动检测并加载已有的因子数据库
4. IF 依赖包缺失 THEN THE Marimo_App SHALL 显示清晰的安装指引
5. THE Marimo_App SHALL 支持配置端口号和主机地址
