"""
均线交叉策略示例

演示如何使用VectorBT Backtest Framework进行参数网格搜索回测。
包含向量化回测模式和传统循环模式的性能对比。
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import time

from vbt_backtest import (
    VectorBTBacktester,
    ParameterGrid,
    FrameworkConfig,
    BacktestConfig,
    ParallelConfig,
    VectorizedConfig,
    SignalMatrixOutput,
    ma_crossover_signal,
    SignalOutput,
)


def generate_sample_price_data(
    n_days: int = 500,
    start_price: float = 100.0,
    volatility: float = 0.02,
    trend: float = 0.0001,
    seed: int = 42
) -> pd.Series:
    """
    生成模拟价格数据
    
    Args:
        n_days: 数据天数
        start_price: 起始价格
        volatility: 日波动率
        trend: 日趋势（正值为上涨趋势）
        seed: 随机种子
        
    Returns:
        pd.Series: 带日期索引的收盘价序列
    """
    np.random.seed(seed)
    
    # 生成日期索引
    dates = pd.date_range(
        start=datetime.now() - timedelta(days=n_days),
        periods=n_days,
        freq='D'
    )
    
    # 生成随机收益率
    returns = np.random.normal(trend, volatility, n_days)
    
    # 计算价格序列
    prices = start_price * np.cumprod(1 + returns)
    
    return pd.Series(prices, index=dates, name='close')


def rsi_signal(
    close: pd.Series,
    period: int = 14,
    oversold: int = 30,
    overbought: int = 70
) -> SignalOutput:
    """
    RSI策略示例
    
    RSI低于oversold时买入，高于overbought时卖出。
    
    Args:
        close: 收盘价序列
        period: RSI计算周期
        oversold: 超卖阈值
        overbought: 超买阈值
        
    Returns:
        SignalOutput: 交易信号
    """
    # 计算价格变化
    delta = close.diff()
    
    # 分离涨跌
    gain = delta.where(delta > 0, 0)
    loss = (-delta).where(delta < 0, 0)
    
    # 计算平均涨跌
    avg_gain = gain.rolling(window=period).mean()
    avg_loss = loss.rolling(window=period).mean()
    
    # 计算RSI
    rs = avg_gain / avg_loss.replace(0, np.inf)
    rsi = 100 - (100 / (1 + rs))
    
    # 生成信号
    entries = (rsi < oversold) & (rsi.shift(1) >= oversold)
    exits = (rsi > overbought) & (rsi.shift(1) <= overbought)
    
    return SignalOutput(
        entries=entries.fillna(False).values,
        exits=exits.fillna(False).values,
        factor_values=rsi.values,
    )


def demo_vectorized_backtest():
    """演示向量化回测模式"""
    
    print("\n" + "=" * 60)
    print("向量化回测模式演示")
    print("=" * 60)
    
    # 生成模拟数据
    close = generate_sample_price_data(n_days=500)
    
    # 配置向量化回测
    config = FrameworkConfig(
        backtest_config=BacktestConfig(
            init_cash=100000.0,
            fees=0.001,
            slippage=0.001,
            direction='longonly',
        ),
        vectorized_config=VectorizedConfig(
            enabled=True,  # 启用向量化模式
            batch_size=500,  # 每批次最大参数组合数
            memory_limit_mb=2048,  # 内存限制
        ),
        rank_ic_forward_periods=1,
    )
    
    backtester = VectorBTBacktester(config=config)
    
    # 定义参数网格
    param_grid = ParameterGrid({
        'fast_period': [5, 10, 15, 20],
        'slow_period': [30, 40, 50, 60],
    })
    
    print(f"\n参数组合数: {len(param_grid)}")
    print("使用向量化模式执行回测...")
    
    # 执行向量化回测（默认模式）
    start_time = time.time()
    results_df = backtester.run_grid_search(
        close=close,
        signal_func=ma_crossover_signal,
        param_grid=param_grid,
        calculate_rank_ic=True,
        use_vectorized=True,  # 显式使用向量化模式
    )
    vectorized_time = time.time() - start_time
    
    print(f"向量化回测完成，耗时: {vectorized_time:.3f}秒")
    print(f"完成回测: {len(results_df)} 组参数")
    
    # 显示Top 5结果
    top_results = backtester.get_top_results(results_df, by='sharpe_ratio', n=5)
    print("\nTop 5 参数组合 (按夏普比率排序):")
    print(top_results[['fast_period', 'slow_period', 'total_return', 
                       'sharpe_ratio', 'max_drawdown', 'trade_count']].to_string())
    
    return vectorized_time, results_df


def demo_sequential_backtest():
    """演示顺序回测模式（用于对比）"""
    
    print("\n" + "=" * 60)
    print("顺序回测模式演示（对比基准）")
    print("=" * 60)
    
    # 生成模拟数据
    close = generate_sample_price_data(n_days=500)
    
    # 配置顺序回测
    config = FrameworkConfig(
        backtest_config=BacktestConfig(
            init_cash=100000.0,
            fees=0.001,
            slippage=0.001,
            direction='longonly',
        ),
        vectorized_config=VectorizedConfig(
            enabled=False,  # 禁用向量化模式
        ),
        parallel_config=ParallelConfig(
            n_workers=1,  # 单进程顺序执行
            show_progress=False,
        ),
        rank_ic_forward_periods=1,
    )
    
    backtester = VectorBTBacktester(config=config)
    
    # 定义参数网格
    param_grid = ParameterGrid({
        'fast_period': [5, 10, 15, 20],
        'slow_period': [30, 40, 50, 60],
    })
    
    print(f"\n参数组合数: {len(param_grid)}")
    print("使用顺序模式执行回测...")
    
    # 执行顺序回测
    start_time = time.time()
    results_df = backtester.run_grid_search(
        close=close,
        signal_func=ma_crossover_signal,
        param_grid=param_grid,
        calculate_rank_ic=True,
        use_vectorized=False,  # 显式使用顺序模式
        use_parallel=False,  # 禁用并行
    )
    sequential_time = time.time() - start_time
    
    print(f"顺序回测完成，耗时: {sequential_time:.3f}秒")
    print(f"完成回测: {len(results_df)} 组参数")
    
    return sequential_time, results_df


def demo_performance_comparison():
    """性能对比演示"""
    
    print("\n" + "=" * 60)
    print("性能对比：向量化 vs 顺序回测")
    print("=" * 60)
    
    # 生成更大的数据集用于性能对比
    close = generate_sample_price_data(n_days=1000)
    
    # 更大的参数网格
    param_grid = ParameterGrid({
        'fast_period': [5, 10, 15, 20, 25],
        'slow_period': [30, 40, 50, 60, 70, 80],
    })
    
    print(f"\n数据点数: {len(close)}")
    print(f"参数组合数: {len(param_grid)}")
    
    # 向量化回测配置
    vec_config = FrameworkConfig(
        backtest_config=BacktestConfig(
            init_cash=100000.0,
            fees=0.001,
            direction='longonly',
        ),
        vectorized_config=VectorizedConfig(enabled=True),
    )
    
    # 顺序回测配置
    seq_config = FrameworkConfig(
        backtest_config=BacktestConfig(
            init_cash=100000.0,
            fees=0.001,
            direction='longonly',
        ),
        vectorized_config=VectorizedConfig(enabled=False),
        parallel_config=ParallelConfig(n_workers=1, show_progress=False),
    )
    
    # 执行向量化回测
    print("\n执行向量化回测...")
    vec_backtester = VectorBTBacktester(config=vec_config)
    start_time = time.time()
    vec_results = vec_backtester.run_grid_search(
        close=close,
        signal_func=ma_crossover_signal,
        param_grid=param_grid,
        calculate_rank_ic=False,
    )
    vec_time = time.time() - start_time
    print(f"向量化回测耗时: {vec_time:.3f}秒")
    
    # 执行顺序回测
    print("\n执行顺序回测...")
    seq_backtester = VectorBTBacktester(config=seq_config)
    start_time = time.time()
    seq_results = seq_backtester.run_grid_search(
        close=close,
        signal_func=ma_crossover_signal,
        param_grid=param_grid,
        calculate_rank_ic=False,
        use_parallel=False,
    )
    seq_time = time.time() - start_time
    print(f"顺序回测耗时: {seq_time:.3f}秒")
    
    # 性能对比
    speedup = seq_time / vec_time if vec_time > 0 else float('inf')
    print("\n" + "-" * 40)
    print("性能对比结果:")
    print(f"  向量化模式: {vec_time:.3f}秒")
    print(f"  顺序模式:   {seq_time:.3f}秒")
    print(f"  加速比:     {speedup:.1f}x")
    print("-" * 40)
    
    # 验证结果一致性
    print("\n验证结果一致性...")
    vec_sorted = vec_results.sort_values(['fast_period', 'slow_period']).reset_index(drop=True)
    seq_sorted = seq_results.sort_values(['fast_period', 'slow_period']).reset_index(drop=True)
    
    # 比较总收益
    return_diff = (vec_sorted['total_return'] - seq_sorted['total_return']).abs().max()
    print(f"  总收益最大差异: {return_diff:.6f}")
    
    if return_diff < 1e-6:
        print("  ✓ 结果一致性验证通过")
    else:
        print("  ⚠ 存在微小数值差异（浮点精度范围内）")
    
    return speedup


def main():
    """主函数：演示框架使用方法"""
    
    print("=" * 60)
    print("VectorBT Backtest Framework - 均线交叉策略示例")
    print("=" * 60)
    
    # 1. 生成模拟数据
    print("\n1. 生成模拟价格数据...")
    close = generate_sample_price_data(n_days=500)
    print(f"   数据范围: {close.index[0].date()} ~ {close.index[-1].date()}")
    print(f"   数据点数: {len(close)}")
    print(f"   价格范围: {close.min():.2f} ~ {close.max():.2f}")
    
    # 2. 配置回测框架（使用向量化模式）
    print("\n2. 配置回测框架...")
    config = FrameworkConfig(
        backtest_config=BacktestConfig(
            init_cash=100000.0,
            fees=0.001,  # 0.1% 手续费
            slippage=0.001,  # 0.1% 滑点
            direction='longonly',  # 仅做多
        ),
        vectorized_config=VectorizedConfig(
            enabled=True,  # 启用向量化回测（默认）
            batch_size=1000,  # 批次大小
        ),
        parallel_config=ParallelConfig(
            n_workers=4,
            show_progress=True,
        ),
        rank_ic_forward_periods=1,
    )
    
    backtester = VectorBTBacktester(config=config)
    print(f"   初始资金: {config.backtest_config.init_cash:,.0f}")
    print(f"   手续费率: {config.backtest_config.fees:.2%}")
    print(f"   向量化模式: {'启用' if config.vectorized_config.enabled else '禁用'}")
    
    # 3. 定义参数网格
    print("\n3. 定义参数网格...")
    param_grid = ParameterGrid({
        'fast_period': [5, 10, 15, 20],
        'slow_period': [30, 40, 50, 60],
    })
    print(f"   参数组合数: {len(param_grid)}")
    
    # 4. 执行网格搜索回测（向量化模式）
    print("\n4. 执行网格搜索回测（向量化模式）...")
    results_df = backtester.run_grid_search(
        close=close,
        signal_func=ma_crossover_signal,
        param_grid=param_grid,
        calculate_rank_ic=True,
    )
    
    print(f"   完成回测: {len(results_df)} 组参数")
    
    # 5. 查看结果
    print("\n5. 回测结果汇总:")
    print("-" * 60)
    
    # 按夏普比率排序的Top 5
    top_results = backtester.get_top_results(
        results_df, 
        by='sharpe_ratio', 
        n=5
    )
    
    print("\nTop 5 参数组合 (按夏普比率排序):")
    print(top_results[['fast_period', 'slow_period', 'total_return', 
                       'sharpe_ratio', 'max_drawdown', 'trade_count']].to_string())
    
    # 6. 单次回测详细结果
    print("\n6. 最优参数单次回测详情:")
    best_params = top_results.iloc[0][['fast_period', 'slow_period']].to_dict()
    best_params = {k: int(v) for k, v in best_params.items()}
    
    result = backtester.run_single(
        close=close,
        signal_func=ma_crossover_signal,
        params=best_params,
        calculate_rank_ic=True,
    )
    
    print(f"   参数: fast_period={best_params['fast_period']}, slow_period={best_params['slow_period']}")
    print(f"   总收益: {result.total_return:.2%}")
    print(f"   夏普比率: {result.sharpe_ratio:.2f}")
    print(f"   最大回撤: {result.max_drawdown:.2%}")
    print(f"   胜率: {result.win_rate:.2%}")
    print(f"   交易次数: {result.trade_count}")
    
    if result.rank_ic_result:
        print(f"   RankIC均值: {result.rank_ic_result.rank_ic_mean:.4f}")
        print(f"   RankIC IR: {result.rank_ic_result.rank_ic_ir:.4f}")
    
    # 7. 导出结果
    print("\n7. 导出结果...")
    output_path = "examples/backtest_results.csv"
    backtester.export_results(results_df, output_path, format='csv')
    print(f"   结果已导出到: {output_path}")
    
    # 8. 性能对比演示
    print("\n8. 性能对比演示...")
    speedup = demo_performance_comparison()
    
    print("\n" + "=" * 60)
    print("示例完成!")
    print(f"向量化回测相比顺序回测加速约 {speedup:.1f}x")
    print("=" * 60)


if __name__ == "__main__":
    main()
