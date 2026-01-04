"""
Pytest fixtures and Hypothesis strategies for causal analysis tests.
"""

from __future__ import annotations

import pandas as pd
import numpy as np
from hypothesis import strategies as st
from datetime import datetime, timedelta


# =============================================================================
# Hypothesis Strategies for Tick Data
# =============================================================================


@st.composite
def numeric_dataframe_strategy(
    draw,
    min_rows: int = 50,
    max_rows: int = 200,
    min_cols: int = 2,
    max_cols: int = 5,
    include_outliers: bool = True,
    outlier_ratio: float = 0.05,
):
    """
    Generate random numeric DataFrame for preprocessing tests.
    
    Args:
        draw: Hypothesis draw function
        min_rows: Minimum number of rows
        max_rows: Maximum number of rows
        min_cols: Minimum number of columns
        max_cols: Maximum number of columns
        include_outliers: Whether to include outliers
        outlier_ratio: Ratio of outliers to include
        
    Returns:
        pd.DataFrame: Numeric DataFrame with optional outliers
    """
    n_rows = draw(st.integers(min_value=min_rows, max_value=max_rows))
    n_cols = draw(st.integers(min_value=min_cols, max_value=max_cols))
    
    data = {}
    for i in range(n_cols):
        col_name = f"var_{i}"
        # Generate base values from normal distribution
        base_values = draw(st.lists(
            st.floats(min_value=-100.0, max_value=100.0, allow_nan=False, allow_infinity=False),
            min_size=n_rows,
            max_size=n_rows,
        ))
        
        if include_outliers:
            # Add outliers
            n_outliers = int(n_rows * outlier_ratio)
            outlier_indices = draw(st.lists(
                st.integers(min_value=0, max_value=n_rows - 1),
                min_size=n_outliers,
                max_size=n_outliers,
                unique=True,
            ))
            for idx in outlier_indices:
                # Make outlier significantly larger/smaller
                multiplier = draw(st.sampled_from([-10, -5, 5, 10]))
                base_values[idx] = base_values[idx] * multiplier + draw(
                    st.floats(min_value=100, max_value=500)
                ) * (1 if multiplier > 0 else -1)
        
        data[col_name] = base_values
    
    return pd.DataFrame(data)


@st.composite
def time_series_dataframe_strategy(
    draw,
    min_rows: int = 100,
    max_rows: int = 300,
    n_stationary: int = 2,
    n_non_stationary: int = 2,
):
    """
    Generate DataFrame with mix of stationary and non-stationary time series.
    
    Args:
        draw: Hypothesis draw function
        min_rows: Minimum number of rows
        max_rows: Maximum number of rows
        n_stationary: Number of stationary columns
        n_non_stationary: Number of non-stationary columns
        
    Returns:
        pd.DataFrame: DataFrame with stationary and non-stationary columns
    """
    n_rows = draw(st.integers(min_value=min_rows, max_value=max_rows))
    
    data = {}
    
    # Generate stationary series (strongly mean-reverting)
    # Use white noise or very low phi AR(1) to ensure ADF test passes
    for i in range(n_stationary):
        col_name = f"stationary_{i}"
        # Use white noise (guaranteed stationary) or very low phi AR(1)
        use_white_noise = draw(st.booleans())
        noise_scale = draw(st.floats(min_value=0.5, max_value=2.0))
        
        if use_white_noise:
            # White noise is guaranteed to be stationary
            values = list(np.random.normal(0, noise_scale, n_rows))
        else:
            # AR(1) with very low phi (0.1-0.3) for strong mean reversion
            # This ensures the series is clearly stationary for ADF test
            phi = draw(st.floats(min_value=0.1, max_value=0.3))
            values = [0.0]
            for _ in range(n_rows - 1):
                noise = np.random.normal(0, noise_scale)
                values.append(phi * values[-1] + noise)
        
        data[col_name] = values
    
    # Generate non-stationary series (random walk with drift)
    for i in range(n_non_stationary):
        col_name = f"non_stationary_{i}"
        # Random walk with optional drift - clearly non-stationary
        noise_scale = draw(st.floats(min_value=0.5, max_value=2.0))
        drift = draw(st.floats(min_value=0.05, max_value=0.2))  # Positive drift to ensure trend
        
        values = [100.0]  # Start at 100
        for _ in range(n_rows - 1):
            noise = np.random.normal(drift, noise_scale)
            values.append(values[-1] + noise)
        
        data[col_name] = values
    
    return pd.DataFrame(data)


