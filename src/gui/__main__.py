"""
VBT Backtest GUI - Module Entry Point

允许通过 `python -m gui` 启动应用。

使用方式:
    python -m gui                    # 使用默认配置启动
    python -m gui --port 8080        # 指定端口
    python -m gui --host 0.0.0.0     # 允许外部访问
    python -m gui --edit             # 以编辑模式启动
"""

from gui.run import main

if __name__ == "__main__":
    main()
