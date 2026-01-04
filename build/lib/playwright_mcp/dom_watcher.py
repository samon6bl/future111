"""
DOM Watcher for Playwright Automation MCP Server

实现 DOM 变化监听器，使用 MutationObserver 高效监控页面元素的
新增、修改、删除等变化。支持选择器过滤和超时等待。
"""

from __future__ import annotations

import asyncio
import json
import time
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Set

from playwright_mcp.models import DOMChange, DOMChangeType, WatchConfig


# JavaScript code for MutationObserver
MUTATION_OBSERVER_JS = """
(config) => {
    return new Promise((resolve, reject) => {
        const changes = [];
        const containerSelector = config.container_selector;
        const filterSelector = config.filter_selector;
        const watchAttributes = config.watch_attributes;
        const watchText = config.watch_text;
        const watchChildren = config.watch_children;
        const timeout = config.timeout;
        
        const container = document.querySelector(containerSelector);
        if (!container) {
            reject(new Error(`Container not found: ${containerSelector}`));
            return;
        }
        
        // Helper to get a unique selector for an element
        function getSelector(element) {
            if (!element || element === document) return '';
            if (element.id) return '#' + element.id;
            
            let path = [];
            while (element && element.nodeType === Node.ELEMENT_NODE) {
                let selector = element.nodeName.toLowerCase();
                if (element.id) {
                    selector = '#' + element.id;
                    path.unshift(selector);
                    break;
                } else if (element.className && typeof element.className === 'string') {
                    const classes = element.className.trim().split(/\\s+/).filter(c => c);
                    if (classes.length > 0) {
                        selector += '.' + classes.slice(0, 2).join('.');
                    }
                }
                
                // Add nth-child if needed for uniqueness
                const parent = element.parentNode;
                if (parent) {
                    const siblings = Array.from(parent.children).filter(
                        c => c.nodeName === element.nodeName
                    );
                    if (siblings.length > 1) {
                        const index = siblings.indexOf(element) + 1;
                        selector += `:nth-child(${index})`;
                    }
                }
                
                path.unshift(selector);
                element = element.parentNode;
            }
            return path.join(' > ');
        }
        
        // Check if element matches filter
        function matchesFilter(element) {
            if (!filterSelector) return true;
            if (!element || element.nodeType !== Node.ELEMENT_NODE) return false;
            try {
                return element.matches(filterSelector) || 
                       element.querySelector(filterSelector) !== null;
            } catch (e) {
                return false;
            }
        }
        
        const observer = new MutationObserver((mutations) => {
            for (const mutation of mutations) {
                const target = mutation.target;
                
                if (mutation.type === 'childList') {
                    // Handle added nodes
                    if (watchChildren) {
                        for (const node of mutation.addedNodes) {
                            if (node.nodeType === Node.ELEMENT_NODE && matchesFilter(node)) {
                                changes.push({
                                    type: 'added',
                                    selector: getSelector(node),
                                    old_value: null,
                                    new_value: node.outerHTML.substring(0, 500),
                                    timestamp: Date.now() / 1000
                                });
                            }
                        }
                        
                        // Handle removed nodes
                        for (const node of mutation.removedNodes) {
                            if (node.nodeType === Node.ELEMENT_NODE && matchesFilter(node)) {
                                changes.push({
                                    type: 'removed',
                                    selector: getSelector(target),
                                    old_value: node.outerHTML.substring(0, 500),
                                    new_value: null,
                                    timestamp: Date.now() / 1000
                                });
                            }
                        }
                    }
                } else if (mutation.type === 'attributes' && watchAttributes) {
                    if (matchesFilter(target)) {
                        changes.push({
                            type: 'attribute',
                            selector: getSelector(target),
                            old_value: mutation.oldValue,
                            new_value: target.getAttribute(mutation.attributeName),
                            timestamp: Date.now() / 1000
                        });
                    }
                } else if (mutation.type === 'characterData' && watchText) {
                    const parent = target.parentNode;
                    if (parent && matchesFilter(parent)) {
                        changes.push({
                            type: 'text',
                            selector: getSelector(parent),
                            old_value: mutation.oldValue,
                            new_value: target.textContent,
                            timestamp: Date.now() / 1000
                        });
                    }
                }
            }
        });
        
        const observerConfig = {
            childList: watchChildren,
            attributes: watchAttributes,
            characterData: watchText,
            subtree: true,
            attributeOldValue: watchAttributes,
            characterDataOldValue: watchText
        };
        
        observer.observe(container, observerConfig);
        
        // Set timeout
        setTimeout(() => {
            observer.disconnect();
            resolve(changes);
        }, timeout);
    });
}
"""

