"""
Property-based tests for the Factor Management System.

Uses Hypothesis for property-based testing with minimum 100 iterations.
"""

from __future__ import annotations

from hypothesis import given, settings, strategies as st

from factor_management.models import BacktestRecord, Factor, Category, Document
from factor_management.storage.database import DatabaseManager
from factor_management.storage.repositories import (
    FactorRepository,
    CategoryRepository,
    BacktestRecordRepository,
    DocumentRepository,
)
from factor_management.managers.factor_manager import (
    FactorManager,
    DuplicateFactorNameError,
)
from factor_management.managers.category_manager import (
    CategoryManager,
)
from factor_management.managers.backtest_manager import (
    BacktestRecordManager,
    FactorNotFoundError as BacktestFactorNotFoundError,
)
from factor_management.managers.document_manager import (
    DocumentManager,
)
from .conftest import (
    backtest_result_strategy,
    backtest_result_with_rank_ic_strategy,
    factor_id_strategy,
    factor_strategy,
    category_strategy,
    backtest_record_entity_strategy,
    document_strategy,
    searchable_text_strategy,
)
from datetime import datetime, timedelta
import time


class TestBacktestRecordProperties:
    """Property tests for BacktestRecord entity."""

    @settings(max_examples=100)
    @given(
        factor_id=factor_id_strategy(),
        result=backtest_result_strategy(),
    )
    def test_backtest_record_creation_captures_core_metrics(
        self, factor_id: str, result
    ):
        """
        Feature: factor-management-system, Property 10: BacktestRecord Creation from BacktestResult
        Validates: Requirements 3.1, 3.2
        
        *For any* BacktestResult object (without RankIC data), creating a BacktestRecord
        should capture all core metrics including total_return, sharpe_ratio, max_drawdown,
        win_rate, and trade_count.
        """
        record = BacktestRecord.from_backtest_result(factor_id, result)
        
        # Verify factor_id is captured
        assert record.factor_id == factor_id
        
        # Verify all core metrics are captured
        assert record.total_return == result.total_return
        assert record.sharpe_ratio == result.sharpe_ratio
        assert record.max_drawdown == result.max_drawdown
        assert record.win_rate == result.win_rate
        assert record.trade_count == result.trade_count
        
        # Verify params are copied (not same reference)
        assert record.params == result.params
        if result.params:
            assert record.params is not result.params
        
        # Verify RankIC metrics are None when not provided
        assert record.rank_ic_mean is None
        assert record.rank_ic_std is None
        assert record.rank_ic_ir is None
        assert record.positive_ratio is None
        
        # Verify record has valid ID and timestamp
        assert record.id is not None
        assert len(record.id) > 0
        assert record.created_at is not None

    @settings(max_examples=100)
    @given(
        factor_id=factor_id_strategy(),
        result=backtest_result_with_rank_ic_strategy(),
    )
    def test_backtest_record_creation_captures_rank_ic_metrics(
        self, factor_id: str, result
    ):
        """
        Feature: factor-management-system, Property 10: BacktestRecord Creation from BacktestResult
        Validates: Requirements 3.1, 3.2
        
        *For any* BacktestResult object (with RankIC data), creating a BacktestRecord
        should capture all metrics including RankIC metrics (mean, std, IR, positive_ratio).
        """
        record = BacktestRecord.from_backtest_result(factor_id, result)
        
        # Verify factor_id is captured
        assert record.factor_id == factor_id
        
        # Verify all core metrics are captured
        assert record.total_return == result.total_return
        assert record.sharpe_ratio == result.sharpe_ratio
        assert record.max_drawdown == result.max_drawdown
        assert record.win_rate == result.win_rate
        assert record.trade_count == result.trade_count
        
        # Verify RankIC metrics are captured
        assert record.rank_ic_mean == result.rank_ic_result.rank_ic_mean
        assert record.rank_ic_std == result.rank_ic_result.rank_ic_std
        assert record.rank_ic_ir == result.rank_ic_result.rank_ic_ir
        assert record.positive_ratio == result.rank_ic_result.positive_ratio



class TestFactorCRUDProperties:
    """Property tests for Factor CRUD operations."""

    @settings(max_examples=100)
    @given(factor=factor_strategy())
    def test_factor_crud_roundtrip(self, factor: Factor):
        """
        Feature: factor-management-system, Property 1: Factor CRUD Round-Trip
        Validates: Requirements 1.1, 1.2
        
        *For any* valid factor data (name, description, category), creating a factor
        then querying by its ID should return a factor with equivalent data.
        """
        # Create fresh database for each test
        db = DatabaseManager(":memory:")
        db.initialize_schema()
        repo = FactorRepository(db)
        
        try:
            # Create factor
            created = repo.create(factor)
            
            # Query by ID
            retrieved = repo.get(created.id)
            
            # Verify round-trip
            assert retrieved is not None
            assert retrieved.id == created.id
            assert retrieved.name == factor.name
            assert retrieved.description == factor.description
            assert retrieved.category_id == factor.category_id
            assert retrieved.formula == factor.formula
            assert retrieved.parameters == factor.parameters
            assert retrieved.data_requirements == factor.data_requirements
            assert retrieved.status == factor.status
            assert retrieved.metadata == factor.metadata
        finally:
            db.close()



class TestCategoryHierarchyProperties:
    """Property tests for Category hierarchy operations."""

    @settings(max_examples=100)
    @given(
        parent=category_strategy(),
        children=st.lists(category_strategy(), min_size=1, max_size=5),
    )
    def test_category_hierarchy_maintenance(self, parent: Category, children: list):
        """
        Feature: factor-management-system, Property 5: Category Hierarchy Maintenance
        Validates: Requirements 2.1
        
        *For any* sequence of category creations with parent-child relationships,
        the resulting category tree should correctly reflect all parent-child
        relationships when queried.
        """
        # Create fresh database for each test
        db = DatabaseManager(":memory:")
        db.initialize_schema()
        repo = CategoryRepository(db)
        
        try:
            # Create parent category
            created_parent = repo.create(parent)
            
            # Create child categories with unique names
            created_children = []
            for i, child in enumerate(children):
                # Make names unique by appending index
                child.name = f"{child.name}_{i}"
                child.parent_id = created_parent.id
                created_child = repo.create(child)
                created_children.append(created_child)
            
            # Verify parent-child relationships via get_subcategories
            subcategories = repo.get_subcategories(created_parent.id)
            subcategory_ids = {cat.id for cat in subcategories}
            
            # All created children should be in subcategories
            for child in created_children:
                assert child.id in subcategory_ids
            
            # Verify via category tree
            tree = repo.get_category_tree()
            
            # Find parent in tree
            parent_node = None
            for cat in tree["categories"]:
                if cat["id"] == created_parent.id:
                    parent_node = cat
                    break
            
            assert parent_node is not None
            
            # Verify children are in parent's children list
            child_ids_in_tree = {c["id"] for c in parent_node["children"]}
            for child in created_children:
                assert child.id in child_ids_in_tree
        finally:
            db.close()



