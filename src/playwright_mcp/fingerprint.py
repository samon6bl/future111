"""
Fingerprint Manager for Playwright Automation MCP Server

浏览器指纹管理模块，负责创建、保存、加载和应用浏览器指纹配置。
支持随机指纹生成（User-Agent, WebGL, Canvas, Audio, Fonts）。
"""

from __future__ import annotations

import json
import random
import time
import uuid
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

from playwright_mcp.database import DatabaseManager
from playwright_mcp.models import Fingerprint


# ============================================================================
# User-Agent 数据池
# ============================================================================

# 常见的 Windows User-Agent
WINDOWS_USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:120.0) Gecko/20100101 Firefox/120.0",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 Edg/120.0.0.0",
]

# 常见的 macOS User-Agent
MACOS_USER_AGENTS = [
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Safari/605.1.15",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:121.0) Gecko/20100101 Firefox/121.0",
]

# 常见的 Linux User-Agent
LINUX_USER_AGENTS = [
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Ubuntu; Linux x86_64; rv:121.0) Gecko/20100101 Firefox/121.0",
]

ALL_USER_AGENTS = WINDOWS_USER_AGENTS + MACOS_USER_AGENTS + LINUX_USER_AGENTS


# ============================================================================
# WebGL 数据池
# ============================================================================

WEBGL_CONFIGS = [
    {
        "vendor": "Google Inc. (NVIDIA)",
        "renderer": "ANGLE (NVIDIA, NVIDIA GeForce GTX 1080 Direct3D11 vs_5_0 ps_5_0, D3D11)",
    },
    {
        "vendor": "Google Inc. (NVIDIA)",
        "renderer": "ANGLE (NVIDIA, NVIDIA GeForce RTX 3080 Direct3D11 vs_5_0 ps_5_0, D3D11)",
    },
    {
        "vendor": "Google Inc. (NVIDIA)",
        "renderer": "ANGLE (NVIDIA, NVIDIA GeForce RTX 4090 Direct3D11 vs_5_0 ps_5_0, D3D11)",
    },
    {
        "vendor": "Google Inc. (AMD)",
        "renderer": "ANGLE (AMD, AMD Radeon RX 6800 XT Direct3D11 vs_5_0 ps_5_0, D3D11)",
    },
    {
        "vendor": "Google Inc. (Intel)",
        "renderer": "ANGLE (Intel, Intel(R) UHD Graphics 630 Direct3D11 vs_5_0 ps_5_0, D3D11)",
    },
    {
        "vendor": "Intel Inc.",
        "renderer": "Intel Iris Pro OpenGL Engine",
    },
    {
        "vendor": "Apple Inc.",
        "renderer": "Apple M1",
    },
    {
        "vendor": "Apple Inc.",
        "renderer": "Apple M2",
    },
]


# ============================================================================
# 屏幕分辨率数据池
# ============================================================================

SCREEN_RESOLUTIONS = [
    (1920, 1080),  # Full HD
    (2560, 1440),  # 2K
    (3840, 2160),  # 4K
    (1366, 768),   # Common laptop
    (1536, 864),   # Common laptop
    (1440, 900),   # MacBook
    (2560, 1600),  # MacBook Pro
    (1680, 1050),  # Common desktop
]


# ============================================================================
# 时区数据池
# ============================================================================

TIMEZONES = [
    "Asia/Shanghai",
    "Asia/Tokyo",
    "Asia/Seoul",
    "Asia/Singapore",
    "America/New_York",
    "America/Los_Angeles",
    "America/Chicago",
    "Europe/London",
    "Europe/Paris",
    "Europe/Berlin",
    "Australia/Sydney",
    "UTC",
]


# ============================================================================
# 语言区域数据池
# ============================================================================

LOCALES = [
    "zh-CN",
    "zh-TW",
    "en-US",
    "en-GB",
    "ja-JP",
    "ko-KR",
    "de-DE",
    "fr-FR",
    "es-ES",
    "pt-BR",
]


