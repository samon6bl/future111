# Requirements Document

## Introduction

因子管理系统（Factor Management System）是对现有VectorBT回测框架的扩展，提供因子的分类管理、回测效果追踪、文档管理以及通过OCR+LLM自动提取因子信息的能力。该系统帮助量化研究员系统化地管理和评估因子库。

## Glossary

- **Factor_Manager**: 因子管理核心模块，负责因子的CRUD操作和分类管理
- **Factor**: 量化因子实体，包含因子定义、分类、回测记录等信息
- **Factor_Category**: 因子分类，如动量类、价值类、技术类等
- **Backtest_Record**: 单次回测记录，包含参数、结果指标、时间戳等
- **Document_Manager**: 文档管理模块，负责回测文档的存储和检索
- **OCR_Extractor**: OCR提取模块，调用DeepSeek-OCR将图片/PDF转为Markdown
- **LLM_Parser**: LLM解析模块，通过OpenAI兼容接口从文本中提取因子JSON信息
- **Factor_Schema**: 因子信息的标准JSON结构定义

## Requirements

### Requirement 1: Factor CRUD Operations

**User Story:** As a quantitative researcher, I want to create, read, update, and delete factors, so that I can maintain my factor library.

#### Acceptance Criteria

1. WHEN a user creates a new factor with name, description, and category THEN THE Factor_Manager SHALL persist the factor and return a unique factor ID
2. WHEN a user queries a factor by ID THEN THE Factor_Manager SHALL return the complete factor information including all backtest records
3. WHEN a user updates factor metadata THEN THE Factor_Manager SHALL persist the changes and maintain backtest record integrity
4. WHEN a user deletes a factor THEN THE Factor_Manager SHALL remove the factor and all associated backtest records
5. WHEN a user attempts to create a factor with duplicate name THEN THE Factor_Manager SHALL reject the operation and return an error

### Requirement 2: Factor Category Management

**User Story:** As a quantitative researcher, I want to organize factors into categories, so that I can efficiently browse and filter my factor library.

#### Acceptance Criteria

1. THE Factor_Manager SHALL support hierarchical category structure with parent-child relationships
2. WHEN a user creates a category THEN THE Factor_Manager SHALL validate uniqueness within the same parent level
3. WHEN a user assigns a factor to a category THEN THE Factor_Manager SHALL update the factor's category reference
4. WHEN a user queries factors by category THEN THE Factor_Manager SHALL return all factors in that category and its subcategories
5. WHEN a user deletes a category with existing factors THEN THE Factor_Manager SHALL move factors to a default "Uncategorized" category

### Requirement 3: Backtest Record Management

**User Story:** As a quantitative researcher, I want to track all backtest results for each factor, so that I can analyze factor performance over time.

#### Acceptance Criteria

1. WHEN a backtest completes THEN THE Factor_Manager SHALL create a Backtest_Record with parameters, metrics, and timestamp
2. THE Backtest_Record SHALL include RankIC metrics (mean, std, IR, positive_ratio) from the existing backtest framework
3. WHEN a user queries backtest history for a factor THEN THE Factor_Manager SHALL return records sorted by timestamp descending
4. THE Factor_Manager SHALL support filtering backtest records by date range and performance metrics
5. WHEN a user exports backtest records THEN THE Factor_Manager SHALL generate CSV or JSON format output

### Requirement 4: Document Management

**User Story:** As a quantitative researcher, I want to attach and manage documents for each backtest, so that I can maintain research notes and analysis.

#### Acceptance Criteria

1. WHEN a user uploads a document THEN THE Document_Manager SHALL store the file and associate it with a backtest record
2. THE Document_Manager SHALL support Markdown, PDF, and image file formats
3. WHEN a user queries documents for a backtest THEN THE Document_Manager SHALL return document metadata and content
4. WHEN a backtest record is deleted THEN THE Document_Manager SHALL remove associated documents
5. THE Document_Manager SHALL support full-text search across Markdown documents

### Requirement 5: OCR to Markdown Conversion

**User Story:** As a quantitative researcher, I want to convert images and PDFs to Markdown, so that I can digitize factor research documents.

#### Acceptance Criteria

1. WHEN a user submits an image or PDF THEN THE OCR_Extractor SHALL call DeepSeek-OCR API and return Markdown content
2. THE OCR_Extractor SHALL use OpenAI-compatible API format for DeepSeek integration
3. IF the OCR API returns an error THEN THE OCR_Extractor SHALL return a descriptive error message
4. WHEN processing multi-page PDFs THEN THE OCR_Extractor SHALL concatenate results with page separators
5. THE OCR_Extractor SHALL preserve table structures and mathematical formulas in Markdown format

### Requirement 6: LLM Factor Information Extraction

**User Story:** As a quantitative researcher, I want to extract structured factor information from documents using LLM, so that I can automatically populate factor metadata.

#### Acceptance Criteria

1. WHEN a user submits Markdown content THEN THE LLM_Parser SHALL extract factor information as JSON conforming to Factor_Schema
2. THE LLM_Parser SHALL use OpenAI-compatible API with configurable model endpoint
3. THE Factor_Schema SHALL include: name, description, category_suggestion, formula, parameters, data_requirements, expected_performance
4. IF the LLM cannot extract required fields THEN THE LLM_Parser SHALL return partial results with missing field indicators
5. WHEN extracted JSON is returned THEN THE LLM_Parser SHALL validate against Factor_Schema before returning
6. THE LLM_Parser SHALL support conversation mode for iterative refinement of extracted information

### Requirement 7: Factor Data Persistence

**User Story:** As a quantitative researcher, I want my factor data to persist across sessions, so that I don't lose my research work.

#### Acceptance Criteria

1. THE Factor_Manager SHALL persist all data to SQLite database by default
2. WHEN the system starts THEN THE Factor_Manager SHALL load existing data from the database
3. THE Factor_Manager SHALL support database migration for schema updates
4. WHEN a user exports the factor library THEN THE Factor_Manager SHALL generate a portable JSON backup
5. WHEN a user imports a factor library backup THEN THE Factor_Manager SHALL merge or replace existing data based on user choice

### Requirement 8: Integration with Existing Backtest Framework

**User Story:** As a quantitative researcher, I want the factor management system to integrate with the existing VectorBT backtest framework, so that I can seamlessly run backtests and record results.

#### Acceptance Criteria

1. WHEN a user runs a backtest through VectorBTBacktester THEN THE Factor_Manager SHALL automatically create a Backtest_Record
2. THE Factor_Manager SHALL accept BacktestResult objects from the existing framework
3. WHEN linking a backtest to a factor THEN THE Factor_Manager SHALL validate the factor exists
4. THE integration SHALL not modify existing backtest framework interfaces
5. THE Factor_Manager SHALL provide a decorator or hook mechanism for automatic backtest recording