class TestBacktestRecordSortingProperties:
    """Property tests for BacktestRecord sorting operations."""

    @settings(max_examples=100)
    @given(
        factor=factor_strategy(),
        num_records=st.integers(min_value=2, max_value=10),
    )
    def test_backtest_history_sorted_by_timestamp(self, factor: Factor, num_records: int):
        """
        Feature: factor-management-system, Property 11: Backtest History Sorted by Timestamp
        Validates: Requirements 3.3
        
        *For any* factor with multiple backtest records created at different times,
        querying the backtest history should return records sorted by timestamp
        in descending order (newest first).
        """
        # Create fresh database for each test
        db = DatabaseManager(":memory:")
        db.initialize_schema()
        factor_repo = FactorRepository(db)
        record_repo = BacktestRecordRepository(db)
        
        try:
            # Create factor first
            created_factor = factor_repo.create(factor)
            
            # Create records with different timestamps
            base_time = datetime.now()
            created_records = []
            for i in range(num_records):
                record = BacktestRecord(
                    factor_id=created_factor.id,
                    params={"iteration": i},
                    total_return=0.1 * i,
                    sharpe_ratio=0.5,
                    max_drawdown=0.1,
                    win_rate=0.5,
                    trade_count=10,
                    # Use different timestamps - earlier records have earlier times
                    created_at=base_time - timedelta(seconds=num_records - i),
                )
                created = record_repo.create(record)
                created_records.append(created)
            
            # Query records
            retrieved_records = record_repo.get_by_factor(created_factor.id)
            
            # Verify count
            assert len(retrieved_records) == num_records
            
            # Verify sorted by timestamp descending (newest first)
            for i in range(len(retrieved_records) - 1):
                assert retrieved_records[i].created_at >= retrieved_records[i + 1].created_at
        finally:
            db.close()



class TestCategoryQueryProperties:
    """Property tests for category query with subcategories."""

    @settings(max_examples=100)
    @given(
        parent=category_strategy(),
        child=category_strategy(),
        num_parent_factors=st.integers(min_value=0, max_value=3),
        num_child_factors=st.integers(min_value=0, max_value=3),
    )
    def test_category_query_includes_subcategories(
        self,
        parent: Category,
        child: Category,
        num_parent_factors: int,
        num_child_factors: int,
    ):
        """
        Feature: factor-management-system, Property 8: Category Query Includes Subcategories
        Validates: Requirements 2.4
        
        *For any* category with subcategories containing factors, querying factors
        by the parent category should return all factors in the parent category
        and all its descendant categories.
        """
        # Create fresh database for each test
        db = DatabaseManager(":memory:")
        db.initialize_schema()
        category_manager = CategoryManager(db)
        factor_manager = FactorManager(db)
        
        try:
            # Create parent category
            created_parent = category_manager.create_category(
                name=parent.name,
                description=parent.description,
            )
            
            # Create child category with unique name
            child_name = f"{child.name}_child"
            created_child = category_manager.create_category(
                name=child_name,
                description=child.description,
                parent_id=created_parent.id,
            )
            
            # Create factors in parent category
            parent_factor_ids = []
            for i in range(num_parent_factors):
                factor = factor_manager.create_factor(
                    name=f"parent_factor_{i}_{created_parent.id[:8]}",
                    description=f"Factor in parent category {i}",
                    category_id=created_parent.id,
                )
                parent_factor_ids.append(factor.id)
            
            # Create factors in child category
            child_factor_ids = []
            for i in range(num_child_factors):
                factor = factor_manager.create_factor(
                    name=f"child_factor_{i}_{created_child.id[:8]}",
                    description=f"Factor in child category {i}",
                    category_id=created_child.id,
                )
                child_factor_ids.append(factor.id)
            
            # Query factors by parent category (including subcategories)
            all_factors = category_manager.list_factors_in_category(
                created_parent.id,
                include_subcategories=True,
            )
            
            # Verify all factors are returned
            all_factor_ids = {f.id for f in all_factors}
            expected_count = num_parent_factors + num_child_factors
            assert len(all_factors) == expected_count
            
            # Verify parent factors are included
            for fid in parent_factor_ids:
                assert fid in all_factor_ids
            
            # Verify child factors are included
            for fid in child_factor_ids:
                assert fid in all_factor_ids
        finally:
            db.close()


class TestCategoryDeletionProperties:
    """Property tests for category deletion moving factors."""

    @settings(max_examples=100)
    @given(
        category=category_strategy(),
        num_factors=st.integers(min_value=1, max_value=5),
    )
    def test_category_deletion_moves_factors(
        self,
        category: Category,
        num_factors: int,
    ):
        """
        Feature: factor-management-system, Property 9: Category Deletion Moves Factors
        Validates: Requirements 2.5
        
        *For any* category containing factors, deleting the category should move
        all its factors to the "Uncategorized" category rather than deleting them.
        """
        # Create fresh database for each test
        db = DatabaseManager(":memory:")
        db.initialize_schema()
        category_manager = CategoryManager(db)
        factor_manager = FactorManager(db)
        
        try:
            # Create category
            created_category = category_manager.create_category(
                name=category.name,
                description=category.description,
            )
            
            # Create factors in the category
            factor_ids = []
            for i in range(num_factors):
                factor = factor_manager.create_factor(
                    name=f"factor_{i}_{created_category.id[:8]}",
                    description=f"Factor {i}",
                    category_id=created_category.id,
                )
                factor_ids.append(factor.id)
            
            # Verify factors are in the category
            factors_before = factor_manager.list_factors(created_category.id)
            assert len(factors_before) == num_factors
            
            # Delete the category
            result = category_manager.delete_category(created_category.id)
            assert result is True
            
            # Verify category is deleted
            assert category_manager.get_category(created_category.id) is None
            
            # Verify factors still exist and are now in Uncategorized
            for fid in factor_ids:
                factor = factor_manager.get_factor(fid)
                assert factor is not None
                assert factor.category_id == Category.UNCATEGORIZED_ID
            
            # Verify all factors are in Uncategorized
            uncategorized_factors = factor_manager.list_factors(Category.UNCATEGORIZED_ID)
            uncategorized_ids = {f.id for f in uncategorized_factors}
            for fid in factor_ids:
                assert fid in uncategorized_ids
        finally:
            db.close()


class TestDuplicateFactorNameProperties:
    """Property tests for duplicate factor name rejection."""

    @settings(max_examples=100)
    @given(factor=factor_strategy())
    def test_duplicate_factor_name_rejection(self, factor: Factor):
        """
        Feature: factor-management-system, Property 4: Duplicate Factor Name Rejection
        Validates: Requirements 1.5
        
        *For any* existing factor, attempting to create a new factor with the same
        name should raise an error and not create a new factor.
        """
        # Create fresh database for each test
        db = DatabaseManager(":memory:")
        db.initialize_schema()
        manager = FactorManager(db)
        
        try:
            # Create first factor
            created = manager.create_factor(
                name=factor.name,
                description=factor.description,
                category_id=factor.category_id,
                formula=factor.formula,
                parameters=factor.parameters,
                data_requirements=factor.data_requirements,
                status=factor.status,
                metadata=factor.metadata,
            )
            
            # Attempt to create second factor with same name
            import pytest
            with pytest.raises(DuplicateFactorNameError):
                manager.create_factor(
                    name=factor.name,  # Same name
                    description="Different description",
                )
            
            # Verify only one factor exists
            all_factors = manager.list_factors()
            assert len(all_factors) == 1
            assert all_factors[0].id == created.id
        finally:
            db.close()