# ============================================================================
# 字体数据池
# ============================================================================

COMMON_FONTS = [
    "Arial",
    "Arial Black",
    "Calibri",
    "Cambria",
    "Comic Sans MS",
    "Consolas",
    "Courier New",
    "Georgia",
    "Helvetica",
    "Impact",
    "Lucida Console",
    "Microsoft Sans Serif",
    "Palatino Linotype",
    "Segoe UI",
    "Tahoma",
    "Times New Roman",
    "Trebuchet MS",
    "Verdana",
]

CHINESE_FONTS = [
    "Microsoft YaHei",
    "SimHei",
    "SimSun",
    "NSimSun",
    "FangSong",
    "KaiTi",
    "Microsoft JhengHei",
]

MACOS_FONTS = [
    "Helvetica Neue",
    "Lucida Grande",
    "Monaco",
    "Menlo",
    "SF Pro",
    "PingFang SC",
]


# ============================================================================
# Fingerprint Manager Interface
# ============================================================================

class IFingerprintManager(ABC):
    """指纹管理器接口"""
    
    @abstractmethod
    async def create(self, name: str, **kwargs) -> Fingerprint:
        """创建指纹配置"""
        ...
    
    @abstractmethod
    async def generate_random(self, name: str) -> Fingerprint:
        """生成随机指纹"""
        ...
    
    @abstractmethod
    async def load(self, fingerprint_id: str) -> Optional[Fingerprint]:
        """按 ID 加载指纹"""
        ...
    
    @abstractmethod
    async def load_by_name(self, name: str) -> Optional[Fingerprint]:
        """按名称加载指纹"""
        ...
    
    @abstractmethod
    async def save(self, fingerprint: Fingerprint) -> None:
        """保存指纹"""
        ...
    
    @abstractmethod
    async def delete(self, fingerprint_id: str) -> bool:
        """删除指纹"""
        ...
    
    @abstractmethod
    async def list_all(self) -> List[Fingerprint]:
        """列出所有指纹"""
        ...
    
    @abstractmethod
    async def apply_to_browser(self, fingerprint: Fingerprint, browser_context: Any) -> None:
        """将指纹应用到浏览器上下文"""
        ...


# ============================================================================
# Fingerprint Manager Implementation
# ============================================================================

