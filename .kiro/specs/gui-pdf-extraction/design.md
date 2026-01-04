# Design Document

## Overview

GUI PDF因子提取界面是对现有因子管理GUI的功能扩展,为量化研究员提供通过Web界面上传PDF/图片文档、使用OCR提取因子信息、并通过LLM解析自动创建因子的完整工作流。该设计在因子管理页面中新增"文档提取因子"标签页,集成现有的OCRExtractor和LLMParser后端服务,提供直观的文档处理和因子提取体验。

**用户**: 量化研究员将使用此功能从研究文档中快速提取和创建因子,避免手动输入因子信息。

**影响**: 扩展现有因子管理GUI,在`src/gui/pages/factors.py`中添加新的标签页和组件,扩展`src/gui/services/factor_service.py`添加文档提取服务方法,扩展`src/gui/utils/config.py`添加AI配置支持。

### Goals
- 提供端到端的文档到因子提取工作流(上传→OCR→LLM→创建)
- 复用现有的FactorManagementSystem后端服务(OCRExtractor, LLMParser)
- 保持与现有GUI架构和设计模式的一致性
- 提供清晰的工作流进度指示和错误处理
- 支持用户手动编辑和修正提取的因子信息

### Non-Goals
- 不创建独立的顶级页面(文档提取是因子管理的子功能)
- 不实现新的AI提取算法(复用现有的OCR和LLM)
- 不修改factor_management模块的后端接口
- 不实现文档版本管理或历史记录
- 不支持批量文档处理(单文档流)

## Architecture

### Existing Architecture Analysis

**当前架构模式**:
- GUI采用三层架构: Pages(视图) → Services(业务逻辑) → factor_management(数据访问)
- Marimo框架: 使用reactive cell模型,组件创建和值访问分离
- 状态管理: 通过`AppState` dataclass和`mo.state()`创建响应式状态
- 服务封装: `FactorService`封装`FactorManagementSystem`调用,处理错误和数据转换

**现有约束和集成点**:
- 必须遵循Marimo的组件创建顺序(先创建,后访问值)
- 必须通过`FactorService`访问后端功能,不直接调用`FactorManagementSystem`
- 配置管理通过`AppConfig`统一管理,持久化到YAML文件
- 因子管理页面使用`factor_tabs`(mo.ui.tabs)组织子功能

### Architecture Pattern & Boundary Map

**选择的架构模式**: 扩展现有三层架构,在因子管理页面添加新的标签页

**架构集成**:
- **Selected Pattern**: 扩展模式(Extension Pattern) - 在现有`factors.py`中添加新的tab和组件
- **Domain Boundaries**:
  - **UI Layer**: `src/gui/pages/factors.py` - 新增文档提取tab和相关组件
  - **Service Layer**: `src/gui/services/factor_service.py` - 新增文档提取服务方法
  - **Config Layer**: `src/gui/utils/config.py` - 扩展AppConfig添加AI配置
  - **Backend Layer**: `src/factor_management/` - 复用现有OCR和LLM功能(不修改)
- **Preserved Patterns**:
  - Marimo reactive cell模型
  - dataclass状态管理(`ExtractionPageState`)
  - 服务层封装模式
  - 组件创建和值访问分离
- **New Components Rationale**:
  - `ExtractionPageState`: 管理文档提取工作流状态(上传→OCR→LLM→创建)
  - `ExtractionComponents`: 文档提取页面组件集合
  - FactorService扩展方法: 封装OCR/LLM调用
- **Steering Compliance**:
  - 遵循steering文档中的组件设计规则(单一职责、清晰边界)
  - 使用类型注解(dataclass with field types)
  - 保持模块化设计,组件可独立测试