class TestBacktestRecordFilteringProperties:
    """Property tests for backtest record filtering."""

    @settings(max_examples=100)
    @given(
        factor=factor_strategy(),
        num_records=st.integers(min_value=3, max_value=10),
    )
    def test_backtest_record_filtering(self, factor: Factor, num_records: int):
        """
        Feature: factor-management-system, Property 12: Backtest Record Filtering
        Validates: Requirements 3.4
        
        *For any* set of backtest records with varying metrics, filtering by
        performance thresholds should return only records that satisfy all
        specified criteria.
        """
        import random
        
        # Create fresh database for each test
        db = DatabaseManager(":memory:")
        db.initialize_schema()
        factor_manager = FactorManager(db)
        record_manager = BacktestRecordManager(db)
        
        try:
            # Create factor
            created_factor = factor_manager.create_factor(
                name=factor.name,
                description=factor.description,
            )
            
            # Create records with varying sharpe ratios
            sharpe_values = [random.uniform(-2.0, 2.0) for _ in range(num_records)]
            for i, sharpe in enumerate(sharpe_values):
                record_manager.create_record_direct(
                    factor_id=created_factor.id,
                    params={"iteration": i},
                    total_return=0.1,
                    sharpe_ratio=sharpe,
                    max_drawdown=0.1,
                    win_rate=0.5,
                    trade_count=10,
                )
            
            # Filter by min_sharpe = 0.0
            min_sharpe = 0.0
            filtered = record_manager.filter_records(
                factor_id=created_factor.id,
                min_sharpe=min_sharpe,
            )
            
            # Verify all returned records satisfy the filter
            for record in filtered:
                assert record.sharpe_ratio >= min_sharpe
            
            # Verify count matches expected
            expected_count = sum(1 for s in sharpe_values if s >= min_sharpe)
            assert len(filtered) == expected_count
        finally:
            db.close()


class TestBacktestRecordExportProperties:
    """Property tests for backtest record export round-trip."""

    @settings(max_examples=100)
    @given(
        factor=factor_strategy(),
        num_records=st.integers(min_value=1, max_value=5),
    )
    def test_backtest_record_export_roundtrip_csv(self, factor: Factor, num_records: int):
        """
        Feature: factor-management-system, Property 13: Backtest Record Export Round-Trip
        Validates: Requirements 3.5
        
        *For any* set of backtest records, exporting to CSV then parsing the output
        should produce data equivalent to the original records.
        """
        import csv
        import io
        import json
        
        # Create fresh database for each test
        db = DatabaseManager(":memory:")
        db.initialize_schema()
        factor_manager = FactorManager(db)
        record_manager = BacktestRecordManager(db)
        
        try:
            # Create factor
            created_factor = factor_manager.create_factor(
                name=factor.name,
                description=factor.description,
            )
            
            # Create records
            created_records = []
            for i in range(num_records):
                record = record_manager.create_record_direct(
                    factor_id=created_factor.id,
                    params={"iteration": i, "value": 0.5},
                    total_return=0.1 * (i + 1),
                    sharpe_ratio=0.5 + i * 0.1,
                    max_drawdown=0.1,
                    win_rate=0.5,
                    trade_count=10 + i,
                )
                created_records.append(record)
            
            # Export to CSV
            csv_content = record_manager.export_records(created_factor.id, format="csv")
            
            # Parse CSV
            reader = csv.DictReader(io.StringIO(csv_content))
            parsed_records = list(reader)
            
            # Verify count
            assert len(parsed_records) == num_records
            
            # Verify data matches (records are sorted by timestamp desc)
            for parsed in parsed_records:
                # Find matching original record
                original = next(r for r in created_records if r.id == parsed["id"])
                
                assert parsed["factor_id"] == original.factor_id
                assert float(parsed["total_return"]) == original.total_return
                assert float(parsed["sharpe_ratio"]) == original.sharpe_ratio
                assert int(parsed["trade_count"]) == original.trade_count
                assert json.loads(parsed["params"]) == original.params
        finally:
            db.close()

    @settings(max_examples=100)
    @given(
        factor=factor_strategy(),
        num_records=st.integers(min_value=1, max_value=5),
    )
    def test_backtest_record_export_roundtrip_json(self, factor: Factor, num_records: int):
        """
        Feature: factor-management-system, Property 13: Backtest Record Export Round-Trip
        Validates: Requirements 3.5
        
        *For any* set of backtest records, exporting to JSON then parsing the output
        should produce data equivalent to the original records.
        """
        import json
        
        # Create fresh database for each test
        db = DatabaseManager(":memory:")
        db.initialize_schema()
        factor_manager = FactorManager(db)
        record_manager = BacktestRecordManager(db)
        
        try:
            # Create factor
            created_factor = factor_manager.create_factor(
                name=factor.name,
                description=factor.description,
            )
            
            # Create records
            created_records = []
            for i in range(num_records):
                record = record_manager.create_record_direct(
                    factor_id=created_factor.id,
                    params={"iteration": i},
                    total_return=0.1 * (i + 1),
                    sharpe_ratio=0.5,
                    max_drawdown=0.1,
                    win_rate=0.5,
                    trade_count=10,
                )
                created_records.append(record)
            
            # Export to JSON
            json_content = record_manager.export_records(created_factor.id, format="json")
            
            # Parse JSON
            parsed_records = json.loads(json_content)
            
            # Verify count
            assert len(parsed_records) == num_records
            
            # Verify data matches
            for parsed in parsed_records:
                # Find matching original record
                original = next(r for r in created_records if r.id == parsed["id"])
                
                assert parsed["factor_id"] == original.factor_id
                assert parsed["total_return"] == original.total_return
                assert parsed["sharpe_ratio"] == original.sharpe_ratio
                assert parsed["trade_count"] == original.trade_count
                assert parsed["params"] == original.params
        finally:
            db.close()


class TestFactorExistenceValidationProperties:
    """Property tests for factor existence validation."""

    @settings(max_examples=100)
    @given(factor_id=factor_id_strategy())
    def test_factor_existence_validation(self, factor_id: str):
        """
        Feature: factor-management-system, Property 23: Factor Existence Validation
        Validates: Requirements 8.3
        
        *For any* non-existent factor ID, attempting to create a backtest record
        for that factor should raise an error.
        """
        import pytest
        
        # Create fresh database for each test
        db = DatabaseManager(":memory:")
        db.initialize_schema()
        record_manager = BacktestRecordManager(db)
        
        try:
            # Attempt to create record for non-existent factor
            with pytest.raises(BacktestFactorNotFoundError):
                record_manager.create_record_direct(
                    factor_id=factor_id,  # Non-existent factor
                    params={},
                    total_return=0.1,
                    sharpe_ratio=0.5,
                    max_drawdown=0.1,
                    win_rate=0.5,
                    trade_count=10,
                )
        finally:
            db.close()