@st.composite
def cointegrated_pair_strategy(
    draw,
    min_rows: int = 100,
    max_rows: int = 300,
):
    """
    Generate a pair of cointegrated time series.
    
    Args:
        draw: Hypothesis draw function
        min_rows: Minimum number of rows
        max_rows: Maximum number of rows
        
    Returns:
        pd.DataFrame: DataFrame with two cointegrated columns
    """
    n_rows = draw(st.integers(min_value=min_rows, max_value=max_rows))
    
    # Generate a random walk (non-stationary)
    noise_scale = draw(st.floats(min_value=0.5, max_value=2.0))
    
    x = [100.0]
    for _ in range(n_rows - 1):
        x.append(x[-1] + np.random.normal(0, noise_scale))
    
    # Generate cointegrated series: y = beta * x + stationary_error
    beta = draw(st.floats(min_value=0.5, max_value=2.0))
    error_scale = draw(st.floats(min_value=0.1, max_value=0.5))
    
    # Stationary error (AR(1) with phi < 1)
    phi = 0.5
    error = [0.0]
    for _ in range(n_rows - 1):
        error.append(phi * error[-1] + np.random.normal(0, error_scale))
    
    y = [beta * xi + ei for xi, ei in zip(x, error)]
    
    return pd.DataFrame({
        'x': x,
        'y': y,
    })

@st.composite
def tick_data_strategy(
    draw,
    min_ticks: int = 10,
    max_ticks: int = 200,
    include_open_interest: bool = True,
    include_turnover: bool = True,
):
    """
    Generate random tick data for testing.
    
    Args:
        draw: Hypothesis draw function
        min_ticks: Minimum number of ticks
        max_ticks: Maximum number of ticks
        include_open_interest: Whether to include open_interest column
        include_turnover: Whether to include turnover column
        
    Returns:
        pd.DataFrame: Tick data with datetime, price, volume, and optional columns
    """
    n_ticks = draw(st.integers(min_value=min_ticks, max_value=max_ticks))
    
    # Generate timestamps (500ms intervals)
    base_time = datetime(2024, 1, 1, 9, 0, 0)
    timestamps = [base_time + timedelta(milliseconds=500 * i) for i in range(n_ticks)]
    
    # Generate prices (random walk)
    base_price = draw(st.floats(min_value=100.0, max_value=10000.0))
    price_changes = draw(st.lists(
        st.floats(min_value=-10.0, max_value=10.0),
        min_size=n_ticks,
        max_size=n_ticks,
    ))
    prices = [base_price]
    for change in price_changes[1:]:
        prices.append(max(1.0, prices[-1] + change))  # Ensure positive price
    
    # Generate volumes (positive integers)
    volumes = draw(st.lists(
        st.integers(min_value=1, max_value=10000),
        min_size=n_ticks,
        max_size=n_ticks,
    ))
    
    data = {
        'datetime': timestamps,
        'price': prices,
        'volume': volumes,
    }
    
    # Optional: open_interest (cumulative, so monotonically increasing or stable)
    if include_open_interest:
        base_oi = draw(st.integers(min_value=1000, max_value=100000))
        oi_changes = draw(st.lists(
            st.integers(min_value=-100, max_value=200),
            min_size=n_ticks,
            max_size=n_ticks,
        ))
        open_interests = [base_oi]
        for change in oi_changes[1:]:
            open_interests.append(max(0, open_interests[-1] + change))
        data['open_interest'] = open_interests
    
    # Optional: turnover (price * volume approximately)
    if include_turnover:
        turnovers = [p * v for p, v in zip(prices, volumes)]
        data['turnover'] = turnovers
    
    return pd.DataFrame(data)


