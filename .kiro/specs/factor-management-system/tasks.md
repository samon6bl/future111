# Implementation Plan: Factor Management System

## Overview

基于Python实现因子管理系统，采用分层架构，使用SQLite持久化，集成DeepSeek OCR和LLM API。实现将按照数据层→业务层→AI层→集成层的顺序进行。

## Tasks

- [x] 1. Set up project structure and core data models
  - [x] 1.1 Create factor_management module directory structure
    - Create `src/factor_management/` with `__init__.py`
    - Create subdirectories: `models/`, `managers/`, `ai/`, `storage/`
    - _Requirements: 7.1_

  - [x] 1.2 Implement core entity dataclasses
    - Create `models/entities.py` with Factor, Category, BacktestRecord, Document, FactorStatus
    - Include all fields from design document
    - Implement `BacktestRecord.from_backtest_result()` class method
    - _Requirements: 1.1, 3.1, 3.2_

  - [x] 1.3 Write property test for BacktestRecord creation

    - **Property 10: BacktestRecord Creation from BacktestResult**
    - **Validates: Requirements 3.1, 3.2**

  - [x] 1.4 Implement FactorExtraction and config dataclasses
    - Create `models/extraction.py` with FactorExtraction, OCRConfig, LLMConfig
    - Include confidence score and missing_fields tracking
    - _Requirements: 6.3, 6.4_

- [x] 2. Implement SQLite persistence layer
  - [x] 2.1 Create database schema and connection manager
    - Create `storage/database.py` with DatabaseManager class
    - Implement schema creation with all tables from design
    - Include FTS5 virtual table for document search
    - _Requirements: 7.1_

  - [x] 2.2 Implement FactorRepository
    - Create `storage/repositories.py` with FactorRepository class
    - Implement CRUD operations: create, get, update, delete, list, search
    - Handle JSON serialization for parameters and metadata fields
    - _Requirements: 1.1, 1.2, 1.3, 1.4_

  - [x] 2.3 Write property test for Factor CRUD round-trip

    - **Property 1: Factor CRUD Round-Trip**
    - **Validates: Requirements 1.1, 1.2**

  - [x] 2.4 Implement CategoryRepository
    - Create category CRUD operations in repositories.py
    - Support hierarchical queries (get_subcategories, get_category_tree)
    - Handle UNCATEGORIZED default category
    - _Requirements: 2.1, 2.2, 2.3_

  - [x] 2.5 Write property test for category hierarchy

    - **Property 5: Category Hierarchy Maintenance**
    - **Validates: Requirements 2.1**

  - [x] 2.6 Implement BacktestRecordRepository
    - Create backtest record CRUD operations
    - Implement filtering by date range and metrics
    - Implement sorting by timestamp
    - _Requirements: 3.3, 3.4_

  - [x] 2.7 Write property test for backtest history sorting

    - **Property 11: Backtest History Sorted by Timestamp**
    - **Validates: Requirements 3.3**

  - [x] 2.8 Implement DocumentRepository
    - Create document CRUD operations
    - Implement full-text search using FTS5
    - _Requirements: 4.1, 4.3, 4.5_

  - [x] 2.9 Write property test for document full-text search

    - **Property 16: Document Full-Text Search**
    - **Validates: Requirements 4.5**

- [x] 3. Checkpoint - Ensure persistence layer tests pass
  - Ensure all tests pass, ask the user if questions arise.

- [x] 4. Implement business logic managers
  - [x] 4.1 Implement FactorManager
    - Create `managers/factor_manager.py`
    - Implement IFactorManager interface methods
    - Add duplicate name validation
    - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5_

  - [x] 4.2 Write property test for duplicate factor name rejection

    - **Property 4: Duplicate Factor Name Rejection**
    - **Validates: Requirements 1.5**

  - [x] 4.3 Implement CategoryManager
    - Create `managers/category_manager.py`
    - Implement ICategoryManager interface methods
    - Handle category deletion with factor migration to Uncategorized
    - _Requirements: 2.1, 2.2, 2.3, 2.4, 2.5_

  - [x] 4.4 Write property test for category query with subcategories

    - **Property 8: Category Query Includes Subcategories**
    - **Validates: Requirements 2.4**

  - [x] 4.5 Write property test for category deletion moves factors

    - **Property 9: Category Deletion Moves Factors**
    - **Validates: Requirements 2.5**

  - [x] 4.6 Implement BacktestRecordManager
    - Create `managers/backtest_manager.py`
    - Implement IBacktestRecordManager interface methods
    - Add factor existence validation
    - Implement CSV/JSON export
    - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.5, 8.3_

  - [x] 4.7 Write property test for backtest record filtering

    - **Property 12: Backtest Record Filtering**
    - **Validates: Requirements 3.4**

  - [x] 4.8 Write property test for backtest record export round-trip

    - **Property 13: Backtest Record Export Round-Trip**
    - **Validates: Requirements 3.5**

  - [x] 4.9 Write property test for factor existence validation

    - **Property 23: Factor Existence Validation**
    - **Validates: Requirements 8.3**

  - [x] 4.10 Implement DocumentManager
    - Create `managers/document_manager.py`
    - Implement IDocumentManager interface methods
    - Handle file storage and retrieval
    - _Requirements: 4.1, 4.2, 4.3, 4.4, 4.5_

  - [x] 4.11 Write property test for document upload and query round-trip

    - **Property 14: Document Upload and Query Round-Trip**
    - **Validates: Requirements 4.1, 4.3**