```mermaid
graph TB
    subgraph "GUI Layer"
        FactorsPage[因子管理页面<br/>factors.py]
        ExtractionTab[文档提取Tab<br/>extraction]
        ExtractionComponents[提取组件集合<br/>ExtractionComponents]
        ExtractionState[工作流状态<br/>ExtractionPageState]
    end

    subgraph "Service Layer"
        FactorService[FactorService<br/>factor_service.py]
        ExtractionMethods[提取方法<br/>extract_from_document<br/>parse_factor_from_markdown<br/>create_factor_from_extraction]
    end

    subgraph "Config Layer"
        AppConfig[AppConfig<br/>config.py]
        AIConfig[AI配置<br/>ocr_config, llm_config]
    end

    subgraph "Backend Layer"
        FactorManagementSystem[FactorManagementSystem<br/>system.py]
        OCRExtractor[OCRExtractor]
        LLMParser[LLMParser]
    end

    ExtractionTab --> ExtractionComponents
    ExtractionComponents --> ExtractionState
    ExtractionComponents --> FactorService
    FactorService --> ExtractionMethods
    ExtractionMethods --> FactorManagementSystem
    FactorManagementSystem --> OCRExtractor
    FactorManagementSystem --> LLMParser
    AppConfig --> AIConfig
    FactorService --> AppConfig

    style FactorsPage fill:#e1f5ff
    style FactorService fill:#fff4e1
    style FactorManagementSystem fill:#f0e1ff
```

### Technology Stack

| Layer | Choice / Version | Role in Feature | Notes |
|-------|------------------|-----------------|-------|
| Frontend / GUI | `marimo>=0.1.0` | 响应式UI框架 | 现有依赖,reactive cell模型 |
| State Management | Python `dataclasses` | 类型化状态管理 | 与现有AppState模式一致 |
| Backend Services | `factor_management` | OCR和LLM后端 | 现有模块,不修改 |
| Config | `yaml` (通过PyYAML) | AI配置持久化 | 扩展现有配置机制 |
| File Handling | Python `pathlib` | 文件上传和验证 | 标准库,支持跨平台 |

> 技术栈完全基于现有依赖,无新增外部依赖。

## System Flows

### 文档提取工作流

```mermaid
sequenceDiagram
    actor User
    participant ExtractionTab as 文档提取Tab
    participant ExtractionState as ExtractionPageState
    participant FactorService as FactorService
    participant FMS as FactorManagementSystem
    participant OCR as OCRExtractor
    participant LLM as LLMParser

    User->>ExtractionTab: 1. 上传PDF/图片
    ExtractionTab->>ExtractionState: 更新状态(uploaded)
    ExtractionTab->>User: 显示文件信息

    User->>ExtractionTab: 2. 点击"OCR提取"
    ExtractionTab->>FactorService: extract_from_document(file_path)
    FactorService->>FMS: 访问ocr属性
    FMS->>OCR: extract_from_pdf/image()
    OCR-->>FMS: Markdown内容
    FMS-->>FactorService: Markdown文本
    FactorService-->>ExtractionTab: Markdown内容
    ExtractionTab->>ExtractionState: 更新状态(ocr_extracted)
    ExtractionTab->>User: 显示Markdown预览

    User->>ExtractionTab: 3. 点击"LLM解析因子"
    ExtractionTab->>FactorService: parse_factor_from_markdown(markdown)
    FactorService->>FMS: 访问llm属性
    FMS->>LLM: parse_factor(markdown)
    LLM-->>FMS: FactorExtraction
    FMS-->>FactorService: FactorExtraction对象
    FactorService-->>ExtractionTab: 因子信息
    ExtractionTab->>ExtractionState: 更新状态(llm_parsed)
    ExtractionTab->>User: 填充因子编辑表单

    User->>ExtractionTab: 4. 编辑因子信息(可选)
    User->>ExtractionTab: 5. 点击"创建因子"
    ExtractionTab->>FactorService: create_factor_from_extraction(extraction)
    FactorService->>FMS: create_factor()
    FMS-->>FactorService: factor_id
    FactorService-->>ExtractionTab: 创建成功
    ExtractionTab->>ExtractionState: 更新状态(created)
    ExtractionTab->>User: 成功提示,跳转因子列表
```

