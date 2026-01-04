---
inclusion: always
---

# Product Overview

VectorBT Backtest Framework - 基于 vectorbt 的量化回测框架，支持并行参数网格搜索、RankIC 因子评价、多方法因果分析（PCMCI/Granger/Hybrid/DYNOTEARS）和因子全生命周期管理，并提供可视化 GUI 界面、LLM API 网关服务和智能网页自动化 MCP Server。

## Purpose

为量化研究员提供快速、可扩展的策略参数优化工具，通过并行回测和 RankIC 指标筛选最优参数组合，使用多种因果分析方法发现因果关系并生成 Alpha 因子，并提供因子的系统化管理能力、可视化界面、统一的 LLM API 网关和智能网页自动化能力。

## Core Capabilities

### 回测框架 (vbt_backtest)
- 并行多进程回测执行
- 向量化批量回测（高性能）
- 全量参数网格搜索
- Tick 数据聚合为 K 线（复用 causal 模块的 TickAggregator）
- RankIC 系列指标计算（均值、标准差、IR、正比例）
- 灵活的策略信号生成接口
- 结果聚合、排序筛选和导出（CSV/Parquet）

### 因果分析模块 (vbt_backtest.causal)
- Tick 数据聚合 - 将半秒 Tick 数据聚合为多周期 K 线（1s/5s/15s/30s/1min）
- 协整检验 - 识别变量间的长期均衡关系（Johansen 检验）
- 平稳性检验 - ADF 检验确保数据平稳
- **多方法因果分析**:
  - PCMCI - 使用 tigramite 库识别短期动态因果关系（精确但慢）
  - Granger - 使用 statsmodels 格兰杰因果检验（快速但简单）
  - Hybrid - 先格兰杰筛选再 PCMCI 精化（平衡速度和精度）
  - DYNOTEARS - 基于深度学习的非线性因果发现（支持非线性关系）
- 稳定性检验 - 通过滚动窗口验证因果关系稳定性
- 因果网络构建 - 可视化因果关系图（NetworkX）
- Alpha 因子生成 - 将因果关系转化为可交易信号

### 因子管理系统 (factor_management)
- 因子 CRUD 操作和分类管理（层级分类）
- 回测记录追踪和历史查询
- 文档管理和全文搜索（FTS5）
- OCR 图片/PDF 转 Markdown（DeepSeek API）
- LLM 自动提取因子信息（OpenAI 兼容接口）
- SQLite 持久化和数据导入导出（JSON）
- 与回测框架无缝集成（装饰器/钩子机制）

### 可视化 GUI (gui)
- 基于 Marimo 的交互式 Web 界面
- 因子管理页面 - 因子列表、创建、编辑、删除，包含文档提取子Tab
- 回测页面 - 参数配置、回测执行、结果展示
- 因果分析页面 - 数据加载、方法选择、结果可视化
- 文档提取功能 (NEW) - 从PDF/图片文档通过OCR和LLM自动提取因子信息
  - 上传文档 (.pdf/.png/.jpg/.jpeg)
  - OCR提取 (DeepSeek API)
  - LLM解析因子信息 (OpenAI兼容接口)
  - 因子编辑和创建
- AI配置侧边栏 - OCR和LLM API密钥配置、测试连接
- 支持图表展示（Plotly）和数据导出

### LLM API 网关 (llm_gateway)
- 基于 FastAPI 的 LLM API 网关服务
- OpenAI 和 Anthropic 兼容的 API 端点
- 多后端路由和负载均衡（Round Robin/Least Connections/Random）
- API 密钥认证和权限管理
- 请求/Token 速率限制
- 使用量追踪和统计
- SOCKS5/HTTP/HTTPS 代理支持
- 模型别名映射
- YAML 配置文件 + 环境变量覆盖

### 网页自动化 MCP Server (playwright_mcp)
- 基于 Playwright + Camoufox 的智能网页自动化
- FastMCP 框架，提供工具给 LLM 调用
- 自然语言转 CSS/XPath 选择器（复用 llm_gateway）
- DOM 变化监听（MutationObserver）
- 反爬虫机制 - Camoufox 浏览器、指纹伪装、人类化操作
- Task 流程管理 - 可复用的自动化流程，支持参数化和条件分支
- 多种输出格式 - RAW/JSON/OpenAI/Anthropic/Markdown/CSV/Webhook
- CAPTCHA 处理 - 支持手动和第三方打码服务（2Captcha/Anti-Captcha/CapMonster）
- Session 管理 - 多账号会话管理，Cookie 持久化
- 浏览器池 - 多实例并发执行

## Target Users

量化研究员、策略开发者、因子研究员、自动化工程师