class TestDocumentUploadQueryProperties:
    """Property tests for document upload and query round-trip."""

    @settings(max_examples=100)
    @given(
        factor=factor_strategy(),
        filename=st.text(
            min_size=1,
            max_size=20,
            alphabet=st.characters(whitelist_categories=('L', 'N')),
        ).filter(lambda x: x.strip() != ''),
        content=st.text(min_size=1, max_size=500),
    )
    def test_document_upload_query_roundtrip(
        self,
        factor: Factor,
        filename: str,
        content: str,
    ):
        """
        Feature: factor-management-system, Property 14: Document Upload and Query Round-Trip
        Validates: Requirements 4.1, 4.3
        
        *For any* valid document file (markdown) uploaded to a backtest record,
        querying documents for that record should return the uploaded document
        with correct metadata and content.
        """
        import tempfile
        import os
        
        # Create fresh database for each test
        db = DatabaseManager(":memory:")
        db.initialize_schema()
        factor_manager = FactorManager(db)
        record_manager = BacktestRecordManager(db)
        
        # Use temp directory for document storage
        with tempfile.TemporaryDirectory() as temp_dir:
            doc_manager = DocumentManager(db, storage_path=temp_dir)
            
            try:
                # Create factor
                created_factor = factor_manager.create_factor(
                    name=factor.name,
                    description=factor.description,
                )
                
                # Create backtest record
                record = record_manager.create_record_direct(
                    factor_id=created_factor.id,
                    params={},
                    total_return=0.1,
                    sharpe_ratio=0.5,
                    max_drawdown=0.1,
                    win_rate=0.5,
                    trade_count=10,
                )
                
                # Upload document from content
                md_filename = f"{filename}.md"
                created_doc = doc_manager.upload_document_from_content(
                    backtest_record_id=record.id,
                    filename=md_filename,
                    content=content,
                    file_type="markdown",
                )
                
                # Query documents for the record
                documents = doc_manager.get_documents(record.id)
                
                # Verify document is returned
                assert len(documents) == 1
                retrieved_doc = documents[0]
                
                # Verify metadata
                assert retrieved_doc.id == created_doc.id
                assert retrieved_doc.backtest_record_id == record.id
                assert retrieved_doc.filename == md_filename
                assert retrieved_doc.file_type == "markdown"
                
                # Verify content
                assert retrieved_doc.content == content
                
                # Verify file exists
                assert os.path.exists(retrieved_doc.file_path)
            finally:
                db.close()


class TestDocumentSearchProperties:
    """Property tests for Document full-text search operations."""

    @settings(max_examples=100)
    @given(
        factor=factor_strategy(),
        search_word=st.text(
            min_size=3,
            max_size=20,
            alphabet=st.characters(whitelist_categories=('L',)),
        ).filter(lambda x: x.strip() != '' and x.isalpha()),
    )
    def test_document_fulltext_search(self, factor: Factor, search_word: str):
        """
        Feature: factor-management-system, Property 16: Document Full-Text Search
        Validates: Requirements 4.5
        
        *For any* markdown document containing specific text, searching for that
        text should return the document in the results.
        """
        # Create fresh database for each test
        db = DatabaseManager(":memory:")
        db.initialize_schema()
        factor_repo = FactorRepository(db)
        record_repo = BacktestRecordRepository(db)
        doc_repo = DocumentRepository(db)
        
        try:
            # Create factor
            created_factor = factor_repo.create(factor)
            
            # Create backtest record
            record = BacktestRecord(
                factor_id=created_factor.id,
                params={},
                total_return=0.1,
                sharpe_ratio=0.5,
                max_drawdown=0.1,
                win_rate=0.5,
                trade_count=10,
            )
            created_record = record_repo.create(record)
            
            # Create document with the search word in content
            content = f"This is a test document containing the word {search_word} for testing."
            doc = Document(
                backtest_record_id=created_record.id,
                filename="test.md",
                file_type="markdown",
                content=content,
                file_path="/path/to/test.md",
            )
            created_doc = doc_repo.create(doc)
            
            # Search for the word
            results = doc_repo.search_fulltext(search_word)
            
            # The document should be in results
            result_ids = [d.id for d in results]
            assert created_doc.id in result_ids
            
            # Verify the found document has the correct content
            found_doc = next(d for d in results if d.id == created_doc.id)
            assert search_word in found_doc.content
        finally:
            db.close()


class TestFactorDeletionCascadeProperties:
    """Property tests for factor deletion cascade."""

    @settings(max_examples=100)
    @given(
        factor=factor_strategy(),
        num_records=st.integers(min_value=1, max_value=5),
    )
    def test_factor_deletion_cascades_to_backtest_records(
        self,
        factor: Factor,
        num_records: int,
    ):
        """
        Feature: factor-management-system, Property 3: Factor Deletion Cascades
        Validates: Requirements 1.4
        
        *For any* factor with associated backtest records, deleting the factor
        should remove the factor and all its backtest records.
        """
        import tempfile
        
        # Create fresh database for each test
        db = DatabaseManager(":memory:")
        db.initialize_schema()
        factor_repo = FactorRepository(db)
        record_repo = BacktestRecordRepository(db)
        
        with tempfile.TemporaryDirectory() as temp_dir:
            factor_manager = FactorManager(db, storage_path=temp_dir)
            
            try:
                # Create factor
                created_factor = factor_repo.create(factor)
                
                # Create backtest records for the factor
                record_ids = []
                for i in range(num_records):
                    record = BacktestRecord(
                        factor_id=created_factor.id,
                        params={"iteration": i},
                        total_return=0.1 * i,
                        sharpe_ratio=0.5,
                        max_drawdown=0.1,
                        win_rate=0.5,
                        trade_count=10,
                    )
                    created_record = record_repo.create(record)
                    record_ids.append(created_record.id)
                
                # Verify records exist
                records_before = record_repo.get_by_factor(created_factor.id)
                assert len(records_before) == num_records
                
                # Delete the factor
                result = factor_manager.delete_factor(created_factor.id)
                assert result is True
                
                # Verify factor is deleted
                assert factor_repo.get(created_factor.id) is None
                
                # Verify all backtest records are deleted (cascade)
                records_after = record_repo.get_by_factor(created_factor.id)
                assert len(records_after) == 0
                
                # Verify each record is individually deleted
                for record_id in record_ids:
                    assert record_repo.get(record_id) is None
            finally:
                db.close()



class TestDocumentCascadeDeletionProperties:
    """Property tests for document cascade deletion."""

    @settings(max_examples=100)
    @given(
        factor=factor_strategy(),
        num_docs=st.integers(min_value=1, max_value=3),
    )
    def test_document_cascade_deletion_on_factor_delete(
        self,
        factor: Factor,
        num_docs: int,
    ):
        """
        Feature: factor-management-system, Property 15: Document Cascade Deletion
        Validates: Requirements 4.4
        
        *For any* factor with backtest records that have associated documents,
        deleting the factor should also delete all associated documents from
        both the database and storage.
        """
        import tempfile
        import os
        
        # Create fresh database for each test
        db = DatabaseManager(":memory:")
        db.initialize_schema()
        factor_repo = FactorRepository(db)
        record_repo = BacktestRecordRepository(db)
        doc_repo = DocumentRepository(db)
        
        with tempfile.TemporaryDirectory() as temp_dir:
            factor_manager = FactorManager(db, storage_path=temp_dir)
            
            try:
                # Create factor
                created_factor = factor_repo.create(factor)
                
                # Create a backtest record
                record = BacktestRecord(
                    factor_id=created_factor.id,
                    params={},
                    total_return=0.1,
                    sharpe_ratio=0.5,
                    max_drawdown=0.1,
                    win_rate=0.5,
                    trade_count=10,
                )
                created_record = record_repo.create(record)
                
                # Create documents for the backtest record
                doc_ids = []
                file_paths = []
                for i in range(num_docs):
                    # Create storage directory
                    storage_dir = os.path.join(temp_dir, created_record.id)
                    os.makedirs(storage_dir, exist_ok=True)
                    
                    # Create file
                    filename = f"doc_{i}.md"
                    file_path = os.path.join(storage_dir, filename)
                    with open(file_path, "w") as f:
                        f.write(f"Document content {i}")
                    
                    # Create document in DB
                    doc = Document(
                        backtest_record_id=created_record.id,
                        filename=filename,
                        file_type="markdown",
                        content=f"Document content {i}",
                        file_path=file_path,
                    )
                    created_doc = doc_repo.create(doc)
                    doc_ids.append(created_doc.id)
                    file_paths.append(file_path)
                
                # Verify documents exist in DB
                docs_before = doc_repo.get_by_backtest_record(created_record.id)
                assert len(docs_before) == num_docs
                
                # Verify files exist on disk
                for file_path in file_paths:
                    assert os.path.exists(file_path)
                
                # Delete the factor (should cascade to records and documents)
                result = factor_manager.delete_factor(created_factor.id)
                assert result is True
                
                # Verify factor is deleted
                assert factor_repo.get(created_factor.id) is None
                
                # Verify backtest record is deleted
                assert record_repo.get(created_record.id) is None
                
                # Verify all documents are deleted from DB
                docs_after = doc_repo.get_by_backtest_record(created_record.id)
                assert len(docs_after) == 0
                
                # Verify each document is individually deleted from DB
                for doc_id in doc_ids:
                    assert doc_repo.get(doc_id) is None
                
                # Verify files are deleted from disk
                for file_path in file_paths:
                    assert not os.path.exists(file_path)
            finally:
                db.close()



