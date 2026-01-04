"""
Integration module for the Factor Management System.

提供与现有VectorBT回测框架的集成功能，包括装饰器和钩子机制。
"""

from __future__ import annotations

from .hooks import record_backtest

__all__ = [
    "record_backtest",
]
