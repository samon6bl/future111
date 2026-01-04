# Design Document: Factor Management System

## Overview

因子管理系统是VectorBT回测框架的扩展模块，提供因子的全生命周期管理能力。系统采用分层架构，核心包括：

1. **因子管理层** - 因子CRUD、分类管理、回测记录追踪
2. **文档管理层** - 回测文档存储、检索、全文搜索
3. **AI提取层** - OCR转换、LLM信息提取
4. **持久化层** - SQLite存储、导入导出

系统通过装饰器/钩子机制与现有回测框架无缝集成，自动记录回测结果。

## Architecture

```mermaid
graph TB
    subgraph "Factor Management System"
        FM[FactorManager] --> FR[FactorRepository]
        FM --> CM[CategoryManager]
        FM --> BRM[BacktestRecordManager]
        
        DM[DocumentManager] --> DS[DocumentStorage]
        DM --> FTS[FullTextSearch]
        
        AI[AIExtractor] --> OCR[OCRExtractor]
        AI --> LLM[LLMParser]
    end
    
    subgraph "Persistence Layer"
        FR --> DB[(SQLite)]
        DS --> FS[FileSystem]
        DB --> Migration[SchemaMigration]
    end
    
    subgraph "Existing Framework"
        VBT[VectorBTBacktester] --> BR[BacktestResult]
        BR --> RIC[RankICResult]
    end
    
    FM -.->|Integration Hook| VBT
    BRM -->|Accepts| BR
```

## Components and Interfaces

### 1. Factor Entity

```python
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any
from datetime import datetime
from enum import Enum
import uuid

class FactorStatus(Enum):
    """因子状态"""
    DRAFT = "draft"           # 草稿
    ACTIVE = "active"         # 活跃
    DEPRECATED = "deprecated" # 已废弃
    ARCHIVED = "archived"     # 已归档


@dataclass
class Factor:
    """因子实体"""
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    name: str = ""
    description: str = ""
    category_id: Optional[str] = None
    formula: Optional[str] = None
    parameters: Dict[str, Any] = field(default_factory=dict)
    data_requirements: List[str] = field(default_factory=list)
    status: FactorStatus = FactorStatus.DRAFT
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)
    metadata: Dict[str, Any] = field(default_factory=dict)
```

### 2. Category Entity

```python
@dataclass
class Category:
    """因子分类"""
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    name: str = ""
    description: str = ""
    parent_id: Optional[str] = None  # 支持层级结构
    created_at: datetime = field(default_factory=datetime.now)
    
    # 预定义分类常量
    UNCATEGORIZED = "uncategorized"
```

### 3. BacktestRecord Entity

```python
@dataclass
class BacktestRecord:
    """回测记录"""
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    factor_id: str = ""
    
    # 回测参数
    params: Dict[str, Any] = field(default_factory=dict)
    
    # 核心指标（来自BacktestResult）
    total_return: float = 0.0
    sharpe_ratio: float = 0.0
    max_drawdown: float = 0.0
    win_rate: float = 0.0
    trade_count: int = 0
    
    # RankIC指标（来自RankICResult）
    rank_ic_mean: Optional[float] = None
    rank_ic_std: Optional[float] = None
    rank_ic_ir: Optional[float] = None
    positive_ratio: Optional[float] = None
    
    # 元数据
    created_at: datetime = field(default_factory=datetime.now)
    notes: str = ""
    tags: List[str] = field(default_factory=list)
    
    @classmethod
    def from_backtest_result(cls, factor_id: str, result: 'BacktestResult') -> 'BacktestRecord':
        """从BacktestResult创建记录"""
        record = cls(
            factor_id=factor_id,
            params=result.params,
            total_return=result.total_return,
            sharpe_ratio=result.sharpe_ratio,
            max_drawdown=result.max_drawdown,
            win_rate=result.win_rate,
            trade_count=result.trade_count,
        )
        
        if result.rank_ic_result is not None:
            record.rank_ic_mean = result.rank_ic_result.rank_ic_mean
            record.rank_ic_std = result.rank_ic_result.rank_ic_std
            record.rank_ic_ir = result.rank_ic_result.rank_ic_ir
            record.positive_ratio = result.rank_ic_result.positive_ratio
        
        return record
```

### 4. Document Entity

```python
@dataclass
class Document:
    """文档实体"""
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    backtest_record_id: str = ""
    filename: str = ""
    file_type: str = ""  # markdown, pdf, image
    content: Optional[str] = None  # Markdown内容（用于全文搜索）
    file_path: str = ""  # 文件存储路径
    created_at: datetime = field(default_factory=datetime.now)
```