@st.composite
def aggregation_period_strategy(draw):
    """
    Generate valid aggregation periods.
    
    Returns:
        str: A valid pandas resample period string
    """
    periods = ['1min', '5min', '15min', '30min', '1h', '1D']
    return draw(st.sampled_from(periods))


@st.composite
def custom_period_strategy(draw):
    """
    Generate custom aggregation periods (non-standard).
    
    Returns:
        str: A custom pandas resample period string like '3min', '7min'
    """
    minutes = draw(st.integers(min_value=2, max_value=20))
    return f'{minutes}min'


@st.composite
def fill_method_strategy(draw):
    """
    Generate fill method options.
    
    Returns:
        str: Either 'ffill' or 'nan'
    """
    return draw(st.sampled_from(['ffill', 'nan']))


# =============================================================================
# Hypothesis Strategies for PCMCI Testing
# =============================================================================


@st.composite
def pcmci_result_matrices_strategy(
    draw,
    n_vars: int = 3,
    max_lag: int = 5,
    significance_level: float = 0.05,
    min_significant_edges: int = 1,
    max_significant_edges: int = 10,
):
    """
    Generate mock PCMCI result matrices (val_matrix and p_matrix).
    
    This strategy generates matrices that simulate PCMCI output,
    with controlled numbers of significant edges.
    
    Args:
        draw: Hypothesis draw function
        n_vars: Number of variables
        max_lag: Maximum lag
        significance_level: Threshold for significance
        min_significant_edges: Minimum number of significant edges
        max_significant_edges: Maximum number of significant edges
        
    Returns:
        Dict with 'val_matrix', 'p_matrix', 'n_vars', 'max_lag', 'expected_edges'
    """
    # Create matrices with shape (max_lag+1, n_vars, n_vars)
    shape = (max_lag + 1, n_vars, n_vars)
    
    # Initialize with non-significant p-values (> significance_level)
    p_matrix = np.ones(shape) * 0.5  # All non-significant initially
    val_matrix = np.zeros(shape)
    
    # Determine number of significant edges to create
    n_significant = draw(st.integers(
        min_value=min_significant_edges,
        max_value=min(max_significant_edges, max_lag * n_vars * n_vars)
    ))
    
    # Track expected edges
    expected_edges = []
    
    # Generate significant edges
    for _ in range(n_significant):
        lag = draw(st.integers(min_value=1, max_value=max_lag))
        i = draw(st.integers(min_value=0, max_value=n_vars - 1))
        j = draw(st.integers(min_value=0, max_value=n_vars - 1))
        
        # Skip if already significant at this position
        if p_matrix[lag, i, j] < significance_level:
            continue
        
        # Generate significant p-value and strength
        p_value = draw(st.floats(min_value=0.001, max_value=significance_level - 0.001))
        strength = draw(st.floats(min_value=-0.9, max_value=0.9, allow_nan=False))
        
        p_matrix[lag, i, j] = p_value
        val_matrix[lag, i, j] = strength
        
        expected_edges.append({
            'lag': lag,
            'cause_idx': i,
            'effect_idx': j,
            'p_value': p_value,
            'strength': strength,
        })
    
    return {
        'val_matrix': val_matrix,
        'p_matrix': p_matrix,
        'n_vars': n_vars,
        'max_lag': max_lag,
        'expected_edges': expected_edges,
        'significance_level': significance_level,
    }