**关键流程决策**:
- **步骤顺序**: 强制顺序(上传→OCR→LLM→创建),确保每步输入有效
- **错误处理**: 任何步骤失败后,保留已完成状态,允许重试
- **状态持久化**: 使用`mo.state()`确保状态在Marimo reactive context中保持
- **用户中断**: 允许用户在任何步骤停止或重新开始

### 配置管理流程

```mermaid
sequenceDiagram
    actor Admin
    participant Sidebar as 设置侧边栏
    participant ConfigUI as AI配置UI
    participant AppConfig as AppConfig
    participant FactorService as FactorService
    participant FMS as FactorManagementSystem

    Admin->>Sidebar: 访问设置页面
    Sidebar->>ConfigUI: 显示AI配置分组
    ConfigUI->>AppConfig: 加载ocr_config, llm_config

    Admin->>ConfigUI: 输入API密钥和端点
    Admin->>ConfigUI: 点击"测试连接"
    ConfigUI->>FactorService: test_api_connection(config)
    FactorService->>FMS: 创建临时实例测试
    FMS-->>FactorService: 连接结果
    FactorService-->>ConfigUI: 显示成功/失败

    Admin->>ConfigUI: 点击"保存配置"
    ConfigUI->>AppConfig: 更新ocr_config, llm_config
    AppConfig->>AppConfig: save_config()持久化到YAML
    ConfigUI->>Admin: 显示保存成功
```

## Requirements Traceability

| Requirement | Summary | Components | Interfaces | Flows |
|-------------|---------|------------|------------|-------|
| 1 | 文档上传功能 | ExtractionTab, FileUploadComponent | mo.ui.file | 文档提取工作流(步骤1) |
| 2 | OCR提取处理 | ExtractionTab, FactorService.extract_from_document | FMS.ocr.extract_from_pdf/image | 文档提取工作流(步骤2) |
| 3 | LLM解析因子信息 | ExtractionTab, FactorService.parse_factor_from_markdown, EditForm | FMS.llm.parse_factor | 文档提取工作流(步骤3) |
| 4 | 因子信息编辑 | ExtractionTab, EditForm, ParameterTable | mo.ui.text/number/dropdown | 文档提取工作流(步骤4) |
| 5 | 因子创建和保存 | ExtractionTab, FactorService.create_factor_from_extraction | FMS.create_factor | 文档提取工作流(步骤5) |
| 6 | 工作流状态管理 | ExtractionPageState, StepIndicator | mo.state(), mo.callout | 文档提取工作流(全流程) |
| 7 | 提取结果预览 | ExtractionTab, PreviewPanel | mo.ui.text(readonly) | 文档提取工作流(步骤2-3) |
| 8 | 错误处理和用户引导 | ExtractionTab, FactorService | mo.callout, Error Messages | 所有流程 |
| 9 | 配置集成 | Sidebar, AIConfigUI, AppConfig | mo.ui.text/number, save_config | 配置管理流程 |
| 10 | 集成和扩展性 | ExtractionTab, FactorService, AppConfig | Existing APIs | 跨标签页状态保持 |

## Components and Interfaces

### GUI Layer

#### ExtractionPageState

| Field | Detail |
|-------|--------|
| Intent | 管理文档提取工作流的状态和数据 |
| Requirements | 6 |
| Owner / Reviewers | GUI Team |

**Responsibilities & Constraints**
- 跟踪当前工作流步骤(uploaded/ocr_extracted/llm_parsed/created)
- 存储上传文件路径、OCR内容、LLM解析结果
- 管理错误消息和加载状态
- 通过`mo.state()`创建响应式状态实例

**Dependencies**
- Inbound: ExtractionComponents — 状态访问和更新 (P0)
- Outbound: 无
- External: marimo.mo — 响应式状态管理 (P0)

**Contracts**: State [x]

