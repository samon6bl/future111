"""
Mouse Movement Module for Playwright Automation

实现人类化的鼠标移动，使用贝塞尔曲线生成轨迹，
添加随机微抖动和偏移，实现点击位置随机化。
"""

from __future__ import annotations

import asyncio
import math
import random
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, List, Optional, Tuple


@dataclass
class Point:
    """2D 坐标点"""
    x: float
    y: float


@dataclass
class MouseMoverConfig:
    """鼠标移动配置"""
    speed: float = 1.0  # 移动速度系数 (1.0 = 正常)
    jitter: int = 3  # 微抖动幅度（像素）
    click_jitter: int = 5  # 点击位置随机偏移（像素）
    min_steps: int = 10  # 最小移动步数
    max_steps: int = 50  # 最大移动步数
    step_delay_min: float = 0.005  # 每步最小延迟（秒）
    step_delay_max: float = 0.015  # 每步最大延迟（秒）


class IMouseMover(ABC):
    """鼠标移动接口（可扩展）"""
    
    @abstractmethod
    async def move_to(self, page: Any, x: int, y: int) -> List[Point]:
        """
        移动鼠标到指定坐标
        
        Args:
            page: Playwright page 对象
            x: 目标 X 坐标
            y: 目标 Y 坐标
            
        Returns:
            移动轨迹点列表
        """
        ...
    
    @abstractmethod
    async def move_to_element(
        self, 
        page: Any, 
        element: Any,
        click_offset: Optional[Tuple[int, int]] = None
    ) -> Tuple[List[Point], Point]:
        """
        移动鼠标到元素位置
        
        Args:
            page: Playwright page 对象
            element: Playwright element 对象
            click_offset: 可选的点击偏移 (x, y)
            
        Returns:
            (移动轨迹点列表, 最终点击位置)
        """
        ...
    
    @abstractmethod
    def generate_trajectory(
        self, 
        start: Point, 
        end: Point
    ) -> List[Point]:
        """
        生成从起点到终点的移动轨迹
        
        Args:
            start: 起点坐标
            end: 终点坐标
            
        Returns:
            轨迹点列表
        """
        ...
    
    @abstractmethod
    def randomize_click_position(
        self, 
        element_bounds: Tuple[float, float, float, float]
    ) -> Point:
        """
        在元素边界内随机化点击位置
        
        Args:
            element_bounds: (x, y, width, height)
            
        Returns:
            随机化后的点击位置
        """
        ...


