# Research & Design Decisions Template

---

**Purpose**: Capture discovery findings, architectural investigations, and rationale that inform the technical design.

**Usage**:
- Log research activities and outcomes during the discovery phase.
- Document design decision trade-offs that are too detailed for `design.md`.
- Provide references and evidence for future audits or reuse.

---

## Summary
- **Feature**: `gui-pdf-extraction`
- **Discovery Scope**: Extension (扩展现有GUI模块)
- **Key Findings**:
  - 现有GUI使用Marimo框架,采用组件化架构,通过`app.py`统一管理应用状态和页面渲染
  - 后端已完整实现OCRExtractor和LLMParser,FactorManagementSystem提供统一的`ocr`和`llm`属性访问
  - 因子管理页面已存在,需要在其中添加新的"文档提取因子"标签页
  - 配置管理通过`gui/utils/config.py`实现,支持OCR和LLM配置扩展
  - Marimo的响应式模型要求组件创建和值访问分离到不同的cells

## Research Log

### Marimo框架组件状态管理
- **Context**: 需要了解Marimo框架的UI组件状态管理机制,以设计文档提取工作流
- **Sources Consulted**:
  - 现有代码: `src/gui/main.py` (Marimo主应用结构)
  - 现有代码: `src/gui/pages/factors.py` (因子管理页面组件)
  - 现有代码: `src/gui/app.py` (应用状态管理)
- **Findings**:
  - Marimo使用reactive cell模型,每个cell是独立的代码单元
  - UI组件必须先创建(在单独的cell中),然后在后续cell中访问`.value`属性
  - 组件创建和值访问分离避免循环依赖问题
  - 应用状态通过`AppState` dataclass管理,使用`mo.state()`创建响应式状态
  - 页面组件通过`create_*_page_components()`函数创建,返回组件集合
- **Implications**:
  - 文档提取工作流组件需要创建专用的dataclass管理状态
  - OCR/LLM处理按钮需要在独立cells中创建和访问值
  - 文件上传组件需要支持文件路径传递给后端处理

### FactorManagementSystem集成
- **Context**: 确认后端API接口和能力范围
- **Sources Consulted**:
  - 代码: `src/factor_management/system.py`
  - 需求: `.kiro/specs/factor-management-system/requirements.md`
- **Findings**:
  - `FactorManagementSystem`提供`ocr`和`llm`属性,懒加载AI组件
  - `OCRExtractor`支持`extract_from_pdf(pdf_path)`和`extract_from_image(image_path)`
  - `LLMParser`支持`parse_factor(markdown: str)`返回`FactorExtraction`对象
  - `FactorManagementSystem.extract_factor_from_document()`提供完整工作流
  - OCR和LLM配置通过`OCRConfig`和`LLMConfig` dataclass传递
- **Implications**:
  - GUI服务层需要封装`FactorManagementSystem`调用
  - 配置管理需要扩展以支持AI配置持久化
  - 错误处理需要捕获`OCRAPIError`和`LLMAPIError`

### 现有GUI架构模式
- **Context**: 理解现有GUI的组织方式以保持一致性
- **Sources Consulted**:
  - 代码: `src/gui/app.py` (应用主入口)
  - 代码: `src/gui/services/factor_service.py` (服务层封装)
  - 代码: `src/gui/pages/factors.py` (因子管理页面)
- **Findings**:
  - 三层架构: Pages(视图) → Services(业务逻辑) → factor_management(数据访问)
  - 每个页面有对应的`create_*_page_components()`创建组件集合
  - 组件集合通过dataclass组织(如`FactorPageState`)
  - 服务层封装后端调用,处理错误和数据转换
  - 配置通过`AppConfig`统一管理,支持运行时修改和持久化
- **Implications**:
  - 需要创建`ExtractionPageState` dataclass管理工作流状态
  - 需要扩展`FactorService`添加文档提取相关方法
  - 需要扩展`AppConfig`添加OCR/LLM配置字段
  - 新增标签页应在`factors.py`中添加,保持与现有因子管理功能的一致性

### 文件上传和预览
- **Context**: Marimo文件上传组件的使用方式
- **Sources Consulted**:
  - 代码: `src/gui/main.py` (文件上传组件示例)
  - Marimo文档: `mo.ui.file` 组件API
- **Findings**:
  - `mo.ui.file(filetypes=[...])`创建文件上传组件
  - 组件的`.value`返回文件路径字典或None
  - 支持通过`filetypes`参数限制文件类型
  - 文件内容读取需要通过标准Python文件IO
- **Implications**:
  - 文档提取需要支持`.pdf`, `.png`, `.jpg`, `.jpeg`格式
  - 文件大小限制需要在GUI层实现(10MB)
  - PDF预览需要显示页数,图片预览需要显示缩略图

### 配置管理扩展
- **Context**: 现有配置管理机制和扩展点
- **Sources Consulted**:
  - 代码: `src/gui/utils/config.py`
  - 代码: `src/factor_management/models/extraction.py` (OCRConfig, LLMConfig)
- **Findings**:
  - `AppConfig` dataclass管理所有应用配置
  - 配置持久化到YAML文件(默认路径: `~/.vbt_backtest/config.yaml`)
  - `load_config()`和`save_config()`处理配置序列化
  - `OCRConfig`和`LLMConfig`已定义,包含API密钥、端点等字段
- **Implications**:
  - `AppConfig`需要添加`ocr_config: Optional[OCRConfig]`和`llm_config: Optional[LLMConfig]`
  - 配置UI需要在设置页面添加"AI提取配置"分组
  - 需要提供API连接测试功能

## Architecture Pattern Evaluation