@st.composite
def causal_time_series_strategy(
    draw,
    min_rows: int = 100,
    max_rows: int = 300,
    n_vars: int = 3,
):
    """
    Generate time series data suitable for PCMCI analysis.
    
    Creates correlated time series that may have causal relationships.
    
    Args:
        draw: Hypothesis draw function
        min_rows: Minimum number of rows
        max_rows: Maximum number of rows
        n_vars: Number of variables
        
    Returns:
        pd.DataFrame: Time series data with potential causal relationships
    """
    n_rows = draw(st.integers(min_value=min_rows, max_value=max_rows))
    
    data = {}
    
    # Generate first variable as random walk
    noise_scale = draw(st.floats(min_value=0.5, max_value=2.0))
    var0 = [0.0]
    for _ in range(n_rows - 1):
        var0.append(var0[-1] * 0.9 + np.random.normal(0, noise_scale))
    data['var_0'] = var0
    
    # Generate subsequent variables with potential causal relationships
    for i in range(1, n_vars):
        lag = draw(st.integers(min_value=1, max_value=5))
        influence_strength = draw(st.floats(min_value=0.1, max_value=0.5))
        noise_scale = draw(st.floats(min_value=0.3, max_value=1.0))
        
        var_i = [0.0] * lag
        for t in range(lag, n_rows):
            # Influenced by previous variable with lag
            influence = influence_strength * data[f'var_{i-1}'][t - lag]
            noise = np.random.normal(0, noise_scale)
            var_i.append(var_i[-1] * 0.5 + influence + noise)
        
        data[f'var_{i}'] = var_i
    
    return pd.DataFrame(data)


@st.composite
def window_sizes_strategy(
    draw,
    min_window: int = 30,
    max_window: int = 100,
    min_count: int = 1,
    max_count: int = 3,
):
    """
    Generate list of window sizes for rolling PCMCI analysis.
    
    Args:
        draw: Hypothesis draw function
        min_window: Minimum window size
        max_window: Maximum window size
        min_count: Minimum number of window sizes
        max_count: Maximum number of window sizes
        
    Returns:
        List[int]: List of window sizes
    """
    n_windows = draw(st.integers(min_value=min_count, max_value=max_count))
    
    windows = []
    for _ in range(n_windows):
        window = draw(st.integers(min_value=min_window, max_value=max_window))
        if window not in windows:
            windows.append(window)
    
    return sorted(windows)


# =============================================================================
# Hypothesis Strategies for Stability Testing
# =============================================================================


@st.composite
def causal_edge_strategy(
    draw,
    var_names: list = None,
    max_lag: int = 5,
):
    """
    Generate a random CausalEdge.
    
    Args:
        draw: Hypothesis draw function
        var_names: List of variable names to use
        max_lag: Maximum lag value
        
    Returns:
        CausalEdge: A random causal edge
    """
    from vbt_backtest.causal import CausalEdge
    
    if var_names is None:
        var_names = ['var_0', 'var_1', 'var_2', 'var_3']
    
    cause = draw(st.sampled_from(var_names))
    effect = draw(st.sampled_from(var_names))
    lag = draw(st.integers(min_value=1, max_value=max_lag))
    strength = draw(st.floats(min_value=-0.9, max_value=0.9, allow_nan=False))
    p_value = draw(st.floats(min_value=0.001, max_value=0.049, allow_nan=False))
    window_id = draw(st.integers(min_value=0, max_value=100))
    
    return CausalEdge(
        cause=cause,
        effect=effect,
        lag=lag,
        strength=strength,
        p_value=p_value,
        window_id=window_id,
    )


@st.composite
def window_result_strategy(
    draw,
    var_names: list = None,
    max_lag: int = 5,
    min_edges: int = 0,
    max_edges: int = 5,
):
    """
    Generate a random WindowResult.
    
    Args:
        draw: Hypothesis draw function
        var_names: List of variable names
        max_lag: Maximum lag value
        min_edges: Minimum number of edges
        max_edges: Maximum number of edges
        
    Returns:
        WindowResult: A random window result
    """
    from vbt_backtest.causal import WindowResult, CausalEdge
    
    if var_names is None:
        var_names = ['var_0', 'var_1', 'var_2', 'var_3']
    
    n_vars = len(var_names)
    window_id = draw(st.integers(min_value=0, max_value=100))
    start_idx = draw(st.integers(min_value=0, max_value=1000))
    window_size = draw(st.integers(min_value=30, max_value=100))
    end_idx = start_idx + window_size
    
    # Generate edges
    n_edges = draw(st.integers(min_value=min_edges, max_value=max_edges))
    edges = []
    for _ in range(n_edges):
        cause = draw(st.sampled_from(var_names))
        effect = draw(st.sampled_from(var_names))
        lag = draw(st.integers(min_value=1, max_value=max_lag))
        strength = draw(st.floats(min_value=-0.9, max_value=0.9, allow_nan=False))
        p_value = draw(st.floats(min_value=0.001, max_value=0.049, allow_nan=False))
        
        edges.append(CausalEdge(
            cause=cause,
            effect=effect,
            lag=lag,
            strength=strength,
            p_value=p_value,
            window_id=window_id,
        ))
    
    # Generate matrices
    shape = (max_lag + 1, n_vars, n_vars)
    val_matrix = np.random.randn(*shape) * 0.3
    p_matrix = np.ones(shape) * 0.5
    
    return WindowResult(
        window_id=window_id,
        start_idx=start_idx,
        end_idx=end_idx,
        edges=edges,
        val_matrix=val_matrix,
        p_matrix=p_matrix,
    )