# JavaScript for waiting for a specific change
WAIT_FOR_CHANGE_JS = """
(config) => {
    return new Promise((resolve, reject) => {
        const containerSelector = config.container_selector;
        const filterSelector = config.filter_selector;
        const watchAttributes = config.watch_attributes;
        const watchText = config.watch_text;
        const watchChildren = config.watch_children;
        const timeout = config.timeout;
        
        const container = document.querySelector(containerSelector);
        if (!container) {
            reject(new Error(`Container not found: ${containerSelector}`));
            return;
        }
        
        // Helper to get a unique selector for an element
        function getSelector(element) {
            if (!element || element === document) return '';
            if (element.id) return '#' + element.id;
            
            let path = [];
            while (element && element.nodeType === Node.ELEMENT_NODE) {
                let selector = element.nodeName.toLowerCase();
                if (element.id) {
                    selector = '#' + element.id;
                    path.unshift(selector);
                    break;
                } else if (element.className && typeof element.className === 'string') {
                    const classes = element.className.trim().split(/\\s+/).filter(c => c);
                    if (classes.length > 0) {
                        selector += '.' + classes.slice(0, 2).join('.');
                    }
                }
                
                const parent = element.parentNode;
                if (parent) {
                    const siblings = Array.from(parent.children).filter(
                        c => c.nodeName === element.nodeName
                    );
                    if (siblings.length > 1) {
                        const index = siblings.indexOf(element) + 1;
                        selector += `:nth-child(${index})`;
                    }
                }
                
                path.unshift(selector);
                element = element.parentNode;
            }
            return path.join(' > ');
        }
        
        // Check if element matches filter
        function matchesFilter(element) {
            if (!filterSelector) return true;
            if (!element || element.nodeType !== Node.ELEMENT_NODE) return false;
            try {
                return element.matches(filterSelector) || 
                       element.querySelector(filterSelector) !== null;
            } catch (e) {
                return false;
            }
        }
        
        let resolved = false;
        
        const observer = new MutationObserver((mutations) => {
            if (resolved) return;
            
            for (const mutation of mutations) {
                const target = mutation.target;
                let change = null;
                
                if (mutation.type === 'childList' && watchChildren) {
                    for (const node of mutation.addedNodes) {
                        if (node.nodeType === Node.ELEMENT_NODE && matchesFilter(node)) {
                            change = {
                                type: 'added',
                                selector: getSelector(node),
                                old_value: null,
                                new_value: node.outerHTML.substring(0, 500),
                                timestamp: Date.now() / 1000
                            };
                            break;
                        }
                    }
                    if (!change) {
                        for (const node of mutation.removedNodes) {
                            if (node.nodeType === Node.ELEMENT_NODE && matchesFilter(node)) {
                                change = {
                                    type: 'removed',
                                    selector: getSelector(target),
                                    old_value: node.outerHTML.substring(0, 500),
                                    new_value: null,
                                    timestamp: Date.now() / 1000
                                };
                                break;
                            }
                        }
                    }
                } else if (mutation.type === 'attributes' && watchAttributes) {
                    if (matchesFilter(target)) {
                        change = {
                            type: 'attribute',
                            selector: getSelector(target),
                            old_value: mutation.oldValue,
                            new_value: target.getAttribute(mutation.attributeName),
                            timestamp: Date.now() / 1000
                        };
                    }
                } else if (mutation.type === 'characterData' && watchText) {
                    const parent = target.parentNode;
                    if (parent && matchesFilter(parent)) {
                        change = {
                            type: 'text',
                            selector: getSelector(parent),
                            old_value: mutation.oldValue,
                            new_value: target.textContent,
                            timestamp: Date.now() / 1000
                        };
                    }
                }
                
                if (change) {
                    resolved = true;
                    observer.disconnect();
                    resolve(change);
                    return;
                }
            }
        });
        
        const observerConfig = {
            childList: watchChildren,
            attributes: watchAttributes,
            characterData: watchText,
            subtree: true,
            attributeOldValue: watchAttributes,
            characterDataOldValue: watchText
        };
        
        observer.observe(container, observerConfig);
        
        // Set timeout
        setTimeout(() => {
            if (!resolved) {
                resolved = true;
                observer.disconnect();
                resolve(null);  // Return null on timeout
            }
        }, timeout);
    });
}
"""


