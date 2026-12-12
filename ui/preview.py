# -*- coding: utf-8 -*-
"""独立预览脚本：python preview.py 单独启动主窗口查看布局效果。

只 import UI 层，不 import core。
绑定：PyQt-Fluent-Widgets 1.11.3 在本机绑定 PyQt5，故用 PyQt5 的 QApplication。
"""
import os
import sys

# 允许从任意目录以脚本方式运行：把项目根加入 sys.path
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from PyQt5.QtWidgets import QApplication
from qfluentwidgets import FluentWindow  # noqa: F401  (确保绑定一致)
from ui.main_window import MainWindow


def main():
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("设计工作台 - 界面预览")
    win = MainWindow()
    win.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
