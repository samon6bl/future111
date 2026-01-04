"""
Shared fixtures for Factor Management System tests.
"""

from __future__ import annotations

import pytest
from hypothesis import strategies as st

from vbt_backtest.data import BacktestResult
from vbt_backtest.rank_ic import RankICResult
from factor_management.models.entities import Factor, Category, BacktestRecord, FactorStatus
from factor_management.storage.database import DatabaseManager
import pandas as pd
from datetime import datetime, timedelta


# Pytest fixtures

@pytest.fixture
def db_manager():
    """Create an in-memory database manager for testing."""
    manager = DatabaseManager(":memory:")
    manager.initialize_schema()
    yield manager
    manager.close()


# Hypothesis strategies for generating test data

# Strategy for valid factor names (non-empty, alphanumeric with some special chars)
factor_name_strategy = st.text(
    min_size=1,
    max_size=100,
    alphabet=st.characters(whitelist_categories=('L', 'N', 'P', 'S'), whitelist_characters=' _-'),
).filter(lambda x: x.strip() != '')

# Strategy for factor descriptions
factor_description_strategy = st.text(max_size=500)

# Strategy for factor parameters
factor_params_strategy = st.dictionaries(
    keys=st.text(min_size=1, max_size=20, alphabet=st.characters(whitelist_categories=('L', 'N'))),
    values=st.one_of(
        st.floats(min_value=-1e6, max_value=1e6, allow_nan=False, allow_infinity=False),
        st.integers(min_value=-1000000, max_value=1000000),
        st.text(min_size=0, max_size=50),
    ),
    min_size=0,
    max_size=5,
)

# Strategy for data requirements
data_requirements_strategy = st.lists(
    st.text(min_size=1, max_size=50, alphabet=st.characters(whitelist_categories=('L', 'N', 'P'))),
    min_size=0,
    max_size=5,
)


@st.composite
def factor_strategy(draw):
    """Generate random Factor objects for property testing."""
    return Factor(
        name=draw(factor_name_strategy),
        description=draw(factor_description_strategy),
        formula=draw(st.one_of(st.none(), st.text(max_size=200))),
        parameters=draw(factor_params_strategy),
        data_requirements=draw(data_requirements_strategy),
        status=draw(st.sampled_from(list(FactorStatus))),
        metadata=draw(st.dictionaries(
            keys=st.text(min_size=1, max_size=20, alphabet=st.characters(whitelist_categories=('L', 'N'))),
            values=st.text(max_size=50),
            min_size=0,
            max_size=3,
        )),
    )


@st.composite
def category_strategy(draw):
    """Generate random Category objects for property testing."""
    return Category(
        name=draw(st.text(
            min_size=1,
            max_size=50,
            alphabet=st.characters(whitelist_categories=('L', 'N', 'P', 'S'), whitelist_characters=' _-'),
        ).filter(lambda x: x.strip() != '')),
        description=draw(st.text(max_size=200)),
    )


@st.composite
def backtest_result_strategy(draw):
    """Generate random BacktestResult objects for property testing."""
    params = draw(st.dictionaries(
        keys=st.text(min_size=1, max_size=20, alphabet=st.characters(
            whitelist_categories=('L', 'N', 'P')
        )),
        values=st.one_of(
            st.floats(min_value=-1e6, max_value=1e6, allow_nan=False, allow_infinity=False),
            st.integers(min_value=-1000000, max_value=1000000),
            st.text(min_size=0, max_size=50),
        ),
        min_size=0,
        max_size=5,
    ))
    
    return BacktestResult(
        params=params,
        total_return=draw(st.floats(min_value=-1.0, max_value=10.0, allow_nan=False, allow_infinity=False)),
        sharpe_ratio=draw(st.floats(min_value=-5.0, max_value=5.0, allow_nan=False, allow_infinity=False)),
        max_drawdown=draw(st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False)),
        win_rate=draw(st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False)),
        trade_count=draw(st.integers(min_value=0, max_value=10000)),
        factor_values=None,
        returns=None,
        portfolio=None,
        rank_ic_result=None,
    )