@st.composite
def window_results_dict_strategy(
    draw,
    var_names: list = None,
    max_lag: int = 5,
    min_window_sizes: int = 1,
    max_window_sizes: int = 3,
    min_windows_per_size: int = 3,
    max_windows_per_size: int = 10,
    min_edges_per_window: int = 0,
    max_edges_per_window: int = 5,
):
    """
    Generate a dictionary of window results for stability testing.
    
    Args:
        draw: Hypothesis draw function
        var_names: List of variable names
        max_lag: Maximum lag value
        min_window_sizes: Minimum number of window sizes
        max_window_sizes: Maximum number of window sizes
        min_windows_per_size: Minimum windows per size
        max_windows_per_size: Maximum windows per size
        min_edges_per_window: Minimum edges per window
        max_edges_per_window: Maximum edges per window
        
    Returns:
        Dict[int, List[WindowResult]]: Window size -> window results mapping
    """
    from vbt_backtest.causal import WindowResult, CausalEdge
    
    if var_names is None:
        var_names = ['var_0', 'var_1', 'var_2', 'var_3']
    
    n_vars = len(var_names)
    n_window_sizes = draw(st.integers(min_value=min_window_sizes, max_value=max_window_sizes))
    
    results = {}
    for _ in range(n_window_sizes):
        window_size = draw(st.integers(min_value=30, max_value=100))
        if window_size in results:
            continue
            
        n_windows = draw(st.integers(min_value=min_windows_per_size, max_value=max_windows_per_size))
        window_results = []
        
        for window_id in range(n_windows):
            start_idx = window_id * 10
            end_idx = start_idx + window_size
            
            # Generate edges
            n_edges = draw(st.integers(min_value=min_edges_per_window, max_value=max_edges_per_window))
            edges = []
            for _ in range(n_edges):
                cause = draw(st.sampled_from(var_names))
                effect = draw(st.sampled_from(var_names))
                lag = draw(st.integers(min_value=1, max_value=max_lag))
                strength = draw(st.floats(min_value=-0.9, max_value=0.9, allow_nan=False))
                p_value = draw(st.floats(min_value=0.001, max_value=0.049, allow_nan=False))
                
                edges.append(CausalEdge(
                    cause=cause,
                    effect=effect,
                    lag=lag,
                    strength=strength,
                    p_value=p_value,
                    window_id=window_id,
                ))
            
            # Generate matrices
            shape = (max_lag + 1, n_vars, n_vars)
            val_matrix = np.random.randn(*shape) * 0.3
            p_matrix = np.ones(shape) * 0.5
            
            window_results.append(WindowResult(
                window_id=window_id,
                start_idx=start_idx,
                end_idx=end_idx,
                edges=edges,
                val_matrix=val_matrix,
                p_matrix=p_matrix,
            ))
        
        results[window_size] = window_results
    
    return results


