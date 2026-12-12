# -*- coding: utf-8 -*-
"""设计工作台桌面程序 · UI 包。

本包只负责界面骨架（窗口 / 主题 / 页面占位），不依赖 core 层。
core 层由集成方在 main.py 中接线。

注意：PyQt-Fluent-Widgets 1.11.3 绑定 PyQt5，本程序统一使用 PyQt5。
"""
from .main_window import MainWindow
from .style import (
    PRIMARY_COLOR,
    CARD_RADIUS,
    SPACE_XS, SPACE_SM, SPACE_MD, SPACE_LG, SPACE_XL,
    apply_theme,
    build_stylesheet,
)

__all__ = [
    "MainWindow",
    "PRIMARY_COLOR", "CARD_RADIUS",
    "SPACE_XS", "SPACE_SM", "SPACE_MD", "SPACE_LG", "SPACE_XL",
    "apply_theme", "build_stylesheet",
]
