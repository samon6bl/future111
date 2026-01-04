"""
Automation Engine for Playwright Automation MCP Server

实现自动化操作执行，包括点击、输入、滚动、悬停、键盘操作、
文件上传和截图等功能。集成 BezierMouseMover 实现人类化操作。
"""

from __future__ import annotations

import asyncio
import base64
import random
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple, Union

from playwright_mcp.models import ActionConfig, ActionResult, ActionType
from playwright_mcp.mouse_mover import BezierMouseMover, MouseMoverConfig, Point


class ScrollDirection(Enum):
    """滚动方向"""
    UP = "up"
    DOWN = "down"
    LEFT = "left"
    RIGHT = "right"


class KeyboardKey(Enum):
    """常用键盘按键"""
    ENTER = "Enter"
    TAB = "Tab"
    ESCAPE = "Escape"
    BACKSPACE = "Backspace"
    DELETE = "Delete"
    ARROW_UP = "ArrowUp"
    ARROW_DOWN = "ArrowDown"
    ARROW_LEFT = "ArrowLeft"
    ARROW_RIGHT = "ArrowRight"
    HOME = "Home"
    END = "End"
    PAGE_UP = "PageUp"
    PAGE_DOWN = "PageDown"
    CONTROL = "Control"
    ALT = "Alt"
    SHIFT = "Shift"
    META = "Meta"  # Windows/Command key


@dataclass
class ScreenshotOptions:
    """截图选项"""
    full_page: bool = False
    clip: Optional[Dict[str, float]] = None  # {x, y, width, height}
    quality: int = 80  # JPEG quality (0-100)
    type: str = "png"  # "png" or "jpeg"
    omit_background: bool = False


@dataclass
class ScrollOptions:
    """滚动选项"""
    direction: ScrollDirection = ScrollDirection.DOWN
    distance: int = 300  # 滚动距离（像素）
    smooth: bool = True  # 是否平滑滚动
    duration: float = 0.5  # 滚动持续时间（秒）


@dataclass
class TypeOptions:
    """输入选项"""
    clear_first: bool = False  # 是否先清空
    delay_min: float = 0.05  # 最小字符间隔（秒）
    delay_max: float = 0.15  # 最大字符间隔（秒）
    press_enter: bool = False  # 输入后是否按回车


class IAutomationEngine(ABC):
    """自动化引擎接口"""
    
    @abstractmethod
    async def click(
        self, 
        page: Any, 
        selector: str,
        **kwargs
    ) -> ActionResult:
        """点击元素"""
        ...
    
    @abstractmethod
    async def type_text(
        self, 
        page: Any, 
        selector: str, 
        text: str,
        options: Optional[TypeOptions] = None
    ) -> ActionResult:
        """输入文本"""
        ...
    
    @abstractmethod
    async def scroll(
        self, 
        page: Any,
        options: Optional[ScrollOptions] = None,
        selector: Optional[str] = None
    ) -> ActionResult:
        """滚动页面或元素"""
        ...

    @abstractmethod
    async def hover(
        self, 
        page: Any, 
        selector: str
    ) -> ActionResult:
        """悬停在元素上"""
        ...
    
    @abstractmethod
    async def keyboard(
        self, 
        page: Any, 
        key: Union[str, KeyboardKey],
        modifiers: Optional[List[str]] = None
    ) -> ActionResult:
        """按键操作"""
        ...
    
    @abstractmethod
    async def upload(
        self, 
        page: Any, 
        selector: str, 
        file_paths: List[str]
    ) -> ActionResult:
        """上传文件"""
        ...
    
    @abstractmethod
    async def screenshot(
        self, 
        page: Any,
        options: Optional[ScreenshotOptions] = None,
        selector: Optional[str] = None
    ) -> ActionResult:
        """截图"""
        ...


