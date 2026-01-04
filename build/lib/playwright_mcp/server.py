"""
MCP Server for Playwright Automation

基于 FastMCP 框架的 MCP Server 实现，提供网页自动化工具给 LLM 调用。
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import os
import time
import uuid
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import (
    Tool,
    TextContent,
    ImageContent,
    EmbeddedResource,
)

from playwright_mcp.models import (
    MCPResponse,
    MCPServerConfig,
    ToolResult,
    Task,
    TaskStep,
    TaskStatus,
    StepType,
    OutputConfig,
    TaskOutputType,
    ActionConfig,
    WatchConfig,
    ExtractionSchema,
    BrowserPoolConfig,
    NLPSelectorConfig,
    CaptchaSolverConfig,
    ErrorCode,
)
from playwright_mcp.database import DatabaseManager
from playwright_mcp.browser_pool import BrowserPool, BrowserInstanceWrapper
from playwright_mcp.fingerprint import FingerprintManager
from playwright_mcp.session_manager import SessionManager
from playwright_mcp.automation import AutomationEngine
from playwright_mcp.nlp_selector import NLPSelector, create_nlp_selector
from playwright_mcp.dom_watcher import DOMWatcher
from playwright_mcp.data_extractor import DataExtractor, create_extraction_schema
from playwright_mcp.task_manager import TaskManager, create_task_manager
from playwright_mcp.captcha_solver import create_captcha_solver, create_captcha_detector
from playwright_mcp.output_transformer import TransformerRegistry
from playwright_mcp.errors import (
    PlaywrightMCPError,
    BrowserError,
    ElementNotFoundError,
    SelectorError,
    TaskError,
    SessionError,
    CaptchaError,
    NetworkError,
    LLMError,
    ErrorHandler,
    create_error_handler,
)

logger = logging.getLogger(__name__)


class PlaywrightMCPServer:
    """
    Playwright Automation MCP Server
    
    提供网页自动化工具给 LLM 调用的 MCP Server 实现。
    """
    
    def __init__(self, config: Optional[MCPServerConfig] = None):
        """
        初始化 MCP Server
        
        Args:
            config: 服务器配置，如果为 None 则使用默认配置
        """
        self.config = config or MCPServerConfig()
        self.server = Server("playwright-automation")
        
        # 组件实例（延迟初始化）
        self._db: Optional[DatabaseManager] = None
        self._browser_pool: Optional[BrowserPool] = None
        self._fingerprint_manager: Optional[FingerprintManager] = None
        self._session_manager: Optional[SessionManager] = None
        self._nlp_selector: Optional[NLPSelector] = None
        self._task_manager: Optional[TaskManager] = None
        self._error_handler: Optional[ErrorHandler] = None
        
        # 当前活动的浏览器实例
        self._active_browser: Optional[BrowserInstanceWrapper] = None
        self._active_page: Optional[Any] = None
        
        # 初始化标志
        self._initialized = False
        
        # 注册工具
        self._register_tools()
    
    async def initialize(self) -> None:
        """初始化所有组件"""
        if self._initialized:
            return
        
        # 创建截图目录
        Path(self.config.screenshot_dir).mkdir(parents=True, exist_ok=True)
        
        # 初始化数据库
        self._db = DatabaseManager(self.config.database_path)
        await self._db.initialize()
        
        # 初始化指纹管理器
        self._fingerprint_manager = FingerprintManager(self._db)
        
        # 初始化浏览器池
        pool_config = BrowserPoolConfig(
            max_instances=self.config.max_concurrent_browsers,
            headless=False,
        )
        self._browser_pool = BrowserPool(pool_config, self._fingerprint_manager)
        
        # 初始化 Session 管理器
        self._session_manager = SessionManager(self._db)
        
        # 初始化 NLP 选择器
        nlp_config = NLPSelectorConfig(
            llm_gateway_url=self.config.llm_gateway_url,
        )
        self._nlp_selector = await create_nlp_selector(self._db, nlp_config)
        
        # 初始化 Task 管理器
        self._task_manager = await create_task_manager(self._db)
        
        # 初始化错误处理器
        self._error_handler = create_error_handler(
            self._db,
            self.config.screenshot_dir,
        )
        
        self._initialized = True
        logger.info("PlaywrightMCPServer initialized successfully")
    
    async def shutdown(self) -> None:
        """关闭服务器并清理资源"""
        if self._active_browser:
            await self._browser_pool.release(self._active_browser.instance.id)
            self._active_browser = None
            self._active_page = None
        
        if self._browser_pool:
            await self._browser_pool.shutdown()
        
        if self._db:
            await self._db.close()
        
        self._initialized = False
        logger.info("PlaywrightMCPServer shutdown complete")
    
    def _register_tools(self) -> None:
        """注册所有 MCP 工具"""
        
        @self.server.list_tools()
        async def list_tools() -> List[Tool]:
            """列出所有可用工具"""
            return [
                # 导航工具
                Tool(
                    name="navigate",
                    description="Navigate to a URL in the browser",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "url": {
                                "type": "string",
                                "description": "The URL to navigate to"
                            },
                            "wait_until": {
                                "type": "string",
                                "enum": ["load", "domcontentloaded", "networkidle"],
                                "default": "load",
                                "description": "When to consider navigation complete"
                            },
                            "timeout": {
                                "type": "integer",
                                "default": 30000,
                                "description": "Navigation timeout in milliseconds"
                            }
                        },
                        "required": ["url"]
                    }
                ),
                # 点击工具
                Tool(
                    name="click",
                    description="Click on an element using CSS/XPath selector or natural language description",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "selector": {
                                "type": "string",
                                "description": "CSS or XPath selector for the element"
                            },
                            "nlp_description": {
                                "type": "string",
                                "description": "Natural language description of the element (alternative to selector)"
                            },
                            "button": {
                                "type": "string",
                                "enum": ["left", "right", "middle"],
                                "default": "left",
                                "description": "Mouse button to click"
                            },
                            "click_count": {
                                "type": "integer",
                                "default": 1,
                                "description": "Number of clicks"
                            },
                            "timeout": {
                                "type": "integer",
                                "default": 30000,
                                "description": "Timeout in milliseconds"
                            }
                        }
                    }
                ),
                # 输入工具
                Tool(
                    name="type",
                    description="Type text into an input element",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "selector": {
                                "type": "string",
                                "description": "CSS or XPath selector for the input element"
                            },
                            "nlp_description": {
                                "type": "string",
                                "description": "Natural language description of the element"
                            },
                            "text": {
                                "type": "string",
                                "description": "Text to type"
                            },
                            "clear_first": {
                                "type": "boolean",
                                "default": True,
                                "description": "Clear existing text before typing"
                            },
                            "delay": {
                                "type": "integer",
                                "default": 50,
                                "description": "Delay between keystrokes in milliseconds"
                            },
                            "timeout": {
                                "type": "integer",
                                "default": 30000,
                                "description": "Timeout in milliseconds"
                            }
                        },
                        "required": ["text"]
                    }
                ),
                # 数据提取工具
                Tool(
                    name="extract",
                    description="Extract structured data from the page using schema or LLM",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "schema": {
                                "type": "object",
                                "description": "Extraction schema with field definitions"
                            },
                            "prompt": {
                                "type": "string",
                                "description": "Natural language prompt for LLM extraction"
                            },
                            "output_schema": {
                                "type": "object",
                                "description": "JSON schema for LLM output validation"
                            }
                        }
                    }
                ),
                # 截图工具
                Tool(
                    name="screenshot",
                    description="Capture a screenshot of the page or element",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "selector": {
                                "type": "string",
                                "description": "CSS selector for element screenshot (optional)"
                            },
                            "full_page": {
                                "type": "boolean",
                                "default": False,
                                "description": "Capture full page screenshot"
                            },
                            "path": {
                                "type": "string",
                                "description": "File path to save screenshot (optional)"
                            }
                        }
                    }
                ),
                # 等待工具
                Tool(
                    name="wait_for",
                    description="Wait for an element or condition",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "selector": {
                                "type": "string",
                                "description": "CSS selector to wait for"
                            },
                            "nlp_description": {
                                "type": "string",
                                "description": "Natural language description of element to wait for"
                            },
                            "state": {
                                "type": "string",
                                "enum": ["attached", "detached", "visible", "hidden"],
                                "default": "visible",
                                "description": "Element state to wait for"
                            },
                            "timeout": {
                                "type": "integer",
                                "default": 30000,
                                "description": "Timeout in milliseconds"
                            }
                        }
                    }
                ),
                # DOM 监听工具
                Tool(
                    name="watch_dom",
                    description="Watch for DOM changes in a container",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "container_selector": {
                                "type": "string",
                                "description": "CSS selector for container to watch"
                            },
                            "filter_selector": {
                                "type": "string",
                                "description": "CSS selector to filter changes"
                            },
                            "watch_attributes": {
                                "type": "boolean",
                                "default": True,
                                "description": "Watch attribute changes"
                            },
                            "watch_text": {
                                "type": "boolean",
                                "default": True,
                                "description": "Watch text content changes"
                            },
                            "timeout": {
                                "type": "integer",
                                "default": 30000,
                                "description": "Timeout in milliseconds"
                            }
                        },
                        "required": ["container_selector"]
                    }
                ),
                # 执行任务工具
                Tool(
                    name="run_task",
                    description="Execute a saved automation task",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "task_id": {
                                "type": "string",
                                "description": "Task ID to execute"
                            },
                            "task_name": {
                                "type": "string",
                                "description": "Task name to execute (alternative to task_id)"
                            },
                            "parameters": {
                                "type": "object",
                                "description": "Task parameters for variable substitution"
                            }
                        }
                    }
                ),
                # 保存任务工具
                Tool(
                    name="save_task",
                    description="Save an automation task for later execution",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "name": {
                                "type": "string",
                                "description": "Task name"
                            },
                            "description": {
                                "type": "string",
                                "description": "Task description"
                            },
                            "steps": {
                                "type": "array",
                                "description": "List of task steps",
                                "items": {
                                    "type": "object"
                                }
                            },
                            "parameters": {
                                "type": "object",
                                "description": "Default task parameters"
                            },
                            "output_config": {
                                "type": "object",
                                "description": "Output format configuration"
                            }
                        },
                        "required": ["name", "steps"]
                    }
                ),
                # 列出任务工具
                Tool(
                    name="list_tasks",
                    description="List all saved automation tasks",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "status": {
                                "type": "string",
                                "enum": ["draft", "active", "archived"],
                                "description": "Filter by task status"
                            }
                        }
                    }
                ),
                # 设置指纹工具
                Tool(
                    name="set_fingerprint",
                    description="Set browser fingerprint profile",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "fingerprint_id": {
                                "type": "string",
                                "description": "Fingerprint profile ID to load"
                            },
                            "fingerprint_name": {
                                "type": "string",
                                "description": "Fingerprint profile name to load"
                            },
                            "random": {
                                "type": "boolean",
                                "default": False,
                                "description": "Generate random fingerprint"
                            }
                        }
                    }
                ),
                # 获取页面内容工具
                Tool(
                    name="get_page_content",
                    description="Get page HTML or text content",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "format": {
                                "type": "string",
                                "enum": ["html", "text"],
                                "default": "text",
                                "description": "Content format"
                            },
                            "selector": {
                                "type": "string",
                                "description": "CSS selector for specific element content"
                            }
                        }
                    }
                ),
                # 执行 JavaScript 工具
                Tool(
                    name="execute_js",
                    description="Execute custom JavaScript in the page context",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "script": {
                                "type": "string",
                                "description": "JavaScript code to execute"
                            },
                            "args": {
                                "type": "array",
                                "description": "Arguments to pass to the script"
                            }
                        },
                        "required": ["script"]
                    }
                ),
                # 加载 Session 工具
                Tool(
                    name="load_session",
                    description="Load a saved session (cookies, storage)",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "session_id": {
                                "type": "string",
                                "description": "Session ID to load"
                            },
                            "session_name": {
                                "type": "string",
                                "description": "Session name to load"
                            }
                        }
                    }
                ),
                # 保存 Session 工具
                Tool(
                    name="save_session",
                    description="Save current session (cookies, storage)",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "name": {
                                "type": "string",
                                "description": "Session name"
                            },
                            "fingerprint_id": {
                                "type": "string",
                                "description": "Associated fingerprint profile ID"
                            }
                        },
                        "required": ["name"]
                    }
                ),
                # 列出 Session 工具
                Tool(
                    name="list_sessions",
                    description="List all saved sessions",
                    inputSchema={
                        "type": "object",
                        "properties": {}
                    }
                ),
                # 滚动工具
                Tool(
                    name="scroll",
                    description="Scroll the page or element",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "direction": {
                                "type": "string",
                                "enum": ["up", "down", "left", "right"],
                                "default": "down",
                                "description": "Scroll direction"
                            },
                            "amount": {
                                "type": "integer",
                                "default": 300,
                                "description": "Scroll amount in pixels"
                            },
                            "selector": {
                                "type": "string",
                                "description": "CSS selector for element to scroll into view"
                            }
                        }
                    }
                ),
                # 悬停工具
                Tool(
                    name="hover",
                    description="Hover over an element",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "selector": {
                                "type": "string",
                                "description": "CSS selector for element"
                            },
                            "nlp_description": {
                                "type": "string",
                                "description": "Natural language description of element"
                            },
                            "timeout": {
                                "type": "integer",
                                "default": 30000,
                                "description": "Timeout in milliseconds"
                            }
                        }
                    }
                ),
            ]

        
        @self.server.call_tool()
        async def call_tool(name: str, arguments: Dict[str, Any]) -> List[TextContent]:
            """处理工具调用"""
            await self.initialize()
            
            try:
                result = await self._execute_tool(name, arguments)
                return [TextContent(
                    type="text",
                    text=json.dumps(result.to_dict(), ensure_ascii=False, indent=2)
                )]
            except PlaywrightMCPError as e:
                error_response = MCPResponse(
                    status=ToolResult.ERROR,
                    error=str(e),
                    error_code=e.error_code.value if hasattr(e, 'error_code') else None,
                )
                return [TextContent(
                    type="text",
                    text=json.dumps(error_response.to_dict(), ensure_ascii=False, indent=2)
                )]
            except Exception as e:
                logger.exception(f"Unexpected error in tool {name}")
                error_response = MCPResponse(
                    status=ToolResult.ERROR,
                    error=str(e),
                )
                return [TextContent(
                    type="text",
                    text=json.dumps(error_response.to_dict(), ensure_ascii=False, indent=2)
                )]
    
    async def _execute_tool(self, name: str, arguments: Dict[str, Any]) -> MCPResponse:
        """执行具体工具"""
        tool_handlers = {
            "navigate": self._handle_navigate,
            "click": self._handle_click,
            "type": self._handle_type,
            "extract": self._handle_extract,
            "screenshot": self._handle_screenshot,
            "wait_for": self._handle_wait_for,
            "watch_dom": self._handle_watch_dom,
            "run_task": self._handle_run_task,
            "save_task": self._handle_save_task,
            "list_tasks": self._handle_list_tasks,
            "set_fingerprint": self._handle_set_fingerprint,
            "get_page_content": self._handle_get_page_content,
            "execute_js": self._handle_execute_js,
            "load_session": self._handle_load_session,
            "save_session": self._handle_save_session,
            "list_sessions": self._handle_list_sessions,
            "scroll": self._handle_scroll,
            "hover": self._handle_hover,
        }
        
        handler = tool_handlers.get(name)
        if not handler:
            return MCPResponse(
                status=ToolResult.ERROR,
                error=f"Unknown tool: {name}",
            )
        
        return await handler(arguments)
    
    async def _ensure_browser(self) -> None:
        """确保有可用的浏览器实例"""
        if self._active_browser is None:
            self._active_browser = await self._browser_pool.acquire()
            self._active_page = await self._active_browser.context.new_page()
    
    async def _get_selector(
        self, 
        selector: Optional[str], 
        nlp_description: Optional[str]
    ) -> str:
        """获取选择器，支持 NLP 转换"""
        if selector:
            return selector
        
        if nlp_description and self._active_page:
            page_url = self._active_page.url
            dom_snapshot = await self._active_page.content()
            candidates = await self._nlp_selector.convert(
                nlp_description, page_url, dom_snapshot
            )
            if candidates:
                return candidates[0].selector
        
        raise SelectorError("No selector or NLP description provided")
    
    # ========================================================================
    # Tool Handlers
    # ========================================================================
    
    async def _handle_navigate(self, args: Dict[str, Any]) -> MCPResponse:
        """处理导航请求"""
        await self._ensure_browser()
        
        url = args["url"]
        wait_until = args.get("wait_until", "load")
        timeout = args.get("timeout", 30000)
        
        try:
            response = await self._active_page.goto(
                url,
                wait_until=wait_until,
                timeout=timeout,
            )
            
            return MCPResponse(
                status=ToolResult.SUCCESS,
                data={
                    "url": self._active_page.url,
                    "title": await self._active_page.title(),
                    "status": response.status if response else None,
                }
            )
        except Exception as e:
            return MCPResponse(
                status=ToolResult.ERROR,
                error=str(e),
                error_code=ErrorCode.NAVIGATION_FAILED.value,
            )
    
    async def _handle_click(self, args: Dict[str, Any]) -> MCPResponse:
        """处理点击请求"""
        await self._ensure_browser()
        
        selector = await self._get_selector(
            args.get("selector"),
            args.get("nlp_description"),
        )
        button = args.get("button", "left")
        click_count = args.get("click_count", 1)
        timeout = args.get("timeout", 30000)
        
        try:
            engine = AutomationEngine(self._active_page)
            result = await engine.click(
                selector,
                button=button,
                click_count=click_count,
                timeout=timeout,
            )
            
            return MCPResponse(
                status=ToolResult.SUCCESS if result.success else ToolResult.ERROR,
                data={"selector": selector, "duration_ms": result.duration_ms},
                error=result.error,
            )
        except Exception as e:
            return MCPResponse(
                status=ToolResult.ERROR,
                error=str(e),
                error_code=ErrorCode.ELEMENT_NOT_FOUND.value,
            )
    
    async def _handle_type(self, args: Dict[str, Any]) -> MCPResponse:
        """处理输入请求"""
        await self._ensure_browser()
        
        selector = await self._get_selector(
            args.get("selector"),
            args.get("nlp_description"),
        )
        text = args["text"]
        clear_first = args.get("clear_first", True)
        delay = args.get("delay", 50)
        timeout = args.get("timeout", 30000)
        
        try:
            engine = AutomationEngine(self._active_page)
            result = await engine.type_text(
                selector,
                text,
                clear_first=clear_first,
                delay=delay,
                timeout=timeout,
            )
            
            return MCPResponse(
                status=ToolResult.SUCCESS if result.success else ToolResult.ERROR,
                data={"selector": selector, "text_length": len(text)},
                error=result.error,
            )
        except Exception as e:
            return MCPResponse(
                status=ToolResult.ERROR,
                error=str(e),
            )
    
    async def _handle_extract(self, args: Dict[str, Any]) -> MCPResponse:
        """处理数据提取请求"""
        await self._ensure_browser()
        
        try:
            extractor = DataExtractor(
                self._active_page,
                llm_gateway_url=self.config.llm_gateway_url,
            )
            
            if "schema" in args:
                schema = create_extraction_schema(args["schema"])
                result = await extractor.extract(schema)
            elif "prompt" in args:
                result = await extractor.extract_with_llm(
                    args["prompt"],
                    args.get("output_schema", {}),
                )
            else:
                return MCPResponse(
                    status=ToolResult.ERROR,
                    error="Either 'schema' or 'prompt' is required",
                )
            
            return MCPResponse(
                status=ToolResult.SUCCESS if result.success else ToolResult.ERROR,
                data={"extracted": result.data, "page_count": result.page_count},
                error="; ".join(result.errors) if result.errors else None,
            )
        except Exception as e:
            return MCPResponse(
                status=ToolResult.ERROR,
                error=str(e),
            )
    
    async def _handle_screenshot(self, args: Dict[str, Any]) -> MCPResponse:
        """处理截图请求"""
        await self._ensure_browser()
        
        selector = args.get("selector")
        full_page = args.get("full_page", False)
        path = args.get("path")
        
        try:
            if selector:
                element = await self._active_page.query_selector(selector)
                if not element:
                    return MCPResponse(
                        status=ToolResult.ERROR,
                        error=f"Element not found: {selector}",
                        error_code=ErrorCode.ELEMENT_NOT_FOUND.value,
                    )
                screenshot_bytes = await element.screenshot()
            else:
                screenshot_bytes = await self._active_page.screenshot(
                    full_page=full_page
                )
            
            # 保存到文件
            if path:
                Path(path).parent.mkdir(parents=True, exist_ok=True)
                with open(path, "wb") as f:
                    f.write(screenshot_bytes)
            
            # Base64 编码
            screenshot_b64 = base64.b64encode(screenshot_bytes).decode("utf-8")
            
            return MCPResponse(
                status=ToolResult.SUCCESS,
                data={"path": path} if path else {},
                screenshot=screenshot_b64,
            )
        except Exception as e:
            return MCPResponse(
                status=ToolResult.ERROR,
                error=str(e),
            )
    
    async def _handle_wait_for(self, args: Dict[str, Any]) -> MCPResponse:
        """处理等待请求"""
        await self._ensure_browser()
        
        selector = await self._get_selector(
            args.get("selector"),
            args.get("nlp_description"),
        )
        state = args.get("state", "visible")
        timeout = args.get("timeout", 30000)
        
        try:
            await self._active_page.wait_for_selector(
                selector,
                state=state,
                timeout=timeout,
            )
            
            return MCPResponse(
                status=ToolResult.SUCCESS,
                data={"selector": selector, "state": state},
            )
        except Exception as e:
            return MCPResponse(
                status=ToolResult.ERROR,
                error=str(e),
                error_code=ErrorCode.ELEMENT_NOT_FOUND.value,
            )
    
    async def _handle_watch_dom(self, args: Dict[str, Any]) -> MCPResponse:
        """处理 DOM 监听请求"""
        await self._ensure_browser()
        
        container_selector = args["container_selector"]
        filter_selector = args.get("filter_selector")
        watch_attributes = args.get("watch_attributes", True)
        watch_text = args.get("watch_text", True)
        timeout = args.get("timeout", 30000)
        
        try:
            watcher = DOMWatcher(self._active_page)
            config = WatchConfig(
                container_selector=container_selector,
                filter_selector=filter_selector,
                watch_attributes=watch_attributes,
                watch_text=watch_text,
                timeout=timeout,
            )
            
            change = await watcher.wait_for_change(config)
            
            return MCPResponse(
                status=ToolResult.SUCCESS,
                data={
                    "change_type": change.type.value,
                    "selector": change.selector,
                    "old_value": change.old_value,
                    "new_value": change.new_value,
                    "timestamp": change.timestamp,
                },
            )
        except Exception as e:
            return MCPResponse(
                status=ToolResult.ERROR,
                error=str(e),
            )
    
    async def _handle_run_task(self, args: Dict[str, Any]) -> MCPResponse:
        """处理任务执行请求"""
        await self._ensure_browser()
        
        task_id = args.get("task_id")
        task_name = args.get("task_name")
        parameters = args.get("parameters", {})
        
        try:
            if task_id:
                task = await self._task_manager.load(task_id)
            elif task_name:
                task = await self._task_manager.load_by_name(task_name)
            else:
                return MCPResponse(
                    status=ToolResult.ERROR,
                    error="Either 'task_id' or 'task_name' is required",
                )
            
            result = await self._task_manager.execute(
                task,
                self._active_page,
                parameters,
            )
            
            return MCPResponse(
                status=ToolResult.SUCCESS if result.success else ToolResult.ERROR,
                data={
                    "task_id": result.task_id,
                    "output_type": result.output_type.value,
                    "formatted_output": result.formatted_output,
                    "execution_time_ms": result.execution_time_ms,
                },
                error=result.error,
            )
        except Exception as e:
            return MCPResponse(
                status=ToolResult.ERROR,
                error=str(e),
                error_code=ErrorCode.TASK_NOT_FOUND.value,
            )
    
    async def _handle_save_task(self, args: Dict[str, Any]) -> MCPResponse:
        """处理任务保存请求"""
        name = args["name"]
        description = args.get("description", "")
        steps_data = args["steps"]
        parameters = args.get("parameters", {})
        output_config_data = args.get("output_config", {})
        
        try:
            # 转换步骤
            steps = [TaskStep.from_dict(s) for s in steps_data]
            
            # 转换输出配置
            output_config = OutputConfig.from_dict(output_config_data)
            
            # 创建任务
            task = Task(
                id=str(uuid.uuid4()),
                name=name,
                description=description,
                steps=steps,
                parameters=parameters,
                output_config=output_config,
            )
            
            await self._task_manager.save(task)
            
            return MCPResponse(
                status=ToolResult.SUCCESS,
                data={
                    "task_id": task.id,
                    "name": task.name,
                    "step_count": len(task.steps),
                },
            )
        except Exception as e:
            return MCPResponse(
                status=ToolResult.ERROR,
                error=str(e),
            )
    
    async def _handle_list_tasks(self, args: Dict[str, Any]) -> MCPResponse:
        """处理任务列表请求"""
        status_filter = args.get("status")
        
        try:
            tasks = await self._task_manager.list_all()
            
            if status_filter:
                tasks = [t for t in tasks if t.status.value == status_filter]
            
            return MCPResponse(
                status=ToolResult.SUCCESS,
                data={
                    "tasks": [
                        {
                            "id": t.id,
                            "name": t.name,
                            "description": t.description,
                            "status": t.status.value,
                            "step_count": len(t.steps),
                            "version": t.version,
                        }
                        for t in tasks
                    ],
                    "total": len(tasks),
                },
            )
        except Exception as e:
            return MCPResponse(
                status=ToolResult.ERROR,
                error=str(e),
            )
    
    async def _handle_set_fingerprint(self, args: Dict[str, Any]) -> MCPResponse:
        """处理指纹设置请求"""
        fingerprint_id = args.get("fingerprint_id")
        fingerprint_name = args.get("fingerprint_name")
        random_fp = args.get("random", False)
        
        try:
            if random_fp:
                fingerprint = await self._fingerprint_manager.generate_random(
                    f"random_{uuid.uuid4().hex[:8]}"
                )
            elif fingerprint_id:
                fingerprint = await self._fingerprint_manager.load(fingerprint_id)
            elif fingerprint_name:
                fingerprint = await self._fingerprint_manager.load_by_name(fingerprint_name)
            else:
                return MCPResponse(
                    status=ToolResult.ERROR,
                    error="Specify fingerprint_id, fingerprint_name, or set random=true",
                )
            
            # 重新获取浏览器实例并应用指纹
            if self._active_browser:
                await self._browser_pool.release(self._active_browser.instance.id)
            
            self._active_browser = await self._browser_pool.acquire(
                fingerprint_id=fingerprint.id
            )
            self._active_page = await self._active_browser.context.new_page()
            
            return MCPResponse(
                status=ToolResult.SUCCESS,
                data={
                    "fingerprint_id": fingerprint.id,
                    "fingerprint_name": fingerprint.name,
                    "user_agent": fingerprint.user_agent,
                },
            )
        except Exception as e:
            return MCPResponse(
                status=ToolResult.ERROR,
                error=str(e),
            )
    
    async def _handle_get_page_content(self, args: Dict[str, Any]) -> MCPResponse:
        """处理获取页面内容请求"""
        await self._ensure_browser()
        
        format_type = args.get("format", "text")
        selector = args.get("selector")
        
        try:
            if selector:
                element = await self._active_page.query_selector(selector)
                if not element:
                    return MCPResponse(
                        status=ToolResult.ERROR,
                        error=f"Element not found: {selector}",
                        error_code=ErrorCode.ELEMENT_NOT_FOUND.value,
                    )
                
                if format_type == "html":
                    content = await element.inner_html()
                else:
                    content = await element.inner_text()
            else:
                if format_type == "html":
                    content = await self._active_page.content()
                else:
                    content = await self._active_page.inner_text("body")
            
            return MCPResponse(
                status=ToolResult.SUCCESS,
                data={
                    "content": content,
                    "format": format_type,
                    "url": self._active_page.url,
                },
            )
        except Exception as e:
            return MCPResponse(
                status=ToolResult.ERROR,
                error=str(e),
            )
    
    async def _handle_execute_js(self, args: Dict[str, Any]) -> MCPResponse:
        """处理 JavaScript 执行请求"""
        await self._ensure_browser()
        
        script = args["script"]
        js_args = args.get("args", [])
        
        try:
            result = await self._active_page.evaluate(script, js_args)
            
            return MCPResponse(
                status=ToolResult.SUCCESS,
                data={"result": result},
            )
        except Exception as e:
            return MCPResponse(
                status=ToolResult.ERROR,
                error=str(e),
            )
    
    async def _handle_load_session(self, args: Dict[str, Any]) -> MCPResponse:
        """处理加载 Session 请求"""
        await self._ensure_browser()
        
        session_id = args.get("session_id")
        session_name = args.get("session_name")
        
        try:
            if session_id:
                session = await self._session_manager.load(session_id)
            elif session_name:
                session = await self._session_manager.load_by_name(session_name)
            else:
                return MCPResponse(
                    status=ToolResult.ERROR,
                    error="Either 'session_id' or 'session_name' is required",
                )
            
            # 注入 cookies
            await self._session_manager.inject_to_context(
                session,
                self._active_browser.context,
            )
            
            return MCPResponse(
                status=ToolResult.SUCCESS,
                data={
                    "session_id": session.id,
                    "session_name": session.name,
                    "cookie_count": len(session.cookies),
                },
            )
        except Exception as e:
            return MCPResponse(
                status=ToolResult.ERROR,
                error=str(e),
                error_code=ErrorCode.SESSION_NOT_FOUND.value,
            )
    
    async def _handle_save_session(self, args: Dict[str, Any]) -> MCPResponse:
        """处理保存 Session 请求"""
        await self._ensure_browser()
        
        name = args["name"]
        fingerprint_id = args.get("fingerprint_id")
        
        try:
            session = await self._session_manager.create_from_context(
                name,
                self._active_browser.context,
                fingerprint_id=fingerprint_id,
            )
            
            return MCPResponse(
                status=ToolResult.SUCCESS,
                data={
                    "session_id": session.id,
                    "session_name": session.name,
                    "cookie_count": len(session.cookies),
                },
            )
        except Exception as e:
            return MCPResponse(
                status=ToolResult.ERROR,
                error=str(e),
            )
    
    async def _handle_list_sessions(self, args: Dict[str, Any]) -> MCPResponse:
        """处理列出 Session 请求"""
        try:
            sessions = await self._session_manager.list_all()
            
            return MCPResponse(
                status=ToolResult.SUCCESS,
                data={
                    "sessions": [
                        {
                            "id": s.id,
                            "name": s.name,
                            "cookie_count": len(s.cookies),
                            "fingerprint_id": s.fingerprint_id,
                            "created_at": s.created_at,
                            "expires_at": s.expires_at,
                        }
                        for s in sessions
                    ],
                    "total": len(sessions),
                },
            )
        except Exception as e:
            return MCPResponse(
                status=ToolResult.ERROR,
                error=str(e),
            )
    
    async def _handle_scroll(self, args: Dict[str, Any]) -> MCPResponse:
        """处理滚动请求"""
        await self._ensure_browser()
        
        direction = args.get("direction", "down")
        amount = args.get("amount", 300)
        selector = args.get("selector")
        
        try:
            engine = AutomationEngine(self._active_page)
            
            if selector:
                result = await engine.scroll_to_element(selector)
            else:
                result = await engine.scroll(direction=direction, amount=amount)
            
            return MCPResponse(
                status=ToolResult.SUCCESS if result.success else ToolResult.ERROR,
                data={"direction": direction, "amount": amount},
                error=result.error,
            )
        except Exception as e:
            return MCPResponse(
                status=ToolResult.ERROR,
                error=str(e),
            )
    
    async def _handle_hover(self, args: Dict[str, Any]) -> MCPResponse:
        """处理悬停请求"""
        await self._ensure_browser()
        
        selector = await self._get_selector(
            args.get("selector"),
            args.get("nlp_description"),
        )
        timeout = args.get("timeout", 30000)
        
        try:
            engine = AutomationEngine(self._active_page)
            result = await engine.hover(selector, timeout=timeout)
            
            return MCPResponse(
                status=ToolResult.SUCCESS if result.success else ToolResult.ERROR,
                data={"selector": selector},
                error=result.error,
            )
        except Exception as e:
            return MCPResponse(
                status=ToolResult.ERROR,
                error=str(e),
            )
    
    async def run(self) -> None:
        """运行 MCP Server"""
        async with stdio_server() as (read_stream, write_stream):
            await self.server.run(
                read_stream,
                write_stream,
                self.server.create_initialization_options(),
            )


# ============================================================================
# Factory Functions
# ============================================================================

def create_mcp_server(config: Optional[MCPServerConfig] = None) -> PlaywrightMCPServer:
    """创建 MCP Server 实例"""
    return PlaywrightMCPServer(config)


async def run_server(config: Optional[MCPServerConfig] = None) -> None:
    """运行 MCP Server"""
    server = create_mcp_server(config)
    try:
        await server.run()
    finally:
        await server.shutdown()


# ============================================================================
# Entry Point
# ============================================================================

def main():
    """主入口"""
    import argparse
    
    parser = argparse.ArgumentParser(description="Playwright Automation MCP Server")
    parser.add_argument("--host", default="localhost", help="Server host")
    parser.add_argument("--port", type=int, default=8765, help="Server port")
    parser.add_argument("--database", default="automation.db", help="Database path")
    parser.add_argument("--llm-gateway", default="http://localhost:8000", help="LLM Gateway URL")
    parser.add_argument("--max-browsers", type=int, default=5, help="Max concurrent browsers")
    
    args = parser.parse_args()
    
    config = MCPServerConfig(
        host=args.host,
        port=args.port,
        database_path=args.database,
        llm_gateway_url=args.llm_gateway,
        max_concurrent_browsers=args.max_browsers,
    )
    
    asyncio.run(run_server(config))


if __name__ == "__main__":
    main()