##### State Management
```python
@dataclass
class ExtractionPageState:
    """文档提取页面状态

    Attributes:
        current_step: 当前步骤 (uploaded/ocr_extracted/llm_parsed/created)
        file_path: 上传的文件路径
        file_name: 文件名
        file_size: 文件大小(字节)
        markdown_content: OCR提取的Markdown内容
        factor_extraction: LLM解析的因子信息(FactorExtraction)
        error_message: 错误消息
        is_processing: 是否正在处理中
    """
    current_step: str = "uploaded"
    file_path: Optional[str] = None
    file_name: Optional[str] = None
    file_size: int = 0
    markdown_content: str = ""
    factor_extraction: Optional[FactorExtraction] = None
    error_message: str = ""
    is_processing: bool = False
```

- **State Model**: 不可变dataclass,通过创建新实例更新状态
- **Persistence & Consistency**: Marimo reactive context管理,无需手动持久化
- **Concurrency Strategy**: 单线程UI,通过`is_processing`标志防止重复提交

**Implementation Notes**
- **Integration**: 在`create_extraction_page_components()`中通过`mo.state()`创建
- **Validation**: 状态转换时验证前置条件(如OCR前必须有文件)
- **Risks**: 状态更新时确保创建新实例而非修改属性

---

#### ExtractionComponents

| Field | Detail |
|-------|--------|
| Intent | 文档提取页面所有UI组件的集合 |
| Requirements | 1-8 |
| Owner / Reviewers | GUI Team |

**Responsibilities & Constraints**
- 组织所有文档提取相关的UI组件
- 提供统一的组件访问接口
- 确保组件创建顺序符合Marimo要求

**Dependencies**
- Inbound: ExtractionTab — 组件访问 (P0)
- Outbound: ExtractionPageState — 状态读写 (P0)
- External: marimo.mo — UI组件库 (P0)

**Contracts**: UI Components [x]

##### Component Collection
```python
@dataclass
class ExtractionComponents:
    """文档提取页面组件集合

    Attributes:
        file_upload: 文件上传组件
        ocr_button: OCR提取按钮
        llm_button: LLM解析按钮
        save_button: 保存因子按钮
        reset_button: 重新开始按钮
        markdown_preview: Markdown预览文本框
        json_preview: JSON预览文本框
        factor_form: 因子编辑表单组件集合
    """
    file_upload: Any
    ocr_button: Any
    llm_button: Any
    save_button: Any
    reset_button: Any
    markdown_preview: Any
    json_preview: Any
    factor_form: Dict[str, Any]  # 表单字段组件集合
```

- **Component Types**: 所有组件为`mo.ui.*`类型(Any)
- **Lifecycle**: 在`create_extraction_page_components()`中创建,在整个会话中复用

**Implementation Notes**
- **Integration**: 组件创建和值访问必须分离到不同Marimo cells
- **Validation**: 确保所有组件在访问`.value`之前已创建
- **Risks**: 组件创建顺序错误会导致Marimo运行时错误

---

### Service Layer

#### FactorService (扩展)

| Field | Detail |
|-------|--------|
| Intent | 封装文档提取相关的业务逻辑,协调OCR、LLM和因子创建 |
| Requirements | 2, 3, 5, 8, 9 |
| Owner / Reviewers | Backend Team |

**Responsibilities & Constraints**
- 提供文档提取的完整工作流API
- 封装`FactorManagementSystem`的OCR和LLM调用
- 处理API错误和重试逻辑
- 转换后端数据模型为GUI友好格式

**Dependencies**
- Inbound: ExtractionTab — 调用提取服务 (P0)
- Outbound: FactorManagementSystem — 访问ocr/llm属性 (P0)
- External: factor_management models — 数据类型 (P1)

**Contracts**: Service [x]