### 5. FactorManager Interface

```python
from typing import Protocol, List, Optional
from abc import abstractmethod

class IFactorManager(Protocol):
    """因子管理器接口"""
    
    @abstractmethod
    def create_factor(self, name: str, description: str, category_id: Optional[str] = None) -> Factor:
        """创建因子"""
        ...
    
    @abstractmethod
    def get_factor(self, factor_id: str) -> Optional[Factor]:
        """获取因子"""
        ...
    
    @abstractmethod
    def update_factor(self, factor_id: str, **kwargs) -> Factor:
        """更新因子"""
        ...
    
    @abstractmethod
    def delete_factor(self, factor_id: str) -> bool:
        """删除因子"""
        ...
    
    @abstractmethod
    def list_factors(self, category_id: Optional[str] = None) -> List[Factor]:
        """列出因子"""
        ...
    
    @abstractmethod
    def search_factors(self, query: str) -> List[Factor]:
        """搜索因子"""
        ...
```

### 6. CategoryManager Interface

```python
class ICategoryManager(Protocol):
    """分类管理器接口"""
    
    @abstractmethod
    def create_category(self, name: str, parent_id: Optional[str] = None) -> Category:
        """创建分类"""
        ...
    
    @abstractmethod
    def get_category(self, category_id: str) -> Optional[Category]:
        """获取分类"""
        ...
    
    @abstractmethod
    def delete_category(self, category_id: str) -> bool:
        """删除分类（因子移至未分类）"""
        ...
    
    @abstractmethod
    def get_subcategories(self, parent_id: Optional[str] = None) -> List[Category]:
        """获取子分类"""
        ...
    
    @abstractmethod
    def get_category_tree(self) -> Dict[str, Any]:
        """获取分类树"""
        ...
```

### 7. BacktestRecordManager Interface

```python
class IBacktestRecordManager(Protocol):
    """回测记录管理器接口"""
    
    @abstractmethod
    def create_record(self, factor_id: str, result: 'BacktestResult') -> BacktestRecord:
        """创建回测记录"""
        ...
    
    @abstractmethod
    def get_records(
        self, 
        factor_id: str,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None
    ) -> List[BacktestRecord]:
        """获取因子的回测记录"""
        ...
    
    @abstractmethod
    def filter_records(
        self,
        factor_id: str,
        min_sharpe: Optional[float] = None,
        min_ic_mean: Optional[float] = None
    ) -> List[BacktestRecord]:
        """按指标筛选记录"""
        ...
    
    @abstractmethod
    def export_records(self, factor_id: str, format: str = 'csv') -> str:
        """导出记录"""
        ...
```

### 8. DocumentManager Interface

```python
class IDocumentManager(Protocol):
    """文档管理器接口"""
    
    @abstractmethod
    def upload_document(
        self, 
        backtest_record_id: str, 
        file_path: str,
        content: Optional[str] = None
    ) -> Document:
        """上传文档"""
        ...
    
    @abstractmethod
    def get_documents(self, backtest_record_id: str) -> List[Document]:
        """获取文档列表"""
        ...
    
    @abstractmethod
    def search_documents(self, query: str) -> List[Document]:
        """全文搜索"""
        ...
    
    @abstractmethod
    def delete_document(self, document_id: str) -> bool:
        """删除文档"""
        ...
```

### 9. OCRExtractor Interface

```python
@dataclass
class OCRConfig:
    """OCR配置"""
    api_base: str = "https://api.deepseek.com/v1"
    api_key: str = ""
    model: str = "deepseek-vision"
    timeout: int = 60


class IOCRExtractor(Protocol):
    """OCR提取器接口"""
    
    @abstractmethod
    def extract_from_image(self, image_path: str) -> str:
        """从图片提取Markdown"""
        ...
    
    @abstractmethod
    def extract_from_pdf(self, pdf_path: str) -> str:
        """从PDF提取Markdown"""
        ...
```

### 10. LLMParser Interface

```python
@dataclass
class LLMConfig:
    """LLM配置"""
    api_base: str = "https://api.deepseek.com/v1"
    api_key: str = ""
    model: str = "deepseek-chat"
    temperature: float = 0.1
    max_tokens: int = 4096


@dataclass
class FactorExtraction:
    """因子提取结果"""
    name: Optional[str] = None
    description: Optional[str] = None
    category_suggestion: Optional[str] = None
    formula: Optional[str] = None
    parameters: Dict[str, Any] = field(default_factory=dict)
    data_requirements: List[str] = field(default_factory=list)
    expected_performance: Optional[str] = None
    confidence: float = 0.0
    missing_fields: List[str] = field(default_factory=list)


class ILLMParser(Protocol):
    """LLM解析器接口"""
    
    @abstractmethod
    def extract_factor_info(self, markdown_content: str) -> FactorExtraction:
        """提取因子信息"""
        ...
    
    @abstractmethod
    def refine_extraction(
        self, 
        current: FactorExtraction, 
        user_feedback: str
    ) -> FactorExtraction:
        """对话式优化提取结果"""
        ...
```

