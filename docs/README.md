# VectorBT Backtest Framework 文档

本文档提供 VectorBT Backtest Framework 的详细使用说明。

## 文档索引

| 文档 | 说明 |
|------|------|
| [backtest.md](backtest.md) | 回测框架使用文档 |
| [causal.md](causal.md) | 因果分析模块文档 |
| [factor_management.md](factor_management.md) | 因子管理系统文档 |
| [gui.md](gui.md) | GUI 可视化界面文档 |
| [llm_gateway.md](llm_gateway.md) | LLM API 网关文档 |
| [playwright_mcp.md](playwright_mcp.md) | 网页自动化 MCP Server 文档 |

## 快速导航

### 回测框架 (vbt_backtest)
- 参数网格搜索
- 向量化回测
- RankIC 因子评价
- 结果聚合与导出

### 因果分析 (vbt_backtest.causal)
- PCMCI 因果发现
- Granger 因果检验
- Hybrid 混合分析
- DYNOTEARS 非线性因果
- Alpha 因子生成

### 因子管理 (factor_management)
- 因子 CRUD 操作
- 分类管理
- 回测记录追踪
- AI 信息提取

### GUI 界面 (gui)
- 因子管理页面
- 回测执行页面
- 因果分析页面

### LLM 网关 (llm_gateway)
- OpenAI/Anthropic 兼容 API
- 多后端路由和负载均衡
- API 密钥认证
- 速率限制和使用量追踪
- 代理支持

### 网页自动化 (playwright_mcp)
- 智能网页自动化 MCP Server
- 自然语言转选择器
- DOM 变化监听
- 反爬虫机制（Camoufox）
- Task 流程管理
- CAPTCHA 处理
- Session 和指纹管理
