"""测试参数网格模块"""
import pytest
from vbt_backtest import ParameterGrid


class TestParameterGrid:
    """ParameterGrid 单元测试"""

    def test_single_param(self):
        """测试单参数网格"""
        grid = ParameterGrid({"fast_period": [5, 10, 15]})
        assert len(grid) == 3
        assert grid.estimate_combinations() == 3
        
        combinations = list(grid)
        assert len(combinations) == 3
        assert {"fast_period": 5} in combinations
        assert {"fast_period": 10} in combinations
        assert {"fast_period": 15} in combinations

    def test_multi_param(self):
        """测试多参数网格"""
        grid = ParameterGrid({
            "fast_period": [5, 10],
            "slow_period": [20, 30, 40],
        })
        assert len(grid) == 6  # 2 * 3
        assert grid.estimate_combinations() == 6
        
        combinations = list(grid)
        assert len(combinations) == 6
        # 验证所有组合都存在
        assert {"fast_period": 5, "slow_period": 20} in combinations
        assert {"fast_period": 10, "slow_period": 40} in combinations

    def test_integer_params(self):
        """测试整数类型参数"""
        grid = ParameterGrid({"period": [1, 2, 3, 4, 5]})
        assert len(grid) == 5
        for combo in grid:
            assert isinstance(combo["period"], int)

    def test_float_params(self):
        """测试浮点数类型参数"""
        grid = ParameterGrid({"threshold": [0.01, 0.02, 0.03]})
        assert len(grid) == 3
        for combo in grid:
            assert isinstance(combo["threshold"], float)

    def test_mixed_type_params(self):
        """测试混合类型参数"""
        grid = ParameterGrid({
            "period": [5, 10],
            "threshold": [0.01, 0.02],
            "mode": ["fast", "slow"],
        })
        assert len(grid) == 8  # 2 * 2 * 2
        
        combinations = list(grid)
        # 验证类型保持
        for combo in combinations:
            assert isinstance(combo["period"], int)
            assert isinstance(combo["threshold"], float)
            assert isinstance(combo["mode"], str)

    def test_empty_grid(self):
        """测试空参数网格"""
        grid = ParameterGrid({})
        assert len(grid) == 0
        assert grid.estimate_combinations() == 0
        assert list(grid) == []

    def test_empty_values_raises_error(self):
        """测试空值列表抛出错误"""
        with pytest.raises(ValueError, match="values cannot be empty"):
            ParameterGrid({"period": []})

    def test_invalid_params_type(self):
        """测试无效参数类型"""
        with pytest.raises(ValueError, match="must be a list or tuple"):
            ParameterGrid({"period": 5})  # 应该是列表

    def test_get_param_names(self):
        """测试获取参数名称"""
        grid = ParameterGrid({
            "fast": [5, 10],
            "slow": [20, 30],
        })
        names = grid.get_param_names()
        assert "fast" in names
        assert "slow" in names
        assert len(names) == 2

    def test_get_param_values(self):
        """测试获取参数值"""
        grid = ParameterGrid({"period": [5, 10, 15]})
        values = grid.get_param_values("period")
        assert values == [5, 10, 15]

    def test_get_param_values_not_found(self):
        """测试获取不存在的参数"""
        grid = ParameterGrid({"period": [5, 10]})
        with pytest.raises(KeyError, match="not found"):
            grid.get_param_values("nonexistent")

    def test_iteration_uniqueness(self):
        """测试迭代生成唯一组合"""
        grid = ParameterGrid({
            "a": [1, 2, 3],
            "b": [10, 20],
        })
        combinations = list(grid)
        # 转换为元组集合检查唯一性
        combo_tuples = [tuple(sorted(c.items())) for c in combinations]
        assert len(combo_tuples) == len(set(combo_tuples))

    def test_tuple_values(self):
        """测试元组类型的参数值"""
        grid = ParameterGrid({"period": (5, 10, 15)})
        assert len(grid) == 3
        combinations = list(grid)
        assert len(combinations) == 3