### 11. Integration Hook

```python
from functools import wraps
from typing import Callable

def record_backtest(factor_id: str, manager: 'FactorManager'):
    """
    装饰器：自动记录回测结果
    
    Usage:
        @record_backtest(factor_id="xxx", manager=factor_manager)
        def my_backtest():
            return backtester.run_single(...)
    """
    def decorator(func: Callable[..., BacktestResult]):
        @wraps(func)
        def wrapper(*args, **kwargs) -> BacktestResult:
            result = func(*args, **kwargs)
            manager.record_manager.create_record(factor_id, result)
            return result
        return wrapper
    return decorator
```

## Data Models

### SQLite Schema

```sql
-- 分类表
CREATE TABLE categories (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT,
    parent_id TEXT REFERENCES categories(id),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(name, parent_id)
);

-- 因子表
CREATE TABLE factors (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    description TEXT,
    category_id TEXT REFERENCES categories(id),
    formula TEXT,
    parameters TEXT,  -- JSON
    data_requirements TEXT,  -- JSON array
    status TEXT DEFAULT 'draft',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    metadata TEXT  -- JSON
);

-- 回测记录表
CREATE TABLE backtest_records (
    id TEXT PRIMARY KEY,
    factor_id TEXT NOT NULL REFERENCES factors(id) ON DELETE CASCADE,
    params TEXT,  -- JSON
    total_return REAL,
    sharpe_ratio REAL,
    max_drawdown REAL,
    win_rate REAL,
    trade_count INTEGER,
    rank_ic_mean REAL,
    rank_ic_std REAL,
    rank_ic_ir REAL,
    positive_ratio REAL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    notes TEXT,
    tags TEXT  -- JSON array
);

-- 文档表
CREATE TABLE documents (
    id TEXT PRIMARY KEY,
    backtest_record_id TEXT NOT NULL REFERENCES backtest_records(id) ON DELETE CASCADE,
    filename TEXT NOT NULL,
    file_type TEXT NOT NULL,
    content TEXT,  -- Markdown内容用于全文搜索
    file_path TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 全文搜索索引
CREATE VIRTUAL TABLE documents_fts USING fts5(
    content,
    content='documents',
    content_rowid='rowid'
);

-- 触发器：同步全文搜索索引
CREATE TRIGGER documents_ai AFTER INSERT ON documents BEGIN
    INSERT INTO documents_fts(rowid, content) VALUES (new.rowid, new.content);
END;

CREATE TRIGGER documents_ad AFTER DELETE ON documents BEGIN
    INSERT INTO documents_fts(documents_fts, rowid, content) VALUES('delete', old.rowid, old.content);
END;

-- 索引
CREATE INDEX idx_factors_category ON factors(category_id);
CREATE INDEX idx_factors_status ON factors(status);
CREATE INDEX idx_backtest_records_factor ON backtest_records(factor_id);
CREATE INDEX idx_backtest_records_created ON backtest_records(created_at);
CREATE INDEX idx_documents_backtest ON documents(backtest_record_id);
```

### Factor Schema (JSON for LLM extraction)

```json
{
  "$schema": "http://json-schema.org/draft-07/schema#",
  "type": "object",
  "properties": {
    "name": {
      "type": "string",
      "description": "因子名称"
    },
    "description": {
      "type": "string",
      "description": "因子描述"
    },
    "category_suggestion": {
      "type": "string",
      "description": "建议分类",
      "enum": ["momentum", "value", "technical", "fundamental", "sentiment", "other"]
    },
    "formula": {
      "type": "string",
      "description": "因子计算公式"
    },
    "parameters": {
      "type": "object",
      "description": "因子参数",
      "additionalProperties": true
    },
    "data_requirements": {
      "type": "array",
      "items": {"type": "string"},
      "description": "数据需求列表"
    },
    "expected_performance": {
      "type": "string",
      "description": "预期表现描述"
    }
  },
  "required": ["name"]
}
```



## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system—essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: Factor CRUD Round-Trip

*For any* valid factor data (name, description, category), creating a factor then querying by its ID should return a factor with equivalent data.

**Validates: Requirements 1.1, 1.2**

### Property 2: Factor Update Preserves Backtest Records

