"""
Tick Data Aggregator

Tick数据聚合器，将半秒Tick数据聚合为不同周期的K线数据。
支持OHLCV、持仓量、成交额计算，以及多种缺失值处理方式。

Requirements:
- 1.1: 支持聚合为1min、5min、15min、30min、1hour、daily等周期
- 1.2: 计算OHLCV（开盘价、最高价、最低价、收盘价、成交量）
- 1.3: 计算持仓量（open_interest）的周期末值
- 1.4: 计算成交额（turnover）的周期累计值
- 1.5: 支持自定义聚合周期（如3min、7min等非标准周期）
- 1.6: 缺失值处理：前值填充或标记为NaN
"""

from __future__ import annotations

from typing import Optional, List, Dict
import pandas as pd
import numpy as np

from .models import (
    TickAggregatorConfig,
    AggregatedData,
)


class TickAggregator:
    """
    Tick数据聚合器
    
    将半秒Tick数据聚合为不同周期的K线数据，支持OHLCV、持仓量、成交额计算。
    
    Features:
        - 支持标准周期（1min, 5min, 15min, 30min, 1H, 1D）
        - 支持自定义周期（如3min, 7min等）
        - OHLCV计算：open=first, high=max, low=min, close=last, volume=sum
        - 持仓量：取周期末值（last）
        - 成交额：周期累计值（sum）
        - 缺失值处理：前值填充（ffill）或NaN标记
    
    Usage:
        aggregator = TickAggregator()
        result = aggregator.aggregate(tick_data, period='5min')
        
        # 多周期聚合
        results = aggregator.aggregate_multi_period(
            tick_data, 
            periods=['1min', '5min', '15min']
        )
    """
    
    def __init__(self, config: Optional[TickAggregatorConfig] = None):
        """
        初始化聚合器
        
        Args:
            config: 聚合配置，如果为None则使用默认配置
        """
        self.config = config or TickAggregatorConfig()
    
    def aggregate(
        self,
        tick_data: pd.DataFrame,
        period: Optional[str] = None,
    ) -> AggregatedData:
        """
        聚合Tick数据为K线
        
        将半秒Tick数据聚合为指定周期的K线数据，计算OHLCV以及
        可选的持仓量和成交额。
        
        Args:
            tick_data: Tick数据DataFrame，需包含以下列：
                - datetime: 时间戳（或作为索引）
                - price: 价格
                - volume: 成交量
                - open_interest: 持仓量（可选）
                - turnover: 成交额（可选）
            period: 聚合周期，覆盖配置中的周期。
                支持pandas resample格式，如：
                - '1min', '5min', '15min', '30min' (分钟)
                - '1H' (小时)
                - '1D' (日)
                - '3min', '7min' (自定义周期)
            
        Returns:
            AggregatedData: 聚合后的K线数据，包含：
                - datetime: 时间索引
                - open, high, low, close: OHLC价格
                - volume: 成交量
                - open_interest: 持仓量（如果配置启用且数据存在）
                - turnover: 成交额（如果配置启用且数据存在）
        
        Raises:
            ValueError: 如果tick_data缺少必需的列（price, volume）
        """
        period = period or self.config.period
        
        # 验证必需列
        df = self._prepare_dataframe(tick_data)
        
        # OHLCV聚合
        ohlcv = self._aggregate_ohlcv(df, period)
        volume = self._aggregate_volume(df, period)
        
        # 持仓量（取周期末值）
        open_interest = self._aggregate_open_interest(df, period)
        
        # 成交额（周期累计）
        turnover = self._aggregate_turnover(df, period)
        
        # 缺失值处理
        ohlcv, volume, open_interest, turnover = self._handle_missing_values(
            ohlcv, volume, open_interest, turnover
        )
        
        return AggregatedData(
            datetime=ohlcv.index,
            open=ohlcv['open'],
            high=ohlcv['high'],
            low=ohlcv['low'],
            close=ohlcv['close'],
            volume=volume,
            open_interest=open_interest,
            turnover=turnover,
        )
    
    def aggregate_multi_period(
        self,
        tick_data: pd.DataFrame,
        periods: List[str],
    ) -> Dict[str, AggregatedData]:
        """
        聚合为多个周期的K线
        
        对同一份Tick数据进行多周期聚合，返回各周期的K线数据。
        
        Args:
            tick_data: Tick数据DataFrame
            periods: 周期列表，如 ["1min", "5min", "15min"]
            
        Returns:
            Dict[str, AggregatedData]: 周期 -> AggregatedData 的映射
            
        Example:
            results = aggregator.aggregate_multi_period(
                tick_data,
                periods=['1min', '5min', '15min', '1H']
            )
            for period, data in results.items():
                print(f"{period}: {len(data.close)} bars")
        """
        return {period: self.aggregate(tick_data, period) for period in periods}
    
    def _prepare_dataframe(self, tick_data: pd.DataFrame) -> pd.DataFrame:
        """
        准备DataFrame，设置时间索引并验证必需列
        
        Args:
            tick_data: 原始Tick数据
            
        Returns:
            pd.DataFrame: 处理后的DataFrame，以datetime为索引
            
        Raises:
            ValueError: 如果缺少必需列
        """
        df = tick_data.copy()
        
        # 设置时间索引
        if 'datetime' in df.columns:
            df = df.set_index('datetime')
        
        # 确保索引是DatetimeIndex
        if not isinstance(df.index, pd.DatetimeIndex):
            df.index = pd.to_datetime(df.index)
        
        # 验证必需列
        required_cols = ['price', 'volume']
        missing_cols = [col for col in required_cols if col not in df.columns]
        if missing_cols:
            raise ValueError(f"Tick数据缺少必需列: {missing_cols}")
        
        return df
    
    def _aggregate_ohlcv(self, df: pd.DataFrame, period: str) -> pd.DataFrame:
        """
        聚合OHLC价格数据
        
        Args:
            df: 带时间索引的DataFrame
            period: 聚合周期
            
        Returns:
            pd.DataFrame: 包含open, high, low, close列的DataFrame
        """
        # 使用agg方法进行聚合
        ohlc = df['price'].resample(period).agg(
            open='first',
            high='max',
            low='min',
            close='last',
        )
        return ohlc
    
    def _aggregate_volume(self, df: pd.DataFrame, period: str) -> pd.Series:
        """
        聚合成交量（周期累计）
        
        Args:
            df: 带时间索引的DataFrame
            period: 聚合周期
            
        Returns:
            pd.Series: 聚合后的成交量序列
        """
        return df['volume'].resample(period).sum()
    
    def _aggregate_open_interest(
        self, 
        df: pd.DataFrame, 
        period: str
    ) -> Optional[pd.Series]:
        """
        聚合持仓量（取周期末值）
        
        Args:
            df: 带时间索引的DataFrame
            period: 聚合周期
            
        Returns:
            Optional[pd.Series]: 聚合后的持仓量序列，如果不包含或未启用则返回None
        """
        if not self.config.include_open_interest:
            return None
        if 'open_interest' not in df.columns:
            return None
        return df['open_interest'].resample(period).last()
    
    def _aggregate_turnover(
        self, 
        df: pd.DataFrame, 
        period: str
    ) -> Optional[pd.Series]:
        """
        聚合成交额（周期累计）
        
        Args:
            df: 带时间索引的DataFrame
            period: 聚合周期
            
        Returns:
            Optional[pd.Series]: 聚合后的成交额序列，如果不包含或未启用则返回None
        """
        if not self.config.include_turnover:
            return None
        if 'turnover' not in df.columns:
            return None
        return df['turnover'].resample(period).sum()
    
    def _handle_missing_values(
        self,
        ohlcv: pd.DataFrame,
        volume: pd.Series,
        open_interest: Optional[pd.Series],
        turnover: Optional[pd.Series],
    ) -> tuple:
        """
        处理缺失值
        
        根据配置的fill_method处理聚合后的缺失值：
        - 'ffill': 使用前值填充（价格），成交量填0
        - 'nan': 保留NaN值
        
        Args:
            ohlcv: OHLC价格DataFrame
            volume: 成交量Series
            open_interest: 持仓量Series（可选）
            turnover: 成交额Series（可选）
            
        Returns:
            tuple: 处理后的(ohlcv, volume, open_interest, turnover)
        """
        if self.config.fill_method == "ffill":
            # 价格使用前值填充
            ohlcv = ohlcv.ffill()
            # 成交量填0（无交易时成交量为0）
            volume = volume.fillna(0)
            # 持仓量使用前值填充（持仓量是累计值）
            if open_interest is not None:
                open_interest = open_interest.ffill()
            # 成交额填0（无交易时成交额为0）
            if turnover is not None:
                turnover = turnover.fillna(0)
        # 如果fill_method == "nan"，保留NaN值，不做处理
        
        return ohlcv, volume, open_interest, turnover
