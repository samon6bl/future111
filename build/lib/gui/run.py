#!/usr/bin/env python
"""
VBT Backtest GUI - 启动脚本

提供命令行启动支持，可配置端口和主机地址。

使用方式:
    # 默认启动（端口 2718）
    python -m gui.run
    
    # 指定端口
    python -m gui.run --port 8080
    
    # 指定主机和端口
    python -m gui.run --host 0.0.0.0 --port 8080
    
    # 使用 marimo 直接运行
    marimo run src/gui/main.py --port 8080
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path


def get_default_config():
    """获取默认配置"""
    try:
        from gui.utils.config import load_config
        config = load_config()
        return config.host, config.port
    except ImportError:
        return "127.0.0.1", 2718


def detect_database():
    """检测数据库"""
    try:
        from gui.app import detect_database as _detect_database
        from gui.utils.config import load_config
        config = load_config()
        return _detect_database(config)
    except ImportError:
        return False, "factors.db"


def check_dependencies():
    """检查依赖是否安装"""
    missing = []
    
    try:
        import marimo
    except ImportError:
        missing.append("marimo")
    
    try:
        import pandas
    except ImportError:
        missing.append("pandas")
    
    try:
        import plotly
    except ImportError:
        missing.append("plotly")
    
    return missing


def print_startup_info(host: str, port: int, db_exists: bool, db_path: str):
    """打印启动信息"""
    print("=" * 60)
    print("  📊 VBT Backtest GUI")
    print("=" * 60)
    print()
    print(f"  🌐 地址: http://{host}:{port}")
    print()
    if db_exists:
        print(f"  ✅ 数据库: {db_path}")
    else:
        print(f"  ⚠️  数据库未找到: {db_path}")
        print("     首次运行时将自动创建")
    print()
    print("  💡 提示:")
    print("     - 按 Ctrl+C 停止服务")
    print("     - 使用 --help 查看更多选项")
    print()
    print("=" * 60)
    print()


def main():
    """主入口函数"""
    # 获取默认配置
    default_host, default_port = get_default_config()
    
    # 解析命令行参数
    parser = argparse.ArgumentParser(
        description="VBT Backtest GUI - 量化回测可视化工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python -m gui.run                    # 使用默认配置启动
  python -m gui.run --port 8080        # 指定端口
  python -m gui.run --host 0.0.0.0     # 允许外部访问
  python -m gui.run --edit             # 以编辑模式启动
        """,
    )
    
    parser.add_argument(
        "--host",
        type=str,
        default=default_host,
        help=f"主机地址 (默认: {default_host})",
    )
    
    parser.add_argument(
        "--port",
        type=int,
        default=default_port,
        help=f"端口号 (默认: {default_port})",
    )
    
    parser.add_argument(
        "--edit",
        action="store_true",
        help="以编辑模式启动 (marimo edit)",
    )
    
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="不自动打开浏览器",
    )
    
    parser.add_argument(
        "--check",
        action="store_true",
        help="仅检查依赖，不启动应用",
    )
    
    args = parser.parse_args()
    
    # 检查依赖
    missing = check_dependencies()
    if missing:
        print("❌ 缺少以下依赖:")
        for dep in missing:
            print(f"   - {dep}")
        print()
        print("请运行以下命令安装:")
        print(f"   pip install {' '.join(missing)}")
        sys.exit(1)
    
    if args.check:
        print("✅ 所有依赖已安装")
        db_exists, db_path = detect_database()
        if db_exists:
            print(f"✅ 数据库已找到: {db_path}")
        else:
            print(f"⚠️  数据库未找到: {db_path}")
        sys.exit(0)
    
    # 检测数据库
    db_exists, db_path = detect_database()
    
    # 打印启动信息
    print_startup_info(args.host, args.port, db_exists, db_path)
    
    # 获取 main.py 路径
    main_py = Path(__file__).parent / "main.py"
    
    if not main_py.exists():
        print(f"❌ 找不到主应用文件: {main_py}")
        sys.exit(1)
    
    # 构建 marimo 命令
    cmd = ["marimo"]
    
    if args.edit:
        cmd.append("edit")
    else:
        cmd.append("run")
    
    cmd.append(str(main_py))
    cmd.extend(["--host", args.host])
    cmd.extend(["--port", str(args.port)])
    
    if args.no_browser:
        cmd.append("--headless")
    
    # 运行 marimo
    try:
        subprocess.run(cmd, check=True)
    except subprocess.CalledProcessError as e:
        print(f"❌ 启动失败: {e}")
        sys.exit(1)
    except KeyboardInterrupt:
        print("\n👋 再见!")
        sys.exit(0)


if __name__ == "__main__":
    main()