*For any* factor with associated backtest records, updating the factor's metadata (name, description, category) should not modify or delete any backtest records.

**Validates: Requirements 1.3**

### Property 3: Factor Deletion Cascades

*For any* factor with associated backtest records and documents, deleting the factor should remove the factor, all its backtest records, and all documents associated with those records.

**Validates: Requirements 1.4**

### Property 4: Duplicate Factor Name Rejection

*For any* existing factor, attempting to create a new factor with the same name should raise an error and not create a new factor.

**Validates: Requirements 1.5**

### Property 5: Category Hierarchy Maintenance

*For any* sequence of category creations with parent-child relationships, the resulting category tree should correctly reflect all parent-child relationships when queried.

**Validates: Requirements 2.1**

### Property 6: Category Name Uniqueness Per Parent

*For any* parent category (including root level), attempting to create two child categories with the same name should succeed for the first and fail for the second.

**Validates: Requirements 2.2**

### Property 7: Factor Category Assignment

*For any* factor and valid category, assigning the factor to the category should update the factor's category_id to match the target category.

**Validates: Requirements 2.3**

### Property 8: Category Query Includes Subcategories

*For any* category with subcategories containing factors, querying factors by the parent category should return all factors in the parent category and all its descendant categories.

**Validates: Requirements 2.4**

### Property 9: Category Deletion Moves Factors

*For any* category containing factors, deleting the category should move all its factors to the "Uncategorized" category rather than deleting them.

**Validates: Requirements 2.5**

### Property 10: BacktestRecord Creation from BacktestResult

*For any* BacktestResult object (with or without RankIC data), creating a BacktestRecord should capture all metrics including total_return, sharpe_ratio, max_drawdown, win_rate, trade_count, and RankIC metrics if present.

**Validates: Requirements 3.1, 3.2**

### Property 11: Backtest History Sorted by Timestamp

*For any* factor with multiple backtest records created at different times, querying the backtest history should return records sorted by timestamp in descending order (newest first).

**Validates: Requirements 3.3**

### Property 12: Backtest Record Filtering

*For any* set of backtest records with varying metrics, filtering by date range or performance thresholds should return only records that satisfy all specified criteria.

**Validates: Requirements 3.4**

### Property 13: Backtest Record Export Round-Trip

*For any* set of backtest records, exporting to CSV or JSON then parsing the output should produce data equivalent to the original records.

**Validates: Requirements 3.5**

### Property 14: Document Upload and Query Round-Trip

*For any* valid document file (markdown, pdf, image) uploaded to a backtest record, querying documents for that record should return the uploaded document with correct metadata and content.

**Validates: Requirements 4.1, 4.3**

### Property 15: Document Cascade Deletion

*For any* backtest record with associated documents, deleting the record should also delete all associated documents from storage.

**Validates: Requirements 4.4**

### Property 16: Document Full-Text Search

*For any* markdown document containing specific text, searching for that text should return the document in the results.

**Validates: Requirements 4.5**

### Property 17: LLM Extraction Produces Valid Schema JSON

*For any* LLM extraction result, the output should be valid JSON that conforms to the Factor_Schema definition.

**Validates: Requirements 6.1, 6.5**

### Property 18: LLM Partial Extraction Indicates Missing Fields

*For any* extraction where required fields cannot be determined, the result should include a non-empty missing_fields list indicating which fields are absent.

**Validates: Requirements 6.4**

### Property 19: LLM Conversation Refinement

*For any* initial extraction and user feedback, calling refine_extraction should produce an updated extraction that incorporates the feedback.

**Validates: Requirements 6.6**

### Property 20: Data Persistence Round-Trip

*For any* factors, categories, and backtest records persisted to the database, creating a new FactorManager instance should load all the data correctly.

**Validates: Requirements 7.1, 7.2**

### Property 21: Factor Library Export/Import Round-Trip

*For any* factor library, exporting to JSON then importing should result in equivalent data (for replace mode) or merged data (for merge mode).

**Validates: Requirements 7.4, 7.5**

### Property 22: Integration Hook Creates Records

*For any* function decorated with @record_backtest that returns a BacktestResult, executing the function should automatically create a BacktestRecord for the specified factor.

**Validates: Requirements 8.1, 8.5**

### Property 23: Factor Existence Validation

*For any* non-existent factor ID, attempting to create a backtest record for that factor should raise an error.

**Validates: Requirements 8.3**

## Error Handling

### Factor Operations
- `FactorNotFoundError`: 因子ID不存在
- `DuplicateFactorNameError`: 因子名称重复
- `InvalidFactorDataError`: 因子数据不合法

