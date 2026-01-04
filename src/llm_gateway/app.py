"""
LiteLLM Gateway FastAPI 应用

组装所有组件，注册中间件和路由，配置 CORS。
"""

from __future__ import annotations

import logging
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from llm_gateway.auth import APIKeyManager
from llm_gateway.config import ConfigManager, ConfigError
from llm_gateway.database import DatabaseManager, get_database
from llm_gateway.errors import register_error_handlers
from llm_gateway.llm_service import LLMService
from llm_gateway.middleware import (
    AuthMiddleware,
    LoggingMiddleware,
    RateLimitMiddleware,
    setup_logging,
)
from llm_gateway.models import GatewayConfig
from llm_gateway.proxy import ProxyManager
from llm_gateway.rate_limiter import RateLimiter
from llm_gateway.router import ModelRouter
from llm_gateway.routers import (
    admin_router,
    anthropic_router,
    health_router,
    openai_router,
)
from llm_gateway.usage import UsageTracker


logger = logging.getLogger(__name__)


# 应用版本
VERSION = "0.1.0"


def create_app(
    config: Optional[GatewayConfig] = None,
    config_path: Optional[str] = None,
) -> FastAPI:
    """创建 FastAPI 应用
    
    Args:
        config: 网关配置，如果为 None 则从 config_path 加载
        config_path: 配置文件路径
        
    Returns:
        FastAPI 应用实例
    """
    # 加载配置
    if config is None:
        config_manager = ConfigManager()
        if config_path:
            config = config_manager.load(config_path)
        else:
            config = config_manager.load()
    
    # 设置日志
    setup_logging(log_level=config.log_level)
    
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        """应用生命周期管理"""
        logger.info(f"Starting LiteLLM Gateway v{VERSION}")
        
        # 初始化数据库
        db_manager = get_database(config.db_path)
        db_manager.initialize()
        app.state.db_manager = db_manager
        
        # 初始化 API 密钥管理器
        api_key_manager = APIKeyManager(db=db_manager)
        app.state.api_key_manager = api_key_manager
        
        # 初始化代理管理器
        proxy_manager = ProxyManager(config=config)
        app.state.proxy_manager = proxy_manager
        
        # 初始化模型路由器
        model_router = ModelRouter(config=config)
        app.state.model_router = model_router
        
        # 初始化 LLM 服务
        llm_service = LLMService(
            config=config,
            router=model_router,
            proxy_manager=proxy_manager,
        )
        app.state.llm_service = llm_service
        
        # 初始化速率限制器
        rate_limiter = RateLimiter(default_limits=config.default_rate_limits)
        app.state.rate_limiter = rate_limiter
        
        # 初始化使用量追踪器
        usage_tracker = UsageTracker(db=db_manager)
        app.state.usage_tracker = usage_tracker
        
        # 存储配置和启动时间
        app.state.config = config
        app.state.start_time = time.time()
        app.state.version = VERSION
        
        logger.info(f"Gateway initialized with {len(config.backends)} backends")
        logger.info(f"Listening on {config.host}:{config.port}")
        
        yield
        
        # 清理资源
        logger.info("Shutting down LiteLLM Gateway")
        
        # 关闭 HTTP 客户端
        for client in llm_service._async_clients.values():
            await client.aclose()
        for client in llm_service._sync_clients.values():
            client.close()
        
        # 关闭数据库连接
        db_manager.close()
    
    # 创建 FastAPI 应用
    app = FastAPI(
        title="LiteLLM Gateway",
        description="LLM API 网关服务，提供 OpenAI 和 Anthropic 兼容的 API 端点",
        version=VERSION,
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )
    
    # 存储配置供中间件使用
    app.state.config = config
    
    # 配置 CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],  # 生产环境应限制来源
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=[
            "X-Request-ID",
            "X-RateLimit-Limit-Requests",
            "X-RateLimit-Remaining-Requests",
            "X-RateLimit-Reset-Requests",
            "X-RateLimit-Limit-Tokens",
            "X-RateLimit-Remaining-Tokens",
            "X-RateLimit-Reset-Tokens",
        ],
    )
    
    # 注册中间件（顺序很重要：后添加的先执行）
    # 1. 日志中间件（最外层）
    app.add_middleware(
        LoggingMiddleware,
        log_level=config.log_level,
        exclude_paths=["/health", "/metrics", "/docs", "/openapi.json", "/redoc"],
    )
    
    # 注册路由
    app.include_router(health_router)  # 健康检查（不需要认证）
    app.include_router(openai_router)  # OpenAI 兼容端点
    app.include_router(anthropic_router)  # Anthropic 兼容端点
    app.include_router(admin_router)  # 管理端点
    
    # 注册错误处理器
    register_error_handlers(app)
    
    return app