##### Service Interface
```python
class FactorService:
    # ... 现有方法 ...

    def extract_from_document(
        self,
        file_path: str,
    ) -> tuple[bool, str, Optional[str]]:
        """从文档提取Markdown内容(OCR)

        Args:
            file_path: 文档路径(PDF或图片)

        Returns:
            (成功标志, Markdown内容/错误消息, None)

        Raises:
            ValueError: 文件格式不支持或文件不存在
            OCRAPIError: OCR API调用失败
        """
        # 实现逻辑
        pass

    def parse_factor_from_markdown(
        self,
        markdown: str,
    ) -> tuple[bool, Union[FactorExtraction, str]]:
        """从Markdown解析因子信息(LLM)

        Args:
            markdown: OCR提取的Markdown内容

        Returns:
            (成功标志, FactorExtraction对象或错误消息)

        Raises:
            LLMAPIError: LLM API调用失败
        """
        # 实现逻辑
        pass

    def create_factor_from_extraction(
        self,
        extraction: FactorExtraction,
        edits: Optional[Dict[str, Any]] = None,
    ) -> tuple[bool, Union[str, Exception]]:
        """从提取结果创建因子

        Args:
            extraction: LLM解析的因子信息
            edits: 用户手动编辑的字段(可选)

        Returns:
            (成功标志, factor_id或异常对象)

        Raises:
            DuplicateFactorNameError: 因子名称已存在
            InvalidFactorDataError: 因子数据验证失败
        """
        # 实现逻辑
        pass

    def test_api_connection(
        self,
        config_type: Literal["ocr", "llm"],
        config: Union[OCRConfig, LLMConfig],
    ) -> tuple[bool, str]:
        """测试API连接

        Args:
            config_type: "ocr" 或 "llm"
            config: OCR或LLM配置

        Returns:
            (成功标志, 消息)
        """
        # 实现逻辑
        pass
```

- **Preconditions**:
  - `extract_from_document`: 文件存在且格式支持
  - `parse_factor_from_markdown`: Markdown非空
  - `create_factor_from_extraction`: extraction包含必填字段(name)
- **Postconditions**:
  - 成功时返回正确的数据类型
  - 失败时返回可操作的错误消息
- **Invariants**:
  - OCR/LLM配置必须通过AppConfig传递
  - 所有API调用有超时控制(30秒)

**Implementation Notes**
- **Integration**: 使用`self.system.ocr`和`self.system.llm`访问AI组件
- **Validation**: 在调用API前验证输入参数
- **Risks**: API超时或密钥无效需要优雅降级,提供重试机制

---

### Config Layer

#### AppConfig (扩展)

| Field | Detail |
|-------|--------|
| Intent | 管理应用配置,包括AI提取配置 |
| Requirements | 9 |
| Owner / Reviewers | Config Team |

**Responsibilities & Constraints**
- 持久化OCR和LLM配置到YAML文件
- 提供配置的运行时访问和修改
- 验证配置格式有效性

**Dependencies**
- Inbound: Sidebar, FactorService — 配置读写 (P0)
- Outbound: YAML文件 — 配置持久化 (P0)
- External: factor_management models — 配置数据类 (P0)

**Contracts**: State [x]

##### State Management
```python
@dataclass
class AppConfig:
    """应用配置

    扩展字段:
        ocr_config: OCR配置
        llm_config: LLM配置
    """
    # ... 现有字段 ...

    # AI提取配置
    ocr_config: Optional[OCRConfig] = None
    llm_config: Optional[LLMConfig] = None
```

- **State Model**: 不可变dataclass,通过`save_config()`持久化
- **Persistence & Consistency**: YAML文件存储,原子写入
- **Concurrency Strategy**: 单进程加载/保存,无并发问题

**Implementation Notes**
- **Integration**: 在Sidebar设置页面添加"AI提取配置"分组
- **Validation**: 保存前验证API密钥格式(非空、长度合理)
- **Risks**: 配置文件损坏需要提供默认值和恢复机制

---

## Data Models

### Domain Model

#### ExtractionPageState (工作流状态聚合)

**聚合根**: `ExtractionPageState`
- 职责: 管理文档提取工作流的完整状态
- 不变量: `current_step`必须遵循有效转换路径

**实体**:
- `ExtractionPageState`: 状态聚合根
- `FactorExtraction`: LLM解析结果(来自后端)

**值对象**:
- `OCRConfig`: OCR配置(来自后端)
- `LLMConfig`: LLM配置(来自后端)

**领域事件**: 无(同步工作流,无事件发布)