| Option | Description | Strengths | Risks / Limitations | Notes |
|--------|-------------|-----------|---------------------|-------|
| 扩展现有标签页 | 在因子管理页面添加新的tab | 保持一致性,复用现有服务层 | 可能导致单文件过大 | **推荐**,最小改动 |
| 独立页面 | 创建新的文档提取页面 | 职责分离清晰 | 需要修改导航结构,增加复杂度 | 不推荐,功能属于因子管理 |
| 弹窗/模态框 | 从因子列表触发文档提取弹窗 | 不占用页面空间 | 不适合多步骤工作流 | 不推荐,流程复杂 |

## Design Decisions

### Decision: 扩展因子管理页面而非创建独立页面
- **Context**: 需要确定文档提取功能的UI位置
- **Alternatives Considered**:
  1. 独立页面 - 创建新的顶级标签页
  2. 扩展因子管理 - 在现有因子管理页面添加tab
  3. 弹窗模式 - 从因子列表触发
- **Selected Approach**: 在因子管理页面的`factor_tabs`中添加新tab `"extraction": "📄 文档提取因子"`
- **Rationale**:
  - 文档提取是因子创建的一种方式,属于因子管理范畴
  - 复用现有的因子服务层和配置管理
  - 保持应用导航结构简单(3个顶级标签页)
  - 与现有的"因子列表"、"分类管理"、"导入导出"tab保持一致
- **Trade-offs**:
  - 优点: 最小化架构改动,保持一致性
  - 缺点: `factors.py`文件可能变长
- **Follow-up**: 监控文件大小,必要时将组件提取到独立模块

### Decision: 创建专用ExtractionPageState管理工作流状态
- **Context**: 文档提取包含多个步骤,需要跟踪工作流状态
- **Alternatives Considered**:
  1. 使用全局AppState - 简单但违反单一职责
  2. 使用Marimo的mo.state() - 响应式但类型不明确
  3. 创建专用dataclass - 类型安全且职责清晰
- **Selected Approach**: 创建`ExtractionPageState` dataclass,包含:
  - `current_step`: 当前步骤(uploaded/ocr_extracted/llm_parsed/created)
  - `file_path`: 上传文件路径
  - `markdown_content`: OCR提取的Markdown
  - `factor_extraction`: LLM解析的因子信息
  - `error_message`: 错误消息
- **Rationale**:
  - 类型安全,IDE支持良好
  - 可以定义清晰的字段和类型
  - 便于序列化和持久化(如果需要)
  - 与现有的`FactorPageState`模式一致
- **Trade-offs**:
  - 优点: 类型安全,代码清晰
  - 缺点: 需要手动管理状态更新
- **Follow-up**: 确保所有状态更新通过专用的setter函数

### Decision: 通过FactorService封装文档提取逻辑
- **Context**: GUI层需要调用后端的OCR和LLM功能
- **Alternatives Considered**:
  1. 直接调用FactorManagementSystem - 紧耦合
  2. 创建独立的ExtractionService - 职责分离
  3. 扩展FactorService - 复用现有封装
- **Selected Approach**: 在`FactorService`中添加方法:
  - `extract_from_document(file_path: str) -> str` - OCR提取
  - `parse_factor_from_markdown(markdown: str) -> FactorExtraction` - LLM解析
  - `create_factor_from_extraction(extraction: FactorExtraction) -> str` - 创建因子
- **Rationale**:
  - 复用现有的`FactorService`错误处理和数据转换逻辑
  - 保持服务层的统一接口
  - 避免创建过多的服务类
  - 与现有的`create_factor()`、`update_factor()`等方法保持一致
- **Trade-offs**:
  - 优点: 代码组织清晰,减少类数量
  - 缺点: `FactorService`职责增加
- **Follow-up**: 监控`FactorService`复杂度,必要时拆分

### Decision: 工作流步骤指示器使用静态文本而非动态组件
- **Context**: 需要显示4步骤工作流进度
- **Alternatives Considered**:
  1. Marimo stepper组件 - 无内置组件
  2. 动态UI组件 - 复杂度高
  3. 静态Markdown文本 - 简单但不交互
  4. 条件渲染的callout - 平衡
- **Selected Approach**: 使用`mo.callout()`配合条件渲染显示步骤状态:
  - 当前步骤: 绿色成功callout
  - 进行中步骤: 蓝色信息callout
  - 待开始步骤: 灰色警告callout
  - 失败步骤: 红色错误callout
- **Rationale**:
  - Marimo没有内置stepper组件
  - callout提供清晰的视觉反馈
  - 实现简单,维护成本低
  - 与现有的错误提示风格一致
- **Trade-offs**:
  - 优点: 简单可靠,风格一致
  - 缺点: 交互性有限(不可点击跳转)
- **Follow-up**: 如果用户体验不佳,考虑自定义CSS样式增强

## Risks & Mitigations
- **Marimo组件创建顺序错误** → 严格遵循组件创建和值访问分离模式,参考现有代码
- **OCR/LLM API配置缺失** → 在组件初始化时检查配置,显示明确的配置指引
- **大文件处理性能问题** → 在GUI层限制文件大小(10MB),显示处理进度
- **工作流状态丢失** → 使用Marimo的`mo.state()`创建响应式状态,确保状态持久化
- **用户体验不一致** → 复用现有的UI组件和样式模式,保持视觉一致性

## References
- [Marimo Documentation](https://docs.marimo.io/) - UI组件和状态管理
- [factor_management需求](.kiro/specs/factor-management-system/requirements.md) - 后端API参考
- [现有GUI架构](src/gui/app.py) - 架构模式参考