@dataclass
class WatchHandle:
    """监听句柄，用于管理活跃的监听任务"""
    id: str
    config: WatchConfig
    page: Any
    task: Optional[asyncio.Task] = None
    changes: List[DOMChange] = field(default_factory=list)
    is_active: bool = True
    created_at: float = field(default_factory=time.time)


class IDOMWatcher(ABC):
    """DOM 监听器接口"""
    
    @abstractmethod
    async def watch(
        self, 
        page: Any, 
        config: WatchConfig, 
        callback: Optional[Callable[[DOMChange], None]] = None
    ) -> str:
        """
        开始监听 DOM 变化
        
        Args:
            page: Playwright page 对象
            config: 监听配置
            callback: 变化回调函数（可选）
            
        Returns:
            监听句柄 ID
        """
        ...
    
    @abstractmethod
    async def wait_for_change(
        self, 
        page: Any, 
        config: WatchConfig
    ) -> Optional[DOMChange]:
        """
        等待特定的 DOM 变化
        
        Args:
            page: Playwright page 对象
            config: 监听配置
            
        Returns:
            第一个检测到的变化，超时返回 None
        """
        ...
    
    @abstractmethod
    async def stop(self, watch_id: str) -> None:
        """
        停止监听
        
        Args:
            watch_id: 监听句柄 ID
        """
        ...
    
    @abstractmethod
    async def get_changes(self, watch_id: str) -> List[DOMChange]:
        """
        获取已收集的变化
        
        Args:
            watch_id: 监听句柄 ID
            
        Returns:
            变化列表
        """
        ...