class TestFactorUpdatePreservesRecordsProperties:
    """Property tests for factor update preserving backtest records."""

    @settings(max_examples=100)
    @given(
        factor=factor_strategy(),
        num_records=st.integers(min_value=1, max_value=5),
        new_name=st.text(
            min_size=1,
            max_size=100,
            alphabet=st.characters(whitelist_categories=('L', 'N', 'P', 'S'), whitelist_characters=' _-'),
        ).filter(lambda x: x.strip() != ''),
        new_description=st.text(max_size=500),
    )
    def test_factor_update_preserves_backtest_records(
        self,
        factor: Factor,
        num_records: int,
        new_name: str,
        new_description: str,
    ):
        """
        Feature: factor-management-system, Property 2: Factor Update Preserves Backtest Records
        Validates: Requirements 1.3
        
        *For any* factor with associated backtest records, updating the factor's
        metadata (name, description, category) should not modify or delete any
        backtest records.
        """
        # Create fresh database for each test
        db = DatabaseManager(":memory:")
        db.initialize_schema()
        factor_manager = FactorManager(db)
        record_repo = BacktestRecordRepository(db)
        
        try:
            # Create factor
            created_factor = factor_manager.create_factor(
                name=factor.name,
                description=factor.description,
                formula=factor.formula,
                parameters=factor.parameters,
                data_requirements=factor.data_requirements,
                status=factor.status,
                metadata=factor.metadata,
            )
            
            # Create backtest records for the factor
            original_records = []
            for i in range(num_records):
                record = BacktestRecord(
                    factor_id=created_factor.id,
                    params={"iteration": i, "value": 0.5 * i},
                    total_return=0.1 * (i + 1),
                    sharpe_ratio=0.5 + i * 0.1,
                    max_drawdown=0.1 + i * 0.01,
                    win_rate=0.5,
                    trade_count=10 + i,
                    rank_ic_mean=0.05 * i if i % 2 == 0 else None,
                    notes=f"Record {i}",
                    tags=[f"tag_{i}"],
                )
                created_record = record_repo.create(record)
                original_records.append(created_record)
            
            # Verify records exist before update
            records_before = record_repo.get_by_factor(created_factor.id)
            assert len(records_before) == num_records
            
            # Update the factor with new metadata
            # Use a unique name to avoid conflicts
            unique_new_name = f"{new_name}_{created_factor.id[:8]}"
            updated_factor = factor_manager.update_factor(
                factor_id=created_factor.id,
                name=unique_new_name,
                description=new_description,
                formula="new_formula",
                parameters={"new_param": 123},
                metadata={"updated": True},
            )
            
            # Verify factor was updated
            assert updated_factor.name == unique_new_name
            assert updated_factor.description == new_description
            
            # Verify all backtest records still exist
            records_after = record_repo.get_by_factor(created_factor.id)
            assert len(records_after) == num_records
            
            # Verify each record's data is unchanged
            for original in original_records:
                retrieved = record_repo.get(original.id)
                assert retrieved is not None
                assert retrieved.id == original.id
                assert retrieved.factor_id == original.factor_id
                assert retrieved.params == original.params
                assert retrieved.total_return == original.total_return
                assert retrieved.sharpe_ratio == original.sharpe_ratio
                assert retrieved.max_drawdown == original.max_drawdown
                assert retrieved.win_rate == original.win_rate
                assert retrieved.trade_count == original.trade_count
                assert retrieved.rank_ic_mean == original.rank_ic_mean
                assert retrieved.notes == original.notes
                assert retrieved.tags == original.tags
        finally:
            db.close()



class TestLLMExtractionSchemaValidationProperties:
    """Property tests for LLM extraction schema validation."""

    @settings(max_examples=100)
    @given(
        name=st.text(min_size=1, max_size=100).filter(lambda x: x.strip() != ''),
        description=st.one_of(st.none(), st.text(max_size=500)),
        category=st.one_of(st.none(), st.sampled_from(["momentum", "value", "technical", "fundamental", "sentiment", "other"])),
        formula=st.one_of(st.none(), st.text(max_size=200)),
        parameters=st.dictionaries(
            keys=st.text(min_size=1, max_size=20, alphabet=st.characters(whitelist_categories=('L', 'N'))),
            values=st.one_of(st.floats(allow_nan=False, allow_infinity=False), st.integers(), st.text(max_size=50)),
            min_size=0,
            max_size=5,
        ),
        data_requirements=st.lists(st.text(min_size=1, max_size=50), min_size=0, max_size=5),
        expected_performance=st.one_of(st.none(), st.text(max_size=200)),
    )
    def test_llm_extraction_produces_valid_schema_json(
        self,
        name: str,
        description,
        category,
        formula,
        parameters,
        data_requirements,
        expected_performance,
    ):
        """
        Feature: factor-management-system, Property 17: LLM Extraction Produces Valid Schema JSON
        Validates: Requirements 6.1, 6.5
        
        *For any* LLM extraction result, the output should be valid JSON that
        conforms to the Factor_Schema definition.
        """
        import json
        from unittest.mock import patch, MagicMock
        from factor_management.ai.llm_parser import LLMParser, VALID_CATEGORIES
        from factor_management.models.extraction import LLMConfig, FactorExtraction
        
        # Build mock response JSON
        mock_response = {"name": name}
        if description is not None:
            mock_response["description"] = description
        if category is not None:
            mock_response["category_suggestion"] = category
        if formula is not None:
            mock_response["formula"] = formula
        if parameters:
            mock_response["parameters"] = parameters
        if data_requirements:
            mock_response["data_requirements"] = data_requirements
        if expected_performance is not None:
            mock_response["expected_performance"] = expected_performance
        
        # Create parser with mock config
        config = LLMConfig(api_key="test_key")
        parser = LLMParser(config)
        
        # Mock the API call
        with patch.object(parser, '_call_api', return_value=json.dumps(mock_response)):
            result = parser.extract_factor_info("Test markdown content")
        
        # Verify result is a FactorExtraction
        assert isinstance(result, FactorExtraction)
        
        # Verify name is captured
        assert result.name == name
        
        # Verify category_suggestion is valid if present
        if result.category_suggestion is not None:
            assert result.category_suggestion in VALID_CATEGORIES
        
        # Verify parameters is a dict
        assert isinstance(result.parameters, dict)
        
        # Verify data_requirements is a list
        assert isinstance(result.data_requirements, list)
        
        # Verify confidence is between 0 and 1
        assert 0.0 <= result.confidence <= 1.0
        
        # Verify missing_fields is a list
        assert isinstance(result.missing_fields, list)
        
        # Since name is provided, it should not be in missing_fields
        assert "name" not in result.missing_fields