**业务规则 & 不变量**:
- 步骤转换: `uploaded → ocr_extracted → llm_parsed → created`
- 文件路径: OCR前必须有有效`file_path`
- Markdown内容: LLM前必须有非空`markdown_content`
- 因子创建: 保存前必须有有效`factor_extraction`

---

### Logical Data Model

**Structure Definition**:
- `ExtractionPageState`包含工作流状态和中间数据
- `FactorExtraction`包含提取的因子信息(来自`factor_management.models.extraction`)
- 关系: 1:1 (一个工作流对应一个提取结果)

**Attributes and Types**:
```python
ExtractionPageState:
  - current_step: str (enum: uploaded/ocr_extracted/llm_parsed/created)
  - file_path: Optional[str]
  - file_name: Optional[str]
  - file_size: int
  - markdown_content: str
  - factor_extraction: Optional[FactorExtraction]
  - error_message: str
  - is_processing: bool

FactorExtraction (from backend):
  - name: Optional[str]
  - description: Optional[str]
  - category_suggestion: Optional[str]
  - formula: Optional[str]
  - parameters: Dict[str, Any]
  - data_requirements: Optional[str]
  - expected_performance: Optional[str]
  - confidence: float
  - missing_fields: List[str]
```

**Natural Keys**: 无(使用Marimo state管理,无需持久化键)

**Referential Integrity**: 无跨聚合引用

---

### Physical Data Model

**存储**: 无需持久化(状态在Marimo reactive context中管理)

**配置持久化**:
- 文件: `~/.vbt_backtest/config.yaml`
- 格式: YAML
- 字段: `ocr_config`, `llm_config`

---

### Data Contracts & Integration

**API Data Transfer**:
- GUI ↔ Service: Python对象直接传递(同一进程)
- Service ↔ Backend: Python对象直接传递

**Request/Response Schemas**:
- `extract_from_document(file_path: str) -> tuple[bool, str, Optional[str]]`
- `parse_factor_from_markdown(markdown: str) -> tuple[bool, Union[FactorExtraction, str]]`
- `create_factor_from_extraction(extraction, edits) -> tuple[bool, Union[str, Exception]]`

**Validation Rules**:
- 文件上传: 支持`.pdf`, `.png`, `.jpg`, `.jpeg`,大小≤10MB
- OCR内容: 非空字符串
- 因子创建: `name`必填,其他字段可选

---

## Error Handling

### Error Strategy

**原则**: Fail Fast with Graceful Degradation
- 配置错误: 提前验证,显示配置指引
- API错误: 捕获异常,显示用户友好的错误消息
- 网络超时: 超时控制(30秒),提供重试选项
- 验证错误: 字段级提示,高亮错误字段

### Error Categories and Responses

**User Errors (4xx)**:
- 文件格式不支持 → 显示"不支持的文件格式,请上传PDF或图片"
- 文件过大(>10MB) → 显示"文件过大,请上传小于10MB的文件"
- API密钥未配置 → 显示"请先在设置中配置DeepSeek API密钥"并提供链接
- 因子名称重复 → 显示"因子名称已存在,请修改后重试"

**System Errors (5xx)**:
- OCR API失败 → 显示"OCR API调用失败: {error.details},请检查网络或稍后重试"
- LLM API失败 → 显示"LLM API调用失败: {error.details},请检查网络或稍后重试"
- 数据库连接失败 → 显示"数据库连接失败: {error.message}"
- 网络超时 → 显示"请求超时,请检查网络连接或稍后重试"

**Business Logic Errors (422)**:
- LLM无法提取字段 → 显示警告"部分字段未提取到,请手动补充",允许继续
- 因子数据验证失败 → 高亮错误字段,显示验证消息

**Process Flow Visualization**:

```mermaid
flowchart TD
    Start[用户操作] --> CheckConfig{配置检查}
    CheckConfig -->|未配置| ShowConfigError[显示配置错误<br/>并提供设置链接]
    CheckConfig -->|已配置| ExecuteAction[执行操作]

    ExecuteAction --> APICall{API调用}
    APICall -->|超时| ShowTimeout[显示超时错误<br/>提供重试按钮]
    APICall -->|失败| CheckErrorType{错误类型}

    CheckErrorType -->|OCR/LLM| ShowAPIError[显示API错误详情<br/>保留工作流状态]
    CheckErrorType -->|数据库| ShowDBError[显示数据库错误<br/>保留表单数据]
    CheckErrorType -->|验证| ShowValidationError[高亮错误字段<br/>显示验证消息]

    ShowTimeout --> OfferRetry[提供重试选项]
    ShowAPIError --> OfferRetry
    ShowDBError --> OfferRetry
    ShowValidationError --> WaitForFix[等待用户修正]

    OfferRetry -->|用户重试| ExecuteAction
    OfferRetry -->|用户取消| End[结束]
    WaitForFix --> End
    ShowConfigError --> End
```

### Monitoring

**Error Tracking**:
- 所有错误通过`mo.callout()`显示在UI上
- 错误消息记录到Python日志(logging模块)
- API调用失败时记录请求参数和响应

**Logging**:
- 级别: ERROR for API失败, WARN for 验证错误, INFO for 操作成功
- 格式: `{timestamp} [{level}] {component}: {message}`
- 输出: 控制台(开发环境),文件(生产环境,可选)

**Health Monitoring**:
- 配置测试连接功能(Requirement 9.5)
- 定期检查API密钥有效性(可选,通过后台任务)

---

## Testing Strategy

### Unit Tests
- **FactorService扩展方法**:
  1. `extract_from_document()` - Mock OCR API,验证返回Markdown内容
  2. `parse_factor_from_markdown()` - Mock LLM API,验证返回FactorExtraction
  3. `create_factor_from_extraction()` - Mock FMS,验证因子创建
  4. `test_api_connection()` - Mock API调用,验证连接测试逻辑
- **错误处理**:
  5. API超时场景 - 验证超时控制和错误消息
  6. API密钥无效场景 - 验证配置验证逻辑
- **数据验证**:
  7. 文件格式验证 - 验证支持的格式列表
  8. 文件大小限制 - 验证10MB限制

### Integration Tests
1. **OCR提取流程** - 上传文件 → OCR → 获取Markdown
2. **LLM解析流程** - Markdown → LLM → 获取FactorExtraction
3. **完整工作流** - 上传 → OCR → LLM → 创建因子
4. **配置持久化** - 保存配置 → 重启应用 → 验证配置加载
5. **错误恢复** - API失败 → 修正配置 → 重试成功

### E2E/UI Tests
1. **文档上传** - 选择文件 → 验证文件信息显示
2. **OCR提取** - 点击按钮 → 验证进度显示 → 验证Markdown预览
3. **LLM解析** - 点击按钮 → 验证进度显示 → 验证表单填充
4. **因子编辑** - 修改字段 → 验证实时验证 → 验证JSON预览
5. **因子创建** - 提交表单 → 验证成功提示 → 验证跳转列表
6. **配置管理** - 输入API密钥 → 测试连接 → 保存配置

### Performance/Load
- **大文件处理**: 上传10MB PDF,验证处理时间<30秒
- **并发限制**: 单用户场景,无并发需求
- **内存使用**: OCR后Markdown内容<1MB,验证内存占用正常

---

## Security Considerations

_本功能处理用户上传的文档和API密钥,需考虑安全和隐私保护。_

**API密钥保护**:
- 存储位置: 本地YAML文件(`~/.vbt_backtest/config.yaml`),权限600
- 传输: API密钥通过HTTPS传输(DeepSeek API要求)
- UI显示: 密钥输入框使用password类型,不显示明文
- 日志记录: 不记录API密钥到日志文件

**文件上传安全**:
- 文件类型验证: 通过扩展名(.pdf, .png, .jpg, .jpeg)和文件头双重验证
- 文件大小限制: 10MB上限,防止DoS
- 文件内容扫描: 不实现(本地可信环境)
- 存储位置: 临时文件,处理后自动清理