@st.composite
def backtest_result_with_rank_ic_strategy(draw):
    """Generate random BacktestResult with RankIC data for property testing."""
    params = draw(st.dictionaries(
        keys=st.text(min_size=1, max_size=20, alphabet=st.characters(
            whitelist_categories=('L', 'N', 'P')
        )),
        values=st.one_of(
            st.floats(min_value=-1e6, max_value=1e6, allow_nan=False, allow_infinity=False),
            st.integers(min_value=-1000000, max_value=1000000),
            st.text(min_size=0, max_size=50),
        ),
        min_size=0,
        max_size=5,
    ))
    
    rank_ic_result = RankICResult(
        rank_ic_mean=draw(st.floats(min_value=-1.0, max_value=1.0, allow_nan=False, allow_infinity=False)),
        rank_ic_std=draw(st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False)),
        rank_ic_ir=draw(st.floats(min_value=-10.0, max_value=10.0, allow_nan=False, allow_infinity=False)),
        rank_ic_series=pd.Series(dtype=float),
        positive_ratio=draw(st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False)),
    )
    
    return BacktestResult(
        params=params,
        total_return=draw(st.floats(min_value=-1.0, max_value=10.0, allow_nan=False, allow_infinity=False)),
        sharpe_ratio=draw(st.floats(min_value=-5.0, max_value=5.0, allow_nan=False, allow_infinity=False)),
        max_drawdown=draw(st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False)),
        win_rate=draw(st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False)),
        trade_count=draw(st.integers(min_value=0, max_value=10000)),
        factor_values=None,
        returns=None,
        portfolio=None,
        rank_ic_result=rank_ic_result,
    )


@st.composite
def factor_id_strategy(draw):
    """Generate valid factor IDs."""
    return draw(st.uuids().map(str))


@st.composite
def backtest_record_entity_strategy(draw, factor_id: str = None):
    """Generate random BacktestRecord entity objects for property testing."""
    return BacktestRecord(
        factor_id=factor_id or draw(st.uuids().map(str)),
        params=draw(factor_params_strategy),
        total_return=draw(st.floats(min_value=-1.0, max_value=10.0, allow_nan=False, allow_infinity=False)),
        sharpe_ratio=draw(st.floats(min_value=-5.0, max_value=5.0, allow_nan=False, allow_infinity=False)),
        max_drawdown=draw(st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False)),
        win_rate=draw(st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False)),
        trade_count=draw(st.integers(min_value=0, max_value=10000)),
        rank_ic_mean=draw(st.one_of(st.none(), st.floats(min_value=-1.0, max_value=1.0, allow_nan=False, allow_infinity=False))),
        rank_ic_std=draw(st.one_of(st.none(), st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False))),
        rank_ic_ir=draw(st.one_of(st.none(), st.floats(min_value=-10.0, max_value=10.0, allow_nan=False, allow_infinity=False))),
        positive_ratio=draw(st.one_of(st.none(), st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False))),
        notes=draw(st.text(max_size=200)),
        tags=draw(st.lists(st.text(min_size=1, max_size=20), min_size=0, max_size=5)),
    )



@st.composite
def document_strategy(draw, backtest_record_id: str = None):
    """Generate random Document objects for property testing."""
    from factor_management.models.entities import Document
    
    file_types = ["markdown", "pdf", "image"]
    return Document(
        backtest_record_id=backtest_record_id or draw(st.uuids().map(str)),
        filename=draw(st.text(
            min_size=1,
            max_size=50,
            alphabet=st.characters(whitelist_categories=('L', 'N'), whitelist_characters='._-'),
        ).filter(lambda x: x.strip() != '')),
        file_type=draw(st.sampled_from(file_types)),
        content=draw(st.one_of(st.none(), st.text(min_size=1, max_size=500))),
        file_path=draw(st.text(
            min_size=1,
            max_size=100,
            alphabet=st.characters(whitelist_categories=('L', 'N'), whitelist_characters='/._-'),
        ).filter(lambda x: x.strip() != '')),
    )


# Strategy for generating searchable text content
searchable_text_strategy = st.text(
    min_size=5,
    max_size=200,
    alphabet=st.characters(whitelist_categories=('L', 'N', 'P', 'S'), whitelist_characters=' '),
).filter(lambda x: len(x.split()) >= 2)  # At least 2 words