class BezierMouseMover(IMouseMover):
    """
    贝塞尔曲线鼠标移动实现
    
    使用三次贝塞尔曲线生成人类化的鼠标移动轨迹，
    添加随机微抖动使轨迹更自然。
    """
    
    def __init__(self, config: Optional[MouseMoverConfig] = None):
        """
        初始化贝塞尔鼠标移动器
        
        Args:
            config: 鼠标移动配置
        """
        self.config = config or MouseMoverConfig()
        self._current_position: Point = Point(0, 0)

    def _bezier_point(
        self, 
        t: float, 
        p0: Point, 
        p1: Point, 
        p2: Point, 
        p3: Point
    ) -> Point:
        """
        计算三次贝塞尔曲线上的点
        
        B(t) = (1-t)³P0 + 3(1-t)²tP1 + 3(1-t)t²P2 + t³P3
        
        Args:
            t: 参数 [0, 1]
            p0, p1, p2, p3: 控制点
            
        Returns:
            曲线上的点
        """
        u = 1 - t
        tt = t * t
        uu = u * u
        uuu = uu * u
        ttt = tt * t
        
        x = uuu * p0.x + 3 * uu * t * p1.x + 3 * u * tt * p2.x + ttt * p3.x
        y = uuu * p0.y + 3 * uu * t * p1.y + 3 * u * tt * p2.y + ttt * p3.y
        
        return Point(x, y)
    
    def _generate_control_points(
        self, 
        start: Point, 
        end: Point
    ) -> Tuple[Point, Point]:
        """
        生成贝塞尔曲线的控制点
        
        控制点的位置决定了曲线的形状，通过随机化控制点
        使每次移动轨迹都略有不同。
        
        Args:
            start: 起点
            end: 终点
            
        Returns:
            (控制点1, 控制点2)
        """
        dx = end.x - start.x
        dy = end.y - start.y
        distance = math.sqrt(dx * dx + dy * dy)
        
        # 控制点偏移量与距离成正比
        offset_range = max(distance * 0.3, 20)
        
        # 第一个控制点：靠近起点，随机偏移
        cp1_x = start.x + dx * random.uniform(0.2, 0.4) + random.uniform(-offset_range, offset_range)
        cp1_y = start.y + dy * random.uniform(0.2, 0.4) + random.uniform(-offset_range, offset_range)

        # 第二个控制点：靠近终点，随机偏移
        cp2_x = start.x + dx * random.uniform(0.6, 0.8) + random.uniform(-offset_range, offset_range)
        cp2_y = start.y + dy * random.uniform(0.6, 0.8) + random.uniform(-offset_range, offset_range)
        
        return Point(cp1_x, cp1_y), Point(cp2_x, cp2_y)
    
    def _add_jitter(self, point: Point) -> Point:
        """
        添加随机微抖动
        
        Args:
            point: 原始点
            
        Returns:
            添加抖动后的点
        """
        jitter = self.config.jitter
        if jitter <= 0:
            return point
        
        jitter_x = random.uniform(-jitter, jitter)
        jitter_y = random.uniform(-jitter, jitter)
        
        return Point(point.x + jitter_x, point.y + jitter_y)
    
    def _calculate_steps(self, distance: float) -> int:
        """
        根据距离计算移动步数
        
        Args:
            distance: 移动距离
            
        Returns:
            步数
        """
        # 基础步数与距离成正比
        base_steps = int(distance / 10)
        
        # 应用速度系数
        steps = int(base_steps / self.config.speed)
        
        # 限制在配置范围内
        return max(self.config.min_steps, min(steps, self.config.max_steps))
    
    def generate_trajectory(self, start: Point, end: Point) -> List[Point]:
        """
        生成从起点到终点的贝塞尔曲线轨迹
        
        Args:
            start: 起点坐标
            end: 终点坐标
            
        Returns:
            轨迹点列表
        """
        dx = end.x - start.x
        dy = end.y - start.y
        distance = math.sqrt(dx * dx + dy * dy)
        
        # 如果距离太短，直接返回终点
        if distance < 5:
            return [end]

        # 生成控制点
        cp1, cp2 = self._generate_control_points(start, end)
        
        # 计算步数
        steps = self._calculate_steps(distance)
        
        # 生成轨迹点
        trajectory: List[Point] = []
        for i in range(steps + 1):
            t = i / steps
            point = self._bezier_point(t, start, cp1, cp2, end)
            
            # 对中间点添加微抖动（起点和终点不添加）
            if 0 < i < steps:
                point = self._add_jitter(point)
            
            trajectory.append(point)
        
        return trajectory
    
    def randomize_click_position(
        self, 
        element_bounds: Tuple[float, float, float, float]
    ) -> Point:
        """
        在元素边界内随机化点击位置
        
        不总是点击中心，而是在元素内随机选择一个位置，
        使点击行为更像人类。
        
        Args:
            element_bounds: (x, y, width, height)
            
        Returns:
            随机化后的点击位置
        """
        x, y, width, height = element_bounds
        
        # 计算中心点
        center_x = x + width / 2
        center_y = y + height / 2
        
        # 在中心点附近随机偏移
        # 偏移范围是元素尺寸的一定比例，但不超过 click_jitter
        max_offset_x = min(width * 0.3, self.config.click_jitter)
        max_offset_y = min(height * 0.3, self.config.click_jitter)
        
        offset_x = random.uniform(-max_offset_x, max_offset_x)
        offset_y = random.uniform(-max_offset_y, max_offset_y)
        
        # 确保点击位置在元素边界内
        click_x = max(x + 1, min(center_x + offset_x, x + width - 1))
        click_y = max(y + 1, min(center_y + offset_y, y + height - 1))
        
        return Point(click_x, click_y)

    async def move_to(self, page: Any, x: int, y: int) -> List[Point]:
        """
        移动鼠标到指定坐标
        
        Args:
            page: Playwright page 对象
            x: 目标 X 坐标
            y: 目标 Y 坐标
            
        Returns:
            移动轨迹点列表
        """
        start = self._current_position
        end = Point(float(x), float(y))
        
        # 生成轨迹
        trajectory = self.generate_trajectory(start, end)
        
        # 执行移动
        for point in trajectory:
            await page.mouse.move(point.x, point.y)
            
            # 随机延迟
            delay = random.uniform(
                self.config.step_delay_min, 
                self.config.step_delay_max
            )
            await asyncio.sleep(delay)
        
        # 更新当前位置
        self._current_position = end
        
        return trajectory
    
    async def move_to_element(
        self, 
        page: Any, 
        element: Any,
        click_offset: Optional[Tuple[int, int]] = None
    ) -> Tuple[List[Point], Point]:
        """
        移动鼠标到元素位置
        
        Args:
            page: Playwright page 对象
            element: Playwright element 对象
            click_offset: 可选的点击偏移 (x, y)
            
        Returns:
            (移动轨迹点列表, 最终点击位置)
        """
        # 获取元素边界
        bounding_box = await element.bounding_box()
        if bounding_box is None:
            raise ValueError("Element has no bounding box (may not be visible)")
        
        x = bounding_box["x"]
        y = bounding_box["y"]
        width = bounding_box["width"]
        height = bounding_box["height"]

        # 计算点击位置
        if click_offset:
            # 使用指定偏移
            click_point = Point(x + click_offset[0], y + click_offset[1])
        else:
            # 随机化点击位置
            click_point = self.randomize_click_position((x, y, width, height))
        
        # 移动到点击位置
        trajectory = await self.move_to(page, int(click_point.x), int(click_point.y))
        
        return trajectory, click_point
    
    def get_current_position(self) -> Point:
        """获取当前鼠标位置"""
        return self._current_position
    
    def set_current_position(self, x: float, y: float) -> None:
        """设置当前鼠标位置（用于初始化）"""
        self._current_position = Point(x, y)
    
    def calculate_trajectory_length(self, trajectory: List[Point]) -> float:
        """
        计算轨迹总长度
        
        Args:
            trajectory: 轨迹点列表
            
        Returns:
            轨迹总长度
        """
        if len(trajectory) < 2:
            return 0.0
        
        total_length = 0.0
        for i in range(1, len(trajectory)):
            dx = trajectory[i].x - trajectory[i-1].x
            dy = trajectory[i].y - trajectory[i-1].y
            total_length += math.sqrt(dx * dx + dy * dy)
        
        return total_length
    
    @staticmethod
    def calculate_straight_distance(start: Point, end: Point) -> float:
        """
        计算两点间的直线距离
        
        Args:
            start: 起点
            end: 终点
            
        Returns:
            直线距离
        """
        dx = end.x - start.x
        dy = end.y - start.y
        return math.sqrt(dx * dx + dy * dy)