def create_app_with_middleware(
    config: Optional[GatewayConfig] = None,
    config_path: Optional[str] = None,
) -> FastAPI:
    """创建带完整中间件的 FastAPI 应用
    
    包含认证和速率限制中间件。
    
    Args:
        config: 网关配置
        config_path: 配置文件路径
        
    Returns:
        FastAPI 应用实例
    """
    # 加载配置
    if config is None:
        config_manager = ConfigManager()
        if config_path:
            config = config_manager.load(config_path)
        else:
            config = config_manager.load()
    
    # 设置日志
    setup_logging(log_level=config.log_level)
    
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        """应用生命周期管理"""
        logger.info(f"Starting LiteLLM Gateway v{VERSION}")
        
        # 初始化数据库
        db_manager = get_database(config.db_path)
        db_manager.initialize()
        app.state.db_manager = db_manager
        
        # 初始化 API 密钥管理器
        api_key_manager = APIKeyManager(db=db_manager)
        app.state.api_key_manager = api_key_manager
        
        # 初始化代理管理器
        proxy_manager = ProxyManager(config=config)
        app.state.proxy_manager = proxy_manager
        
        # 初始化模型路由器
        model_router = ModelRouter(config=config)
        app.state.model_router = model_router
        
        # 初始化 LLM 服务
        llm_service = LLMService(
            config=config,
            router=model_router,
            proxy_manager=proxy_manager,
        )
        app.state.llm_service = llm_service
        
        # 初始化速率限制器
        rate_limiter = RateLimiter(default_limits=config.default_rate_limits)
        app.state.rate_limiter = rate_limiter
        
        # 初始化使用量追踪器
        usage_tracker = UsageTracker(db=db_manager)
        app.state.usage_tracker = usage_tracker
        
        # 存储配置和启动时间
        app.state.config = config
        app.state.start_time = time.time()
        app.state.version = VERSION
        
        logger.info(f"Gateway initialized with {len(config.backends)} backends")
        logger.info(f"Listening on {config.host}:{config.port}")
        
        yield
        
        # 清理资源
        logger.info("Shutting down LiteLLM Gateway")
        
        for client in llm_service._async_clients.values():
            await client.aclose()
        for client in llm_service._sync_clients.values():
            client.close()
        
        db_manager.close()
    
    # 创建 FastAPI 应用
    app = FastAPI(
        title="LiteLLM Gateway",
        description="LLM API 网关服务，提供 OpenAI 和 Anthropic 兼容的 API 端点",
        version=VERSION,
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )
    
    # 存储配置
    app.state.config = config
    
    # 配置 CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=[
            "X-Request-ID",
            "X-RateLimit-Limit-Requests",
            "X-RateLimit-Remaining-Requests",
            "X-RateLimit-Reset-Requests",
            "X-RateLimit-Limit-Tokens",
            "X-RateLimit-Remaining-Tokens",
            "X-RateLimit-Reset-Tokens",
        ],
    )
    
    # 注册中间件（顺序：后添加的先执行）
    # 1. 日志中间件（最外层）
    app.add_middleware(
        LoggingMiddleware,
        log_level=config.log_level,
        exclude_paths=["/health", "/metrics", "/docs", "/openapi.json", "/redoc"],
    )
    
    # 注册路由
    app.include_router(health_router)
    app.include_router(openai_router)
    app.include_router(anthropic_router)
    app.include_router(admin_router)
    
    # 注册错误处理器
    register_error_handlers(app)
    
    return app


# 默认应用实例（用于 uvicorn 直接运行）
app: Optional[FastAPI] = None


def get_app() -> FastAPI:
    """获取或创建应用实例
    
    从环境变量 LLM_GATEWAY_CONFIG 读取配置文件路径。
    
    Returns:
        FastAPI 应用实例
    """
    global app
    if app is None:
        config_path = os.environ.get("LLM_GATEWAY_CONFIG")
        app = create_app(config_path=config_path)
    return app