class TestLLMPartialExtractionProperties:
    """Property tests for LLM partial extraction indicating missing fields."""

    @settings(max_examples=100)
    @given(
        # Generate responses that may or may not have the required 'name' field
        has_name=st.booleans(),
        name_value=st.one_of(
            st.none(),
            st.just(""),
            st.just("   "),  # whitespace only
            st.text(min_size=1, max_size=100).filter(lambda x: x.strip() != ''),
        ),
        description=st.one_of(st.none(), st.text(max_size=200)),
    )
    def test_llm_partial_extraction_indicates_missing_fields(
        self,
        has_name: bool,
        name_value,
        description,
    ):
        """
        Feature: factor-management-system, Property 18: LLM Partial Extraction Indicates Missing Fields
        Validates: Requirements 6.4
        
        *For any* extraction where required fields cannot be determined, the result
        should include a non-empty missing_fields list indicating which fields are absent.
        """
        import json
        from unittest.mock import patch
        from factor_management.ai.llm_parser import LLMParser
        from factor_management.models.extraction import LLMConfig, FactorExtraction
        
        # Build mock response JSON
        mock_response = {}
        
        # Conditionally include name field
        if has_name and name_value is not None:
            mock_response["name"] = name_value
        
        if description is not None:
            mock_response["description"] = description
        
        # Create parser with mock config
        config = LLMConfig(api_key="test_key")
        parser = LLMParser(config)
        
        # Mock the API call
        with patch.object(parser, '_call_api', return_value=json.dumps(mock_response)):
            result = parser.extract_factor_info("Test markdown content")
        
        # Verify result is a FactorExtraction
        assert isinstance(result, FactorExtraction)
        
        # Determine if name is effectively missing
        name_is_missing = (
            not has_name or 
            name_value is None or 
            (isinstance(name_value, str) and name_value.strip() == "")
        )
        
        # Verify missing_fields correctly indicates missing required fields
        if name_is_missing:
            assert "name" in result.missing_fields, \
                f"Expected 'name' in missing_fields when name is missing/empty, got {result.missing_fields}"
        else:
            assert "name" not in result.missing_fields, \
                f"Expected 'name' not in missing_fields when name is present, got {result.missing_fields}"
        
        # Verify missing_fields is always a list
        assert isinstance(result.missing_fields, list)



class TestLLMConversationRefinementProperties:
    """Property tests for LLM conversation refinement."""

    @settings(max_examples=100)
    @given(
        initial_name=st.text(min_size=1, max_size=50).filter(lambda x: x.strip() != ''),
        initial_description=st.one_of(st.none(), st.text(max_size=200)),
        refined_name=st.text(min_size=1, max_size=50).filter(lambda x: x.strip() != ''),
        refined_description=st.text(min_size=1, max_size=200).filter(lambda x: x.strip() != ''),
        user_feedback=st.text(min_size=1, max_size=200).filter(lambda x: x.strip() != ''),
    )
    def test_llm_conversation_refinement_incorporates_feedback(
        self,
        initial_name: str,
        initial_description,
        refined_name: str,
        refined_description: str,
        user_feedback: str,
    ):
        """
        Feature: factor-management-system, Property 19: LLM Conversation Refinement
        Validates: Requirements 6.6
        
        *For any* initial extraction and user feedback, calling refine_extraction
        should produce an updated extraction that incorporates the feedback.
        """
        import json
        from unittest.mock import patch, MagicMock
        from factor_management.ai.llm_parser import LLMParser
        from factor_management.models.extraction import LLMConfig, FactorExtraction
        
        # Create initial extraction
        initial_extraction = FactorExtraction(
            name=initial_name,
            description=initial_description,
            category_suggestion="momentum",
            confidence=0.5,
            missing_fields=[],
        )
        
        # Build mock refined response
        refined_response = {
            "name": refined_name,
            "description": refined_description,
            "category_suggestion": "technical",  # Changed category
        }
        
        # Create parser with mock config
        config = LLMConfig(api_key="test_key")
        parser = LLMParser(config)
        
        # Track API calls to verify conversation history is maintained
        api_calls = []
        
        def mock_call_api(messages):
            api_calls.append(messages)
            return json.dumps(refined_response)
        
        # Mock the API call
        with patch.object(parser, '_call_api', side_effect=mock_call_api):
            result = parser.refine_extraction(initial_extraction, user_feedback)
        
        # Verify result is a FactorExtraction
        assert isinstance(result, FactorExtraction)
        
        # Verify the refined result has the new values
        assert result.name == refined_name
        assert result.description == refined_description
        assert result.category_suggestion == "technical"
        
        # Verify API was called
        assert len(api_calls) == 1
        
        # Verify conversation history includes user feedback
        messages = api_calls[0]
        user_messages = [m for m in messages if m.get("role") == "user"]
        assert len(user_messages) > 0
        
        # The last user message should contain the feedback
        last_user_message = user_messages[-1]["content"]
        assert user_feedback in last_user_message
        
        # Verify conversation history is maintained in parser
        assert len(parser._conversation_history) > 0
        
        # Verify the assistant response is in history
        assistant_messages = [m for m in parser._conversation_history if m.get("role") == "assistant"]
        assert len(assistant_messages) > 0

    @settings(max_examples=100)
    @given(
        initial_name=st.text(min_size=1, max_size=50).filter(lambda x: x.strip() != ''),
        feedback1=st.text(min_size=1, max_size=100).filter(lambda x: x.strip() != ''),
        feedback2=st.text(min_size=1, max_size=100).filter(lambda x: x.strip() != ''),
    )
    def test_llm_conversation_refinement_maintains_history(
        self,
        initial_name: str,
        feedback1: str,
        feedback2: str,
    ):
        """
        Feature: factor-management-system, Property 19: LLM Conversation Refinement
        Validates: Requirements 6.6
        
        *For any* sequence of refinements, the conversation history should be
        maintained across multiple calls to refine_extraction.
        """
        import json
        from unittest.mock import patch
        from factor_management.ai.llm_parser import LLMParser
        from factor_management.models.extraction import LLMConfig, FactorExtraction
        
        # Create initial extraction
        initial_extraction = FactorExtraction(
            name=initial_name,
            description="Initial description",
            confidence=0.5,
            missing_fields=[],
        )
        
        # Create parser with mock config
        config = LLMConfig(api_key="test_key")
        parser = LLMParser(config)
        
        call_count = [0]
        
        def mock_call_api(messages):
            call_count[0] += 1
            return json.dumps({
                "name": f"Refined name {call_count[0]}",
                "description": f"Refined description {call_count[0]}",
            })
        
        with patch.object(parser, '_call_api', side_effect=mock_call_api):
            # First refinement
            result1 = parser.refine_extraction(initial_extraction, feedback1)
            history_after_first = len(parser._conversation_history)
            
            # Second refinement
            result2 = parser.refine_extraction(result1, feedback2)
            history_after_second = len(parser._conversation_history)
        
        # Verify history grows with each refinement
        assert history_after_second > history_after_first
        
        # Verify both feedbacks are in the conversation history
        all_content = " ".join(
            m.get("content", "") for m in parser._conversation_history
            if isinstance(m.get("content"), str)
        )
        assert feedback1 in all_content
        assert feedback2 in all_content
        
        # Verify results are different
        assert result1.name != result2.name