- [x] 5. Checkpoint - Ensure business logic tests pass
  - Ensure all tests pass, ask the user if questions arise.

- [x] 6. Implement cascade deletion logic
  - [x] 6.1 Implement factor cascade deletion
    - Update FactorManager.delete_factor to cascade to backtest records
    - Ensure documents are also deleted via foreign key cascade
    - _Requirements: 1.4, 4.4_

  - [x] 6.2 Write property test for factor deletion cascade

    - **Property 3: Factor Deletion Cascades**
    - **Validates: Requirements 1.4**

  - [x] 6.3 Write property test for document cascade deletion

    - **Property 15: Document Cascade Deletion**
    - **Validates: Requirements 4.4**

  - [x] 6.4 Implement factor update preserves records
    - Ensure FactorManager.update_factor does not affect backtest records
    - _Requirements: 1.3_

  - [x] 6.5 Write property test for factor update preserves records

    - **Property 2: Factor Update Preserves Backtest Records**
    - **Validates: Requirements 1.3**

- [x] 7. Implement AI extraction layer
  - [x] 7.1 Implement OCRExtractor
    - Create `ai/ocr_extractor.py`
    - Implement OpenAI-compatible API calls to DeepSeek
    - Handle image and PDF inputs
    - Implement multi-page PDF concatenation
    - _Requirements: 5.1, 5.2, 5.3, 5.4_

  - [x] 7.2 Implement LLMParser
    - Create `ai/llm_parser.py`
    - Implement factor information extraction from markdown
    - Implement JSON schema validation
    - Track missing fields in extraction result
    - _Requirements: 6.1, 6.2, 6.4, 6.5_

  - [x] 7.3 Write property test for LLM extraction schema validation

    - **Property 17: LLM Extraction Produces Valid Schema JSON**
    - **Validates: Requirements 6.1, 6.5**

  - [x] 7.4 Write property test for LLM partial extraction

    - **Property 18: LLM Partial Extraction Indicates Missing Fields**
    - **Validates: Requirements 6.4**

  - [x] 7.5 Implement conversation refinement
    - Add refine_extraction method to LLMParser
    - Maintain conversation history for context
    - _Requirements: 6.6_

  - [x] 7.6 Write property test for LLM conversation refinement

    - **Property 19: LLM Conversation Refinement**
    - **Validates: Requirements 6.6**

- [x] 8. Checkpoint - Ensure AI layer tests pass
  - Ensure all tests pass, ask the user if questions arise.

- [x] 9. Implement data persistence and migration
  - [x] 9.1 Implement database migration support
    - Create `storage/migrations.py`
    - Implement version tracking and migration runner
    - _Requirements: 7.3_

  - [x] 9.2 Implement export/import functionality
    - Create `storage/export_import.py`
    - Implement JSON export of entire factor library
    - Implement import with merge/replace modes
    - _Requirements: 7.4, 7.5_

  - [x] 9.3 Write property test for data persistence round-trip

    - **Property 20: Data Persistence Round-Trip**
    - **Validates: Requirements 7.1, 7.2**

  - [x] 9.4 Write property test for export/import round-trip

    - **Property 21: Factor Library Export/Import Round-Trip**
    - **Validates: Requirements 7.4, 7.5**

- [x] 10. Implement integration with existing backtest framework
  - [x] 10.1 Implement record_backtest decorator
    - Create `integration/hooks.py`
    - Implement decorator that wraps backtest functions
    - Auto-create BacktestRecord on successful execution
    - _Requirements: 8.1, 8.5_

  - [x] 10.2 Write property test for integration hook

    - **Property 22: Integration Hook Creates Records**
    - **Validates: Requirements 8.1, 8.5**

  - [x] 10.3 Implement BacktestResult acceptance
    - Ensure BacktestRecordManager accepts BacktestResult from vbt_backtest
    - Handle optional RankIC data
    - _Requirements: 8.2_

- [x] 11. Create unified FactorManagementSystem facade
  - [x] 11.1 Implement main facade class
    - Create `factor_management/system.py`
    - Combine all managers into single entry point
    - Provide convenience methods for common workflows
    - _Requirements: All_

  - [x] 11.2 Update module exports
    - Update `__init__.py` with public API exports
    - Export main classes: FactorManagementSystem, Factor, Category, etc.
    - _Requirements: All_

- [x] 12. Final checkpoint - Ensure all tests pass
  - Ensure all tests pass, ask the user if questions arise.

## Notes

- Tasks marked with `*` are optional and can be skipped for faster MVP
- Each task references specific requirements for traceability
- Checkpoints ensure incremental validation
- Property tests validate universal correctness properties
- Unit tests validate specific examples and edge cases
- External API calls (DeepSeek, OpenAI) should be mocked in tests