### Category Operations
- `CategoryNotFoundError`: 分类ID不存在
- `DuplicateCategoryNameError`: 同级分类名称重复
- `CategoryHasChildrenError`: 删除有子分类的分类时

### Backtest Operations
- `BacktestRecordNotFoundError`: 回测记录不存在
- `InvalidBacktestResultError`: BacktestResult数据不合法

### Document Operations
- `DocumentNotFoundError`: 文档不存在
- `UnsupportedFileTypeError`: 不支持的文件类型
- `FileStorageError`: 文件存储失败

### AI Operations
- `OCRAPIError`: OCR API调用失败
- `LLMAPIError`: LLM API调用失败
- `SchemaValidationError`: JSON Schema验证失败
- `ExtractionError`: 因子信息提取失败

### Database Operations
- `DatabaseConnectionError`: 数据库连接失败
- `MigrationError`: 数据库迁移失败
- `ImportExportError`: 导入导出失败

## Testing Strategy

### Testing Framework

- **Unit Testing**: pytest
- **Property-Based Testing**: hypothesis (minimum 100 iterations per property)
- **Mocking**: pytest-mock for external API calls (DeepSeek, OpenAI)

### Dual Testing Approach

1. **Unit Tests**: 验证具体示例、边界情况和错误条件
   - 空输入处理
   - 无效数据拒绝
   - API错误响应处理
   - 文件类型验证

2. **Property Tests**: 验证所有输入的通用属性
   - CRUD操作的round-trip一致性
   - 级联删除的完整性
   - 数据持久化的正确性
   - 排序和过滤的正确性

### Test Organization

```
tests/
├── test_factor_management/
│   ├── __init__.py
│   ├── conftest.py              # 共享fixtures
│   ├── test_factor_manager.py   # 因子管理单元测试
│   ├── test_category_manager.py # 分类管理单元测试
│   ├── test_backtest_record.py  # 回测记录单元测试
│   ├── test_document_manager.py # 文档管理单元测试
│   ├── test_ocr_extractor.py    # OCR提取单元测试
│   ├── test_llm_parser.py       # LLM解析单元测试
│   ├── test_persistence.py      # 持久化单元测试
│   ├── test_integration.py      # 集成测试
│   └── test_properties.py       # 属性测试
```

### Property Test Configuration

```python
from hypothesis import settings, given, strategies as st

@settings(max_examples=100)
@given(
    name=st.text(min_size=1, max_size=100),
    description=st.text(max_size=500)
)
def test_factor_crud_roundtrip(name, description):
    """
    Feature: factor-management-system, Property 1: Factor CRUD Round-Trip
    Validates: Requirements 1.1, 1.2
    """
    # Test implementation
    pass
```

### Mock Strategy for External APIs

```python
@pytest.fixture
def mock_deepseek_ocr(mocker):
    """Mock DeepSeek OCR API"""
    return mocker.patch(
        'factor_management.ocr.OCRExtractor._call_api',
        return_value="# Extracted Markdown\n\nContent here..."
    )

@pytest.fixture
def mock_llm_parser(mocker):
    """Mock LLM Parser API"""
    return mocker.patch(
        'factor_management.llm.LLMParser._call_api',
        return_value={
            "name": "Test Factor",
            "description": "A test factor",
            "category_suggestion": "momentum"
        }
    )
```

### Test Data Generators (Hypothesis Strategies)

```python
from hypothesis import strategies as st

# 因子数据生成器
factor_strategy = st.fixed_dictionaries({
    'name': st.text(min_size=1, max_size=100, alphabet=st.characters(whitelist_categories=('L', 'N'))),
    'description': st.text(max_size=500),
    'formula': st.one_of(st.none(), st.text(max_size=200)),
    'parameters': st.dictionaries(st.text(min_size=1, max_size=20), st.floats(allow_nan=False)),
})

# 分类数据生成器
category_strategy = st.fixed_dictionaries({
    'name': st.text(min_size=1, max_size=50, alphabet=st.characters(whitelist_categories=('L', 'N'))),
    'description': st.text(max_size=200),
})

# BacktestResult生成器
backtest_result_strategy = st.fixed_dictionaries({
    'total_return': st.floats(min_value=-1.0, max_value=10.0, allow_nan=False),
    'sharpe_ratio': st.floats(min_value=-5.0, max_value=5.0, allow_nan=False),
    'max_drawdown': st.floats(min_value=0.0, max_value=1.0, allow_nan=False),
    'win_rate': st.floats(min_value=0.0, max_value=1.0, allow_nan=False),
    'trade_count': st.integers(min_value=0, max_value=1000),
})
```