class TestDataPersistenceRoundTripProperties:
    """Property tests for data persistence round-trip."""

    @settings(max_examples=100)
    @given(
        factor=factor_strategy(),
        num_records=st.integers(min_value=0, max_value=3),
    )
    def test_data_persistence_roundtrip(self, factor: Factor, num_records: int):
        """
        Feature: factor-management-system, Property 20: Data Persistence Round-Trip
        Validates: Requirements 7.1, 7.2
        
        *For any* factors, categories, and backtest records persisted to the database,
        creating a new FactorManager instance should load all the data correctly.
        """
        import tempfile
        import os
        
        # Create a temporary database file
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = os.path.join(temp_dir, "test.db")
            
            # First session: create and persist data
            db1 = DatabaseManager(db_path)
            db1.initialize_schema()
            
            try:
                factor_manager1 = FactorManager(db1)
                record_repo1 = BacktestRecordRepository(db1)
                
                # Create a category
                category_manager1 = CategoryManager(db1)
                created_category = category_manager1.create_category(
                    name=f"test_category_{factor.id[:8]}",
                    description="Test category for persistence",
                )
                
                # Create factor with the category
                created_factor = factor_manager1.create_factor(
                    name=factor.name,
                    description=factor.description,
                    category_id=created_category.id,
                    formula=factor.formula,
                    parameters=factor.parameters,
                    data_requirements=factor.data_requirements,
                    status=factor.status,
                    metadata=factor.metadata,
                )
                
                # Create backtest records
                created_records = []
                for i in range(num_records):
                    record = BacktestRecord(
                        factor_id=created_factor.id,
                        params={"iteration": i},
                        total_return=0.1 * (i + 1),
                        sharpe_ratio=0.5,
                        max_drawdown=0.1,
                        win_rate=0.5,
                        trade_count=10,
                    )
                    created = record_repo1.create(record)
                    created_records.append(created)
                
                # Close first connection
                db1.close()
                
                # Second session: load data from the same database
                db2 = DatabaseManager(db_path)
                
                factor_manager2 = FactorManager(db2)
                category_manager2 = CategoryManager(db2)
                record_repo2 = BacktestRecordRepository(db2)
                
                # Verify category is loaded
                loaded_category = category_manager2.get_category(created_category.id)
                assert loaded_category is not None
                assert loaded_category.name == created_category.name
                assert loaded_category.description == created_category.description
                
                # Verify factor is loaded
                loaded_factor = factor_manager2.get_factor(created_factor.id)
                assert loaded_factor is not None
                assert loaded_factor.name == created_factor.name
                assert loaded_factor.description == created_factor.description
                assert loaded_factor.category_id == created_factor.category_id
                assert loaded_factor.formula == created_factor.formula
                assert loaded_factor.parameters == created_factor.parameters
                assert loaded_factor.data_requirements == created_factor.data_requirements
                assert loaded_factor.status == created_factor.status
                assert loaded_factor.metadata == created_factor.metadata
                
                # Verify backtest records are loaded
                loaded_records = record_repo2.get_by_factor(created_factor.id)
                assert len(loaded_records) == num_records
                
                for original in created_records:
                    loaded = record_repo2.get(original.id)
                    assert loaded is not None
                    assert loaded.factor_id == original.factor_id
                    assert loaded.params == original.params
                    assert loaded.total_return == original.total_return
                    assert loaded.sharpe_ratio == original.sharpe_ratio
                
                db2.close()
            finally:
                if db1._connection is not None:
                    db1.close()


class TestExportImportRoundTripProperties:
    """Property tests for factor library export/import round-trip."""

    @settings(max_examples=100)
    @given(
        factor=factor_strategy(),
        num_records=st.integers(min_value=0, max_value=3),
    )
    def test_export_import_roundtrip_replace_mode(self, factor: Factor, num_records: int):
        """
        Feature: factor-management-system, Property 21: Factor Library Export/Import Round-Trip
        Validates: Requirements 7.4, 7.5
        
        *For any* factor library, exporting to JSON then importing in replace mode
        should result in equivalent data.
        """
        from factor_management.storage.export_import import (
            FactorLibraryExporter,
            FactorLibraryImporter,
            ImportMode,
        )
        
        # Create source database with data
        db_source = DatabaseManager(":memory:")
        db_source.initialize_schema()
        
        try:
            factor_manager = FactorManager(db_source)
            category_manager = CategoryManager(db_source)
            record_repo = BacktestRecordRepository(db_source)
            
            # Create a category
            created_category = category_manager.create_category(
                name=f"export_test_category_{factor.id[:8]}",
                description="Category for export test",
            )
            
            # Create factor
            created_factor = factor_manager.create_factor(
                name=factor.name,
                description=factor.description,
                category_id=created_category.id,
                formula=factor.formula,
                parameters=factor.parameters,
                data_requirements=factor.data_requirements,
                status=factor.status,
                metadata=factor.metadata,
            )
            
            # Create backtest records
            created_records = []
            for i in range(num_records):
                record = BacktestRecord(
                    factor_id=created_factor.id,
                    params={"iteration": i, "value": 0.5},
                    total_return=0.1 * (i + 1),
                    sharpe_ratio=0.5 + i * 0.1,
                    max_drawdown=0.1,
                    win_rate=0.5,
                    trade_count=10 + i,
                )
                created = record_repo.create(record)
                created_records.append(created)
            
            # Export to JSON
            exporter = FactorLibraryExporter(db_source)
            json_content = exporter.export_to_json()
            
            # Create target database and import
            db_target = DatabaseManager(":memory:")
            db_target.initialize_schema()
            
            importer = FactorLibraryImporter(db_target)
            stats = importer.import_from_json(json_content, mode=ImportMode.REPLACE)
            
            # Verify import stats
            assert stats["categories"] >= 1  # At least the created category
            assert stats["factors"] == 1
            assert stats["backtest_records"] == num_records
            
            # Verify data in target database
            target_factor_manager = FactorManager(db_target)
            target_category_manager = CategoryManager(db_target)
            target_record_repo = BacktestRecordRepository(db_target)
            
            # Verify category
            loaded_category = target_category_manager.get_category(created_category.id)
            assert loaded_category is not None
            assert loaded_category.name == created_category.name
            
            # Verify factor
            loaded_factor = target_factor_manager.get_factor(created_factor.id)
            assert loaded_factor is not None
            assert loaded_factor.name == created_factor.name
            assert loaded_factor.description == created_factor.description
            assert loaded_factor.category_id == created_factor.category_id
            assert loaded_factor.formula == created_factor.formula
            assert loaded_factor.parameters == created_factor.parameters
            assert loaded_factor.data_requirements == created_factor.data_requirements
            assert loaded_factor.status == created_factor.status
            assert loaded_factor.metadata == created_factor.metadata
            
            # Verify backtest records
            loaded_records = target_record_repo.get_by_factor(created_factor.id)
            assert len(loaded_records) == num_records
            
            for original in created_records:
                loaded = target_record_repo.get(original.id)
                assert loaded is not None
                assert loaded.factor_id == original.factor_id
                assert loaded.params == original.params
                assert loaded.total_return == original.total_return
                assert loaded.sharpe_ratio == original.sharpe_ratio
                assert loaded.trade_count == original.trade_count
            
            db_target.close()
        finally:
            db_source.close()

    @settings(max_examples=100)
    @given(
        factor1=factor_strategy(),
        factor2=factor_strategy(),
    )
    def test_export_import_roundtrip_merge_mode(self, factor1: Factor, factor2: Factor):
        """
        Feature: factor-management-system, Property 21: Factor Library Export/Import Round-Trip
        Validates: Requirements 7.4, 7.5
        
        *For any* factor library, exporting to JSON then importing in merge mode
        should result in merged data (existing + imported).
        """
        from factor_management.storage.export_import import (
            FactorLibraryExporter,
            FactorLibraryImporter,
            ImportMode,
        )
        
        # Ensure factors have different names
        factor1_name = f"factor1_{factor1.id[:8]}"
        factor2_name = f"factor2_{factor2.id[:8]}"
        
        # Create source database with factor1
        db_source = DatabaseManager(":memory:")
        db_source.initialize_schema()
        
        try:
            source_factor_manager = FactorManager(db_source)
            
            # Create factor1 in source
            created_factor1 = source_factor_manager.create_factor(
                name=factor1_name,
                description=factor1.description,
            )
            
            # Export source database
            exporter = FactorLibraryExporter(db_source)
            json_content = exporter.export_to_json()
            
            # Create target database with factor2 (different factor)
            db_target = DatabaseManager(":memory:")
            db_target.initialize_schema()
            
            target_factor_manager = FactorManager(db_target)
            
            # Create factor2 in target (pre-existing data)
            created_factor2 = target_factor_manager.create_factor(
                name=factor2_name,
                description=factor2.description,
            )
            
            # Import in merge mode
            importer = FactorLibraryImporter(db_target)
            stats = importer.import_from_json(json_content, mode=ImportMode.MERGE)
            
            # Verify both factors exist in target
            all_factors = target_factor_manager.list_factors()
            factor_names = {f.name for f in all_factors}
            
            # factor2 should still exist (pre-existing)
            assert factor2_name in factor_names
            
            # factor1 should be imported
            assert factor1_name in factor_names
            
            # Total should be 2 factors
            assert len(all_factors) == 2
            
            db_target.close()
        finally:
            db_source.close()