class DOMWatcher(IDOMWatcher):
    """
    DOM 监听器实现
    
    使用 MutationObserver 高效监控 DOM 变化，支持：
    - 元素新增/删除监听
    - 属性变化监听
    - 文本内容变化监听
    - 选择器过滤
    - 超时控制
    """
    
    def __init__(self):
        """初始化 DOM 监听器"""
        self._watches: Dict[str, WatchHandle] = {}
    
    async def watch(
        self, 
        page: Any, 
        config: WatchConfig, 
        callback: Optional[Callable[[DOMChange], None]] = None
    ) -> str:
        """
        开始监听 DOM 变化
        
        使用 MutationObserver 在指定容器内监听变化。
        
        Args:
            page: Playwright page 对象
            config: 监听配置
            callback: 变化回调函数（可选）
            
        Returns:
            监听句柄 ID
        """
        watch_id = str(uuid.uuid4())
        
        handle = WatchHandle(
            id=watch_id,
            config=config,
            page=page,
        )
        
        self._watches[watch_id] = handle
        
        # 启动异步监听任务
        async def watch_task():
            try:
                js_config = {
                    "container_selector": config.container_selector,
                    "filter_selector": config.filter_selector,
                    "watch_attributes": config.watch_attributes,
                    "watch_text": config.watch_text,
                    "watch_children": config.watch_children,
                    "timeout": config.timeout,
                }
                
                # 执行 JavaScript 监听
                changes_data = await page.evaluate(MUTATION_OBSERVER_JS, js_config)
                
                # 转换为 DOMChange 对象
                for change_data in changes_data:
                    change = self._parse_change(change_data)
                    handle.changes.append(change)
                    
                    # 调用回调
                    if callback:
                        callback(change)
                
            except Exception as e:
                # 记录错误但不中断
                pass
            finally:
                handle.is_active = False
        
        handle.task = asyncio.create_task(watch_task())
        
        return watch_id
    
    async def wait_for_change(
        self, 
        page: Any, 
        config: WatchConfig
    ) -> Optional[DOMChange]:
        """
        等待特定的 DOM 变化
        
        阻塞直到检测到第一个匹配的变化或超时。
        
        Args:
            page: Playwright page 对象
            config: 监听配置
            
        Returns:
            第一个检测到的变化，超时返回 None
        """
        try:
            js_config = {
                "container_selector": config.container_selector,
                "filter_selector": config.filter_selector,
                "watch_attributes": config.watch_attributes,
                "watch_text": config.watch_text,
                "watch_children": config.watch_children,
                "timeout": config.timeout,
            }
            
            # 执行 JavaScript 等待
            change_data = await page.evaluate(WAIT_FOR_CHANGE_JS, js_config)
            
            if change_data:
                return self._parse_change(change_data)
            
            return None
            
        except Exception as e:
            return None
    
    async def stop(self, watch_id: str) -> None:
        """
        停止监听
        
        Args:
            watch_id: 监听句柄 ID
        """
        if watch_id not in self._watches:
            return
        
        handle = self._watches[watch_id]
        handle.is_active = False
        
        # 取消任务
        if handle.task and not handle.task.done():
            handle.task.cancel()
            try:
                await handle.task
            except asyncio.CancelledError:
                pass
        
        # 从字典中移除
        del self._watches[watch_id]
    
    async def get_changes(self, watch_id: str) -> List[DOMChange]:
        """
        获取已收集的变化
        
        Args:
            watch_id: 监听句柄 ID
            
        Returns:
            变化列表
        """
        if watch_id not in self._watches:
            return []
        
        return list(self._watches[watch_id].changes)
    
    def is_watching(self, watch_id: str) -> bool:
        """
        检查是否正在监听
        
        Args:
            watch_id: 监听句柄 ID
            
        Returns:
            是否正在监听
        """
        if watch_id not in self._watches:
            return False
        return self._watches[watch_id].is_active
    
    def get_active_watches(self) -> List[str]:
        """
        获取所有活跃的监听 ID
        
        Returns:
            活跃监听 ID 列表
        """
        return [
            watch_id 
            for watch_id, handle in self._watches.items() 
            if handle.is_active
        ]
    
    async def stop_all(self) -> None:
        """停止所有监听"""
        watch_ids = list(self._watches.keys())
        for watch_id in watch_ids:
            await self.stop(watch_id)
    
    def _parse_change(self, change_data: Dict[str, Any]) -> DOMChange:
        """
        解析变化数据为 DOMChange 对象
        
        Args:
            change_data: JavaScript 返回的变化数据
            
        Returns:
            DOMChange 对象
        """
        change_type_map = {
            "added": DOMChangeType.ADDED,
            "removed": DOMChangeType.REMOVED,
            "attribute": DOMChangeType.ATTRIBUTE,
            "text": DOMChangeType.TEXT,
        }
        
        return DOMChange(
            type=change_type_map.get(change_data["type"], DOMChangeType.ATTRIBUTE),
            selector=change_data.get("selector", ""),
            old_value=change_data.get("old_value"),
            new_value=change_data.get("new_value"),
            timestamp=change_data.get("timestamp", time.time()),
        )


def create_watch_config(
    container_selector: str,
    filter_selector: Optional[str] = None,
    watch_attributes: bool = True,
    watch_text: bool = True,
    watch_children: bool = True,
    timeout: int = 30000,
) -> WatchConfig:
    """
    创建监听配置的便捷函数
    
    Args:
        container_selector: 容器选择器
        filter_selector: 过滤选择器（可选）
        watch_attributes: 是否监听属性变化
        watch_text: 是否监听文本变化
        watch_children: 是否监听子元素变化
        timeout: 超时时间（毫秒）
        
    Returns:
        WatchConfig 对象
    """
    return WatchConfig(
        container_selector=container_selector,
        filter_selector=filter_selector,
        watch_attributes=watch_attributes,
        watch_text=watch_text,
        watch_children=watch_children,
        timeout=timeout,
    )