class FingerprintManager(IFingerprintManager):
    """
    指纹管理器实现
    
    负责创建、保存、加载和应用浏览器指纹配置。
    支持随机指纹生成，包括 User-Agent, WebGL, Canvas, Audio, Fonts 等。
    """
    
    def __init__(self, db_manager: DatabaseManager):
        """
        初始化指纹管理器
        
        Args:
            db_manager: 数据库管理器实例
        """
        self.db_manager = db_manager
    
    async def create(
        self,
        name: str,
        user_agent: Optional[str] = None,
        screen_width: int = 1920,
        screen_height: int = 1080,
        color_depth: int = 24,
        timezone: str = "Asia/Shanghai",
        locale: str = "zh-CN",
        webgl_vendor: Optional[str] = None,
        webgl_renderer: Optional[str] = None,
        canvas_noise: float = 0.0001,
        audio_noise: float = 0.0001,
        fonts: Optional[List[str]] = None,
    ) -> Fingerprint:
        """
        创建指纹配置
        
        Args:
            name: 指纹名称
            user_agent: User-Agent 字符串，为 None 时随机选择
            screen_width: 屏幕宽度
            screen_height: 屏幕高度
            color_depth: 颜色深度
            timezone: 时区
            locale: 语言区域
            webgl_vendor: WebGL 厂商，为 None 时随机选择
            webgl_renderer: WebGL 渲染器，为 None 时随机选择
            canvas_noise: Canvas 噪声系数
            audio_noise: Audio 噪声系数
            fonts: 字体列表，为 None 时使用默认字体
            
        Returns:
            Fingerprint: 创建的指纹对象
        """
        # 如果未指定 User-Agent，随机选择一个
        if user_agent is None:
            user_agent = random.choice(ALL_USER_AGENTS)
        
        # 如果未指定 WebGL 配置，随机选择一个
        if webgl_vendor is None or webgl_renderer is None:
            webgl_config = random.choice(WEBGL_CONFIGS)
            webgl_vendor = webgl_vendor or webgl_config["vendor"]
            webgl_renderer = webgl_renderer or webgl_config["renderer"]
        
        # 如果未指定字体，使用默认字体列表
        if fonts is None:
            fonts = COMMON_FONTS[:10]
        
        fingerprint = Fingerprint(
            id=str(uuid.uuid4()),
            name=name,
            user_agent=user_agent,
            screen_width=screen_width,
            screen_height=screen_height,
            color_depth=color_depth,
            timezone=timezone,
            locale=locale,
            webgl_vendor=webgl_vendor,
            webgl_renderer=webgl_renderer,
            canvas_noise=canvas_noise,
            audio_noise=audio_noise,
            fonts=fonts,
            created_at=time.time(),
        )
        
        return fingerprint
    
    async def generate_random(self, name: str) -> Fingerprint:
        """
        生成随机指纹
        
        随机选择 User-Agent、WebGL 配置、屏幕分辨率、时区、语言区域和字体。
        
        Args:
            name: 指纹名称
            
        Returns:
            Fingerprint: 生成的随机指纹对象
        """
        # 随机选择 User-Agent
        user_agent = random.choice(ALL_USER_AGENTS)
        
        # 随机选择 WebGL 配置
        webgl_config = random.choice(WEBGL_CONFIGS)
        
        # 随机选择屏幕分辨率
        screen_width, screen_height = random.choice(SCREEN_RESOLUTIONS)
        
        # 随机选择时区
        timezone = random.choice(TIMEZONES)
        
        # 随机选择语言区域
        locale = random.choice(LOCALES)
        
        # 随机选择字体（从常见字体中随机选择 8-15 个）
        num_fonts = random.randint(8, 15)
        all_fonts = COMMON_FONTS + CHINESE_FONTS
        fonts = random.sample(all_fonts, min(num_fonts, len(all_fonts)))
        
        # 随机生成噪声系数
        canvas_noise = random.uniform(0.00001, 0.001)
        audio_noise = random.uniform(0.00001, 0.001)
        
        fingerprint = Fingerprint(
            id=str(uuid.uuid4()),
            name=name,
            user_agent=user_agent,
            screen_width=screen_width,
            screen_height=screen_height,
            color_depth=random.choice([24, 32]),
            timezone=timezone,
            locale=locale,
            webgl_vendor=webgl_config["vendor"],
            webgl_renderer=webgl_config["renderer"],
            canvas_noise=canvas_noise,
            audio_noise=audio_noise,
            fonts=fonts,
            created_at=time.time(),
        )
        
        return fingerprint
    
    async def load(self, fingerprint_id: str) -> Optional[Fingerprint]:
        """
        按 ID 加载指纹
        
        Args:
            fingerprint_id: 指纹 ID
            
        Returns:
            Optional[Fingerprint]: 指纹对象，不存在返回 None
        """
        row = self.db_manager.fetch_one(
            "SELECT * FROM fingerprints WHERE id = ?",
            (fingerprint_id,)
        )
        
        if row is None:
            return None
        
        return self._row_to_fingerprint(row)
    
    async def load_by_name(self, name: str) -> Optional[Fingerprint]:
        """
        按名称加载指纹
        
        Args:
            name: 指纹名称
            
        Returns:
            Optional[Fingerprint]: 指纹对象，不存在返回 None
        """
        row = self.db_manager.fetch_one(
            "SELECT * FROM fingerprints WHERE name = ?",
            (name,)
        )
        
        if row is None:
            return None
        
        return self._row_to_fingerprint(row)
    
    async def save(self, fingerprint: Fingerprint) -> None:
        """
        保存指纹到数据库
        
        Args:
            fingerprint: 指纹对象
        """
        with self.db_manager.get_cursor() as cursor:
            cursor.execute(
                """
                INSERT OR REPLACE INTO fingerprints 
                (id, name, user_agent, screen_width, screen_height, color_depth, 
                 timezone, locale, webgl_vendor, webgl_renderer, canvas_noise, 
                 audio_noise, fonts, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    fingerprint.id,
                    fingerprint.name,
                    fingerprint.user_agent,
                    fingerprint.screen_width,
                    fingerprint.screen_height,
                    fingerprint.color_depth,
                    fingerprint.timezone,
                    fingerprint.locale,
                    fingerprint.webgl_vendor,
                    fingerprint.webgl_renderer,
                    fingerprint.canvas_noise,
                    fingerprint.audio_noise,
                    json.dumps(fingerprint.fonts, ensure_ascii=False),
                    fingerprint.created_at,
                )
            )
    
    async def delete(self, fingerprint_id: str) -> bool:
        """
        删除指纹
        
        Args:
            fingerprint_id: 指纹 ID
            
        Returns:
            bool: 是否删除成功
        """
        with self.db_manager.get_cursor() as cursor:
            cursor.execute(
                "DELETE FROM fingerprints WHERE id = ?",
                (fingerprint_id,)
            )
            return cursor.rowcount > 0
    
    async def list_all(self) -> List[Fingerprint]:
        """
        列出所有指纹
        
        Returns:
            List[Fingerprint]: 指纹列表
        """
        rows = self.db_manager.fetch_all(
            "SELECT * FROM fingerprints ORDER BY created_at DESC"
        )
        
        return [self._row_to_fingerprint(row) for row in rows]
    
    async def apply_to_browser(self, fingerprint: Fingerprint, browser_context: Any) -> None:
        """
        将指纹应用到浏览器上下文
        
        通过注入 JavaScript 脚本来修改浏览器指纹特征。
        
        Args:
            fingerprint: 指纹对象
            browser_context: Playwright 浏览器上下文
        """
        # 构建指纹注入脚本
        script = self._build_fingerprint_script(fingerprint)
        
        # 在每个新页面加载前注入脚本
        await browser_context.add_init_script(script)
    
    def _row_to_fingerprint(self, row) -> Fingerprint:
        """
        将数据库行转换为 Fingerprint 对象
        
        Args:
            row: 数据库行
            
        Returns:
            Fingerprint: 指纹对象
        """
        return Fingerprint(
            id=row["id"],
            name=row["name"],
            user_agent=row["user_agent"],
            screen_width=row["screen_width"],
            screen_height=row["screen_height"],
            color_depth=row["color_depth"],
            timezone=row["timezone"],
            locale=row["locale"],
            webgl_vendor=row["webgl_vendor"] or "",
            webgl_renderer=row["webgl_renderer"] or "",
            canvas_noise=row["canvas_noise"],
            audio_noise=row["audio_noise"],
            fonts=json.loads(row["fonts"]) if row["fonts"] else [],
            created_at=row["created_at"],
        )
    
    def _build_fingerprint_script(self, fingerprint: Fingerprint) -> str:
        """
        构建指纹注入脚本
        
        Args:
            fingerprint: 指纹对象
            
        Returns:
            str: JavaScript 脚本
        """
        fonts_json = json.dumps(fingerprint.fonts)
        
        script = f"""
        (function() {{
            // Override screen properties
            Object.defineProperty(window.screen, 'width', {{
                get: function() {{ return {fingerprint.screen_width}; }}
            }});
            Object.defineProperty(window.screen, 'height', {{
                get: function() {{ return {fingerprint.screen_height}; }}
            }});
            Object.defineProperty(window.screen, 'availWidth', {{
                get: function() {{ return {fingerprint.screen_width}; }}
            }});
            Object.defineProperty(window.screen, 'availHeight', {{
                get: function() {{ return {fingerprint.screen_height - 40}; }}
            }});
            Object.defineProperty(window.screen, 'colorDepth', {{
                get: function() {{ return {fingerprint.color_depth}; }}
            }});
            Object.defineProperty(window.screen, 'pixelDepth', {{
                get: function() {{ return {fingerprint.color_depth}; }}
            }});
            
            // Override WebGL
            const getParameterOriginal = WebGLRenderingContext.prototype.getParameter;
            WebGLRenderingContext.prototype.getParameter = function(parameter) {{
                if (parameter === 37445) {{ // UNMASKED_VENDOR_WEBGL
                    return '{fingerprint.webgl_vendor}';
                }}
                if (parameter === 37446) {{ // UNMASKED_RENDERER_WEBGL
                    return '{fingerprint.webgl_renderer}';
                }}
                return getParameterOriginal.call(this, parameter);
            }};
            
            // Override WebGL2
            if (typeof WebGL2RenderingContext !== 'undefined') {{
                const getParameter2Original = WebGL2RenderingContext.prototype.getParameter;
                WebGL2RenderingContext.prototype.getParameter = function(parameter) {{
                    if (parameter === 37445) {{
                        return '{fingerprint.webgl_vendor}';
                    }}
                    if (parameter === 37446) {{
                        return '{fingerprint.webgl_renderer}';
                    }}
                    return getParameter2Original.call(this, parameter);
                }};
            }}
            
            // Add canvas noise
            const canvasNoise = {fingerprint.canvas_noise};
            const toDataURLOriginal = HTMLCanvasElement.prototype.toDataURL;
            HTMLCanvasElement.prototype.toDataURL = function(type) {{
                if (canvasNoise > 0) {{
                    const ctx = this.getContext('2d');
                    if (ctx) {{
                        const imageData = ctx.getImageData(0, 0, this.width, this.height);
                        const data = imageData.data;
                        for (let i = 0; i < data.length; i += 4) {{
                            data[i] = Math.min(255, Math.max(0, data[i] + Math.floor((Math.random() - 0.5) * canvasNoise * 255)));
                            data[i + 1] = Math.min(255, Math.max(0, data[i + 1] + Math.floor((Math.random() - 0.5) * canvasNoise * 255)));
                            data[i + 2] = Math.min(255, Math.max(0, data[i + 2] + Math.floor((Math.random() - 0.5) * canvasNoise * 255)));
                        }}
                        ctx.putImageData(imageData, 0, 0);
                    }}
                }}
                return toDataURLOriginal.apply(this, arguments);
            }};
            
            // Add audio noise
            const audioNoise = {fingerprint.audio_noise};
            if (typeof AudioContext !== 'undefined') {{
                const createOscillatorOriginal = AudioContext.prototype.createOscillator;
                AudioContext.prototype.createOscillator = function() {{
                    const oscillator = createOscillatorOriginal.call(this);
                    const originalFrequency = oscillator.frequency.value;
                    oscillator.frequency.value = originalFrequency * (1 + (Math.random() - 0.5) * audioNoise);
                    return oscillator;
                }};
            }}
            
            // Override timezone
            const originalDateTimeFormat = Intl.DateTimeFormat;
            Intl.DateTimeFormat = function(locales, options) {{
                options = options || {{}};
                options.timeZone = '{fingerprint.timezone}';
                return new originalDateTimeFormat(locales, options);
            }};
            Intl.DateTimeFormat.prototype = originalDateTimeFormat.prototype;
            
            // Override language
            Object.defineProperty(navigator, 'language', {{
                get: function() {{ return '{fingerprint.locale}'; }}
            }});
            Object.defineProperty(navigator, 'languages', {{
                get: function() {{ return ['{fingerprint.locale}', '{fingerprint.locale.split("-")[0]}']; }}
            }});
            
            // Override fonts (basic detection prevention)
            const fonts = {fonts_json};
            // Note: Full font fingerprint spoofing requires more complex implementation
            
        }})();
        """
        
        return script
