"""程序入口。用法：python main.py [文件.parquet | 文件夹]"""

from __future__ import annotations

import os
import sys

from PySide6.QtWidgets import QApplication

from .main_window import MainWindow


def run(argv: list[str] | None = None) -> int:
    argv = sys.argv if argv is None else argv
    app = QApplication.instance() or QApplication(argv)
    app.setApplicationName("Parquet Viewer")
    app.setStyle("Fusion")

    win = MainWindow()
    target = argv[1] if len(argv) > 1 else None
    if target and os.path.isdir(target):
        win.set_folder(target)
    elif target and os.path.isfile(target):
        win.set_folder(os.path.dirname(os.path.abspath(target)))
        win.open_file(target)
    else:
        win.set_folder(os.getcwd())
    win.show()
    return app.exec()