**API调用安全**:
- 超时控制: 30秒超时,防止长时间挂起
- 重试策略: 不自动重试,避免API配额浪费
- 错误消息: 不暴露敏感信息(API密钥片段)

**数据隐私**:
- 文档内容: 仅发送到DeepSeek API,不存储到其他地方
- 提取的因子信息: 存储到本地SQLite数据库,不上传到云端
- 用户数据: 不收集使用统计或诊断数据

---

## Performance & Scalability

_单用户桌面应用,性能目标是流畅的交互体验。_

**Target Metrics**:
- 文件上传响应时间: <1秒
- OCR处理时间: <30秒(10MB PDF)
- LLM解析时间: <20秒(典型Markdown)
- 因子创建时间: <1秒
- UI响应时间: <100ms(按钮点击到状态更新)

**Scaling Approaches**:
- 水平扩展: 不适用(单用户应用)
- 垂直扩展: 多核CPU可加速OCR处理(如果支持并行)

**Caching Strategies**:
- Markdown内容: 缓存在`ExtractionPageState.markdown_content`(会话级别)
- LLM解析结果: 缓存在`ExtractionPageState.factor_extraction`(会话级别)
- 配置文件: 缓存在内存(AppConfig实例),修改后重新加载

**Optimization Techniques**:
- 懒加载: AI组件(OCR/LLM)在首次使用时初始化
- 异步处理: 使用Marimo的异步cell避免UI阻塞(如果支持)
- 进度提示: 显示"处理中..."状态,改善用户体验

---

## Migration Strategy

_配置文件迁移: 如果用户已有旧版配置文件,需要添加新的AI配置字段。_

**Phase 1: 配置文件扩展**
- 读取现有`config.yaml`,如果不存在`ocr_config`和`llm_config`字段,添加默认值(Null)
- 不影响现有配置(向后兼容)

**Phase 2: 数据库Schema**
- 无需迁移(不修改factor_management数据库schema)

**Phase 3: 用户引导**
- 首次访问文档提取Tab时,如果AI配置未设置,显示配置指引

**Rollback Triggers**:
- Marimo应用无法启动: 回滚到之前的`app.py`版本
- 配置文件损坏: 删除配置文件,使用默认值重新生成

**Validation Checkpoints**:
- Phase 1后: 验证配置文件包含`ocr_config`和`llm_config`字段
- Phase 2后: 验证数据库连接正常
- Phase 3后: 验证文档提取Tab可访问,配置指引显示

---

## Supporting References

### FactorExtraction Schema (来自后端)

详见 `src/factor_management/models/extraction.py`:

```python
@dataclass
class FactorExtraction:
    """LLM提取的因子信息"""
    name: Optional[str] = None
    description: Optional[str] = None
    category_suggestion: Optional[str] = None
    formula: Optional[str] = None
    parameters: Dict[str, Any] = field(default_factory=dict)
    data_requirements: Optional[str] = None
    expected_performance: Optional[str] = None
    confidence: float = 0.0
    missing_fields: List[str] = field(default_factory=list)
```

### OCRConfig & LLMConfig Schema (来自后端)

详见 `src/factor_management/models/extraction.py`:

```python
@dataclass
class OCRConfig:
    """OCR配置"""
    api_key: str
    api_base: str = "https://api.deepseek.com/v1"
    model: str = "deepseek-chat"
    timeout: int = 30

@dataclass
class LLMConfig:
    """LLM配置"""
    api_key: str
    api_base: str = "https://api.deepseek.com/v1"
    model: str = "deepseek-chat"
    timeout: int = 30
    temperature: float = 0.7
    max_tokens: int = 2000
```

### Marimo UI组件API

详见 `src/gui/main.py` 中的组件使用示例:
- `mo.ui.file(filetypes=[...])` - 文件上传
- `mo.ui.button(label=..., kind=...)` - 按钮
- `mo.ui.text/number/dropdown` - 表单输入
- `mo.callout(..., kind=...)` - 消息提示
- `mo.vstack/hstack([...], gap=...)` - 布局
