"""程序入口。用法：ParquetViewer.exe / python main.py [文件.parquet | 文件夹]"""

from __future__ import annotations

import os
import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from .main_window import MainWindow


def resource_path(*parts: str) -> str:
    """兼容源码运行与 PyInstaller 打包后的资源路径。"""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base, *parts)


def run(argv: list[str] | None = None) -> int:
    argv = sys.argv if argv is None else argv
    if sys.platform == "win32":
        try:  # 让任务栏显示本程序自己的图标，而不是 python 图标
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ParquetViewer.App")
        except Exception:
            pass

    app = QApplication.instance() or QApplication(argv)
    app.setApplicationName("Parquet Viewer")
    app.setStyle("Fusion")
    icon_path = resource_path("assets", "icon.ico")
    if os.path.exists(icon_path):
        app.setWindowIcon(QIcon(icon_path))

    win = MainWindow()
    target = argv[1] if len(argv) > 1 else None
    if target and os.path.isdir(target):
        win.set_folder(target)
    elif target and os.path.isfile(target):
        win.set_folder(os.path.dirname(os.path.abspath(target)))
        win.open_file(target)
    else:
        win.set_folder(os.path.expanduser("~") if getattr(sys, "frozen", False) else os.getcwd())
    win.show()
    return app.exec()