class TestIntegrationHookProperties:
    """Property tests for integration hook creating records."""

    @settings(max_examples=100)
    @given(
        factor=factor_strategy(),
        result=backtest_result_strategy(),
    )
    def test_integration_hook_creates_records(self, factor: Factor, result):
        """
        Feature: factor-management-system, Property 22: Integration Hook Creates Records
        Validates: Requirements 8.1, 8.5
        
        *For any* function decorated with @record_backtest that returns a BacktestResult,
        executing the function should automatically create a BacktestRecord for the
        specified factor.
        """
        from factor_management.integration import record_backtest
        
        # Create fresh database for each test
        db = DatabaseManager(":memory:")
        db.initialize_schema()
        factor_manager = FactorManager(db)
        record_manager = BacktestRecordManager(db)
        
        try:
            # Create factor
            created_factor = factor_manager.create_factor(
                name=factor.name,
                description=factor.description,
            )
            
            # Verify no records exist initially
            records_before = record_manager.get_records(created_factor.id)
            assert len(records_before) == 0
            
            # Create a decorated function that returns the result
            @record_backtest(
                factor_id=created_factor.id,
                record_manager=record_manager,
                notes="Auto-recorded via decorator",
                tags=["automated", "test"],
            )
            def mock_backtest():
                return result
            
            # Execute the decorated function
            returned_result = mock_backtest()
            
            # Verify the result is returned unchanged
            assert returned_result is result
            assert returned_result.total_return == result.total_return
            assert returned_result.sharpe_ratio == result.sharpe_ratio
            
            # Verify a record was created
            records_after = record_manager.get_records(created_factor.id)
            assert len(records_after) == 1
            
            # Verify the record contains correct data
            created_record = records_after[0]
            assert created_record.factor_id == created_factor.id
            assert created_record.total_return == result.total_return
            assert created_record.sharpe_ratio == result.sharpe_ratio
            assert created_record.max_drawdown == result.max_drawdown
            assert created_record.win_rate == result.win_rate
            assert created_record.trade_count == result.trade_count
            assert created_record.notes == "Auto-recorded via decorator"
            assert created_record.tags == ["automated", "test"]
        finally:
            db.close()

    @settings(max_examples=100)
    @given(
        factor=factor_strategy(),
        result=backtest_result_with_rank_ic_strategy(),
    )
    def test_integration_hook_creates_records_with_rank_ic(self, factor: Factor, result):
        """
        Feature: factor-management-system, Property 22: Integration Hook Creates Records
        Validates: Requirements 8.1, 8.5
        
        *For any* function decorated with @record_backtest that returns a BacktestResult
        with RankIC data, executing the function should automatically create a
        BacktestRecord that includes the RankIC metrics.
        """
        from factor_management.integration import record_backtest
        
        # Create fresh database for each test
        db = DatabaseManager(":memory:")
        db.initialize_schema()
        factor_manager = FactorManager(db)
        record_manager = BacktestRecordManager(db)
        
        try:
            # Create factor
            created_factor = factor_manager.create_factor(
                name=factor.name,
                description=factor.description,
            )
            
            # Create a decorated function that returns the result with RankIC
            @record_backtest(
                factor_id=created_factor.id,
                record_manager=record_manager,
            )
            def mock_backtest_with_rank_ic():
                return result
            
            # Execute the decorated function
            returned_result = mock_backtest_with_rank_ic()
            
            # Verify the result is returned unchanged
            assert returned_result is result
            
            # Verify a record was created with RankIC data
            records = record_manager.get_records(created_factor.id)
            assert len(records) == 1
            
            created_record = records[0]
            assert created_record.rank_ic_mean == result.rank_ic_result.rank_ic_mean
            assert created_record.rank_ic_std == result.rank_ic_result.rank_ic_std
            assert created_record.rank_ic_ir == result.rank_ic_result.rank_ic_ir
            assert created_record.positive_ratio == result.rank_ic_result.positive_ratio
        finally:
            db.close()

    @settings(max_examples=100)
    @given(
        factor=factor_strategy(),
        num_calls=st.integers(min_value=2, max_value=5),
    )
    def test_integration_hook_creates_multiple_records(self, factor: Factor, num_calls: int):
        """
        Feature: factor-management-system, Property 22: Integration Hook Creates Records
        Validates: Requirements 8.1, 8.5
        
        *For any* decorated function called multiple times, each call should create
        a separate BacktestRecord.
        """
        from factor_management.integration import record_backtest
        from vbt_backtest.data import BacktestResult
        
        # Create fresh database for each test
        db = DatabaseManager(":memory:")
        db.initialize_schema()
        factor_manager = FactorManager(db)
        record_manager = BacktestRecordManager(db)
        
        try:
            # Create factor
            created_factor = factor_manager.create_factor(
                name=factor.name,
                description=factor.description,
            )
            
            call_count = 0
            
            @record_backtest(
                factor_id=created_factor.id,
                record_manager=record_manager,
            )
            def mock_backtest_varying():
                nonlocal call_count
                call_count += 1
                return BacktestResult(
                    params={"call": call_count},
                    total_return=0.1 * call_count,
                    sharpe_ratio=0.5,
                    max_drawdown=0.1,
                    win_rate=0.5,
                    trade_count=10 * call_count,
                )
            
            # Call the function multiple times
            for _ in range(num_calls):
                mock_backtest_varying()
            
            # Verify correct number of records created
            records = record_manager.get_records(created_factor.id)
            assert len(records) == num_calls
            
            # Verify each record has unique data
            trade_counts = {r.trade_count for r in records}
            assert len(trade_counts) == num_calls
        finally:
            db.close()