class AutomationEngine(IAutomationEngine):
    """
    自动化引擎实现
    
    执行各种自动化操作，集成 BezierMouseMover 实现人类化操作。
    """
    
    def __init__(
        self, 
        config: Optional[ActionConfig] = None,
        mouse_mover: Optional[BezierMouseMover] = None
    ):
        """
        初始化自动化引擎
        
        Args:
            config: 操作配置
            mouse_mover: 鼠标移动器（可选，默认创建新实例）
        """
        self.config = config or ActionConfig()
        
        # 创建鼠标移动器
        if mouse_mover:
            self.mouse_mover = mouse_mover
        else:
            mouse_config = MouseMoverConfig(
                speed=self.config.mouse_speed,
                click_jitter=self.config.click_jitter,
            )
            self.mouse_mover = BezierMouseMover(mouse_config)

    async def _random_delay(self) -> None:
        """执行随机延迟"""
        delay = random.uniform(self.config.min_delay, self.config.max_delay)
        await asyncio.sleep(delay)
    
    async def _get_element(self, page: Any, selector: str) -> Any:
        """
        获取元素
        
        Args:
            page: Playwright page 对象
            selector: CSS/XPath 选择器
            
        Returns:
            Playwright element 对象
            
        Raises:
            ValueError: 元素未找到
        """
        try:
            element = await page.wait_for_selector(selector, timeout=30000)
            if element is None:
                raise ValueError(f"Element not found: {selector}")
            return element
        except Exception as e:
            raise ValueError(f"Failed to find element '{selector}': {str(e)}")
    
    async def click(
        self, 
        page: Any, 
        selector: str,
        button: str = "left",
        click_count: int = 1,
        force: bool = False
    ) -> ActionResult:
        """
        点击元素
        
        使用 BezierMouseMover 移动到元素位置，然后执行点击。
        
        Args:
            page: Playwright page 对象
            selector: CSS/XPath 选择器
            button: 鼠标按钮 ("left", "right", "middle")
            click_count: 点击次数
            force: 是否强制点击（跳过可见性检查）
            
        Returns:
            ActionResult
        """
        start_time = time.time()
        
        try:
            # 获取元素
            element = await self._get_element(page, selector)
            
            # 使用鼠标移动器移动到元素
            trajectory, click_point = await self.mouse_mover.move_to_element(page, element)
            
            # 随机延迟
            await self._random_delay()
            
            # 执行点击
            await page.mouse.click(
                click_point.x, 
                click_point.y,
                button=button,
                click_count=click_count,
            )
            
            # 等待页面稳定
            await self._wait_for_stability(page)
            
            duration_ms = (time.time() - start_time) * 1000
            
            return ActionResult(
                success=True,
                action_type=ActionType.CLICK,
                selector=selector,
                duration_ms=duration_ms,
            )
            
        except Exception as e:
            duration_ms = (time.time() - start_time) * 1000
            return ActionResult(
                success=False,
                action_type=ActionType.CLICK,
                selector=selector,
                duration_ms=duration_ms,
                error=str(e),
            )

    async def type_text(
        self, 
        page: Any, 
        selector: str, 
        text: str,
        options: Optional[TypeOptions] = None
    ) -> ActionResult:
        """
        输入文本
        
        模拟人类打字速度，每个字符之间有随机延迟。
        
        Args:
            page: Playwright page 对象
            selector: CSS/XPath 选择器
            text: 要输入的文本
            options: 输入选项
            
        Returns:
            ActionResult
        """
        start_time = time.time()
        opts = options or TypeOptions()
        
        try:
            # 获取元素
            element = await self._get_element(page, selector)
            
            # 移动到元素并点击聚焦
            trajectory, click_point = await self.mouse_mover.move_to_element(page, element)
            await self._random_delay()
            await page.mouse.click(click_point.x, click_point.y)
            
            # 清空现有内容（如果需要）
            if opts.clear_first:
                await page.keyboard.press("Control+a")
                await asyncio.sleep(0.05)
                await page.keyboard.press("Backspace")
                await asyncio.sleep(0.1)
            
            # 逐字符输入，模拟人类打字
            for char in text:
                await page.keyboard.type(char)
                
                # 随机延迟
                delay = random.uniform(opts.delay_min, opts.delay_max)
                await asyncio.sleep(delay)
            
            # 按回车（如果需要）
            if opts.press_enter:
                await asyncio.sleep(0.1)
                await page.keyboard.press("Enter")
            
            # 等待页面稳定
            await self._wait_for_stability(page)
            
            duration_ms = (time.time() - start_time) * 1000
            
            return ActionResult(
                success=True,
                action_type=ActionType.TYPE,
                selector=selector,
                duration_ms=duration_ms,
            )
            
        except Exception as e:
            duration_ms = (time.time() - start_time) * 1000
            return ActionResult(
                success=False,
                action_type=ActionType.TYPE,
                selector=selector,
                duration_ms=duration_ms,
                error=str(e),
            )

    async def scroll(
        self, 
        page: Any,
        options: Optional[ScrollOptions] = None,
        selector: Optional[str] = None
    ) -> ActionResult:
        """
        滚动页面或元素
        
        Args:
            page: Playwright page 对象
            options: 滚动选项
            selector: 可选的元素选择器（滚动到该元素）
            
        Returns:
            ActionResult
        """
        start_time = time.time()
        opts = options or ScrollOptions()
        
        try:
            if selector:
                # 滚动到指定元素
                element = await self._get_element(page, selector)
                await element.scroll_into_view_if_needed()
            else:
                # 滚动页面
                delta_x = 0
                delta_y = 0
                
                if opts.direction == ScrollDirection.DOWN:
                    delta_y = opts.distance
                elif opts.direction == ScrollDirection.UP:
                    delta_y = -opts.distance
                elif opts.direction == ScrollDirection.RIGHT:
                    delta_x = opts.distance
                elif opts.direction == ScrollDirection.LEFT:
                    delta_x = -opts.distance
                
                if opts.smooth:
                    # 平滑滚动：分多步执行
                    steps = 10
                    step_x = delta_x / steps
                    step_y = delta_y / steps
                    step_delay = opts.duration / steps
                    
                    for _ in range(steps):
                        await page.mouse.wheel(step_x, step_y)
                        await asyncio.sleep(step_delay)
                else:
                    # 直接滚动
                    await page.mouse.wheel(delta_x, delta_y)
            
            # 等待页面稳定
            await self._wait_for_stability(page)
            
            duration_ms = (time.time() - start_time) * 1000
            
            return ActionResult(
                success=True,
                action_type=ActionType.SCROLL,
                selector=selector,
                duration_ms=duration_ms,
            )
            
        except Exception as e:
            duration_ms = (time.time() - start_time) * 1000
            return ActionResult(
                success=False,
                action_type=ActionType.SCROLL,
                selector=selector,
                duration_ms=duration_ms,
                error=str(e),
            )

    async def hover(
        self, 
        page: Any, 
        selector: str
    ) -> ActionResult:
        """
        悬停在元素上
        
        使用 BezierMouseMover 移动到元素位置。
        
        Args:
            page: Playwright page 对象
            selector: CSS/XPath 选择器
            
        Returns:
            ActionResult
        """
        start_time = time.time()
        
        try:
            # 获取元素
            element = await self._get_element(page, selector)
            
            # 使用鼠标移动器移动到元素
            trajectory, hover_point = await self.mouse_mover.move_to_element(page, element)
            
            # 随机延迟（模拟人类悬停）
            await self._random_delay()
            
            # 等待页面稳定（可能触发悬停效果）
            await self._wait_for_stability(page)
            
            duration_ms = (time.time() - start_time) * 1000
            
            return ActionResult(
                success=True,
                action_type=ActionType.HOVER,
                selector=selector,
                duration_ms=duration_ms,
            )
            
        except Exception as e:
            duration_ms = (time.time() - start_time) * 1000
            return ActionResult(
                success=False,
                action_type=ActionType.HOVER,
                selector=selector,
                duration_ms=duration_ms,
                error=str(e),
            )
    
    async def keyboard(
        self, 
        page: Any, 
        key: Union[str, KeyboardKey],
        modifiers: Optional[List[str]] = None
    ) -> ActionResult:
        """
        按键操作
        
        Args:
            page: Playwright page 对象
            key: 按键（字符串或 KeyboardKey 枚举）
            modifiers: 修饰键列表 (如 ["Control", "Shift"])
            
        Returns:
            ActionResult
        """
        start_time = time.time()
        
        try:
            # 获取按键字符串
            key_str = key.value if isinstance(key, KeyboardKey) else key
            
            # 构建按键组合
            if modifiers:
                key_combo = "+".join(modifiers + [key_str])
            else:
                key_combo = key_str
            
            # 随机延迟
            await self._random_delay()
            
            # 执行按键
            await page.keyboard.press(key_combo)
            
            # 等待页面稳定
            await self._wait_for_stability(page)
            
            duration_ms = (time.time() - start_time) * 1000
            
            return ActionResult(
                success=True,
                action_type=ActionType.KEYBOARD,
                duration_ms=duration_ms,
            )
            
        except Exception as e:
            duration_ms = (time.time() - start_time) * 1000
            return ActionResult(
                success=False,
                action_type=ActionType.KEYBOARD,
                duration_ms=duration_ms,
                error=str(e),
            )

    async def upload(
        self, 
        page: Any, 
        selector: str, 
        file_paths: List[str]
    ) -> ActionResult:
        """
        上传文件
        
        Args:
            page: Playwright page 对象
            selector: 文件输入元素的选择器
            file_paths: 要上传的文件路径列表
            
        Returns:
            ActionResult
        """
        start_time = time.time()
        
        try:
            # 获取文件输入元素
            element = await self._get_element(page, selector)
            
            # 随机延迟
            await self._random_delay()
            
            # 设置文件
            await element.set_input_files(file_paths)
            
            # 等待页面稳定
            await self._wait_for_stability(page)
            
            duration_ms = (time.time() - start_time) * 1000
            
            return ActionResult(
                success=True,
                action_type=ActionType.UPLOAD,
                selector=selector,
                duration_ms=duration_ms,
            )
            
        except Exception as e:
            duration_ms = (time.time() - start_time) * 1000
            return ActionResult(
                success=False,
                action_type=ActionType.UPLOAD,
                selector=selector,
                duration_ms=duration_ms,
                error=str(e),
            )
    
    async def screenshot(
        self, 
        page: Any,
        options: Optional[ScreenshotOptions] = None,
        selector: Optional[str] = None
    ) -> ActionResult:
        """
        截图
        
        Args:
            page: Playwright page 对象
            options: 截图选项
            selector: 可选的元素选择器（截取该元素）
            
        Returns:
            ActionResult（包含 base64 编码的截图）
        """
        start_time = time.time()
        opts = options or ScreenshotOptions()
        
        try:
            screenshot_bytes: bytes
            
            if selector:
                # 截取指定元素
                element = await self._get_element(page, selector)
                screenshot_bytes = await element.screenshot(
                    type=opts.type,
                    quality=opts.quality if opts.type == "jpeg" else None,
                    omit_background=opts.omit_background,
                )
            else:
                # 截取页面
                screenshot_bytes = await page.screenshot(
                    full_page=opts.full_page,
                    clip=opts.clip,
                    type=opts.type,
                    quality=opts.quality if opts.type == "jpeg" else None,
                    omit_background=opts.omit_background,
                )
            
            # 转换为 base64
            screenshot_base64 = base64.b64encode(screenshot_bytes).decode("utf-8")
            
            duration_ms = (time.time() - start_time) * 1000
            
            return ActionResult(
                success=True,
                action_type=ActionType.SCREENSHOT,
                selector=selector,
                duration_ms=duration_ms,
                screenshot=screenshot_base64,
            )
            
        except Exception as e:
            duration_ms = (time.time() - start_time) * 1000
            return ActionResult(
                success=False,
                action_type=ActionType.SCREENSHOT,
                selector=selector,
                duration_ms=duration_ms,
                error=str(e),
            )

    async def _wait_for_stability(
        self, 
        page: Any, 
        timeout: int = 5000
    ) -> None:
        """
        等待页面稳定
        
        等待网络空闲和 DOM 稳定。
        
        Args:
            page: Playwright page 对象
            timeout: 超时时间（毫秒）
        """
        try:
            # 等待网络空闲
            await page.wait_for_load_state("networkidle", timeout=timeout)
        except Exception:
            # 超时不是错误，继续执行
            pass
    
    async def wait_for_element(
        self, 
        page: Any, 
        selector: str,
        state: str = "visible",
        timeout: int = 30000
    ) -> ActionResult:
        """
        等待元素出现
        
        Args:
            page: Playwright page 对象
            selector: CSS/XPath 选择器
            state: 等待状态 ("attached", "detached", "visible", "hidden")
            timeout: 超时时间（毫秒）
            
        Returns:
            ActionResult
        """
        start_time = time.time()
        
        try:
            await page.wait_for_selector(selector, state=state, timeout=timeout)
            
            duration_ms = (time.time() - start_time) * 1000
            
            return ActionResult(
                success=True,
                action_type=ActionType.CLICK,  # Using CLICK as placeholder
                selector=selector,
                duration_ms=duration_ms,
            )
            
        except Exception as e:
            duration_ms = (time.time() - start_time) * 1000
            return ActionResult(
                success=False,
                action_type=ActionType.CLICK,
                selector=selector,
                duration_ms=duration_ms,
                error=str(e),
            )
    
    def get_delay_range(self) -> Tuple[float, float]:
        """
        获取当前配置的延迟范围
        
        Returns:
            (min_delay, max_delay)
        """
        return (self.config.min_delay, self.config.max_delay)
    
    def set_delay_range(self, min_delay: float, max_delay: float) -> None:
        """
        设置延迟范围
        
        Args:
            min_delay: 最小延迟（秒）
            max_delay: 最大延迟（秒）
        """
        if min_delay < 0 or max_delay < 0:
            raise ValueError("Delay values must be non-negative")
        if min_delay > max_delay:
            raise ValueError("min_delay must be <= max_delay")
        
        self.config.min_delay = min_delay
        self.config.max_delay = max_delay
    
    def get_typing_speed(self) -> Tuple[float, float]:
        """
        获取当前配置的打字速度范围
        
        Returns:
            (min_speed, max_speed)
        """
        return self.config.typing_speed
    
    def set_typing_speed(self, min_speed: float, max_speed: float) -> None:
        """
        设置打字速度范围
        
        Args:
            min_speed: 最小字符间隔（秒）
            max_speed: 最大字符间隔（秒）
        """
        if min_speed < 0 or max_speed < 0:
            raise ValueError("Speed values must be non-negative")
        if min_speed > max_speed:
            raise ValueError("min_speed must be <= max_speed")
        
        self.config.typing_speed = (min_speed, max_speed)