@st.composite
def stable_edge_scenario_strategy(
    draw,
    var_names: list = None,
    max_lag: int = 5,
    n_windows: int = 10,
    frequency_threshold: float = 0.8,
):
    """
    Generate a scenario with controlled stable and unstable edges.
    
    This strategy creates window results where some edges appear frequently
    (above threshold) and others appear infrequently (below threshold).
    
    Args:
        draw: Hypothesis draw function
        var_names: List of variable names
        max_lag: Maximum lag value
        n_windows: Number of windows to generate
        frequency_threshold: Threshold for stability
        
    Returns:
        Dict with 'window_results', 'expected_stable_edges', 'expected_unstable_edges'
    """
    from vbt_backtest.causal import WindowResult, CausalEdge
    
    if var_names is None:
        var_names = ['var_0', 'var_1', 'var_2']
    
    n_vars = len(var_names)
    
    # Define stable edges (will appear in >= threshold * n_windows)
    n_stable = draw(st.integers(min_value=1, max_value=3))
    stable_edge_defs = []
    for _ in range(n_stable):
        cause = draw(st.sampled_from(var_names))
        effect = draw(st.sampled_from(var_names))
        lag = draw(st.integers(min_value=1, max_value=max_lag))
        stable_edge_defs.append((cause, effect, lag))
    stable_edge_defs = list(set(stable_edge_defs))  # Remove duplicates
    
    # Define unstable edges (will appear in < threshold * n_windows)
    n_unstable = draw(st.integers(min_value=0, max_value=2))
    unstable_edge_defs = []
    for _ in range(n_unstable):
        cause = draw(st.sampled_from(var_names))
        effect = draw(st.sampled_from(var_names))
        lag = draw(st.integers(min_value=1, max_value=max_lag))
        edge_def = (cause, effect, lag)
        if edge_def not in stable_edge_defs:
            unstable_edge_defs.append(edge_def)
    unstable_edge_defs = list(set(unstable_edge_defs))
    
    # Calculate appearance counts
    min_stable_appearances = int(np.ceil(frequency_threshold * n_windows))
    max_unstable_appearances = int(np.floor(frequency_threshold * n_windows)) - 1
    max_unstable_appearances = max(0, max_unstable_appearances)
    
    # Generate window results
    window_results = {50: []}  # Use window size 50
    
    for window_id in range(n_windows):
        edges = []
        
        # Add stable edges (appear in most windows)
        for cause, effect, lag in stable_edge_defs:
            # Stable edges appear in at least min_stable_appearances windows
            if window_id < min_stable_appearances or draw(st.booleans()):
                strength = draw(st.floats(min_value=-0.9, max_value=0.9, allow_nan=False))
                p_value = draw(st.floats(min_value=0.001, max_value=0.049, allow_nan=False))
                edges.append(CausalEdge(
                    cause=cause,
                    effect=effect,
                    lag=lag,
                    strength=strength,
                    p_value=p_value,
                    window_id=window_id,
                ))
        
        # Add unstable edges (appear in few windows)
        for cause, effect, lag in unstable_edge_defs:
            # Unstable edges appear in at most max_unstable_appearances windows
            if max_unstable_appearances > 0 and window_id < max_unstable_appearances and draw(st.booleans()):
                strength = draw(st.floats(min_value=-0.9, max_value=0.9, allow_nan=False))
                p_value = draw(st.floats(min_value=0.001, max_value=0.049, allow_nan=False))
                edges.append(CausalEdge(
                    cause=cause,
                    effect=effect,
                    lag=lag,
                    strength=strength,
                    p_value=p_value,
                    window_id=window_id,
                ))
        
        shape = (max_lag + 1, n_vars, n_vars)
        window_results[50].append(WindowResult(
            window_id=window_id,
            start_idx=window_id * 10,
            end_idx=window_id * 10 + 50,
            edges=edges,
            val_matrix=np.random.randn(*shape) * 0.3,
            p_matrix=np.ones(shape) * 0.5,
        ))
    
    return {
        'window_results': window_results,
        'n_windows': n_windows,
        'frequency_threshold': frequency_threshold,
        'stable_edge_defs': stable_edge_defs,
        'unstable_edge_defs': unstable_edge_defs,
    }
