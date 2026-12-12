# -*- coding: utf-8 -*-
"""设计工作台桌面程序 · 主窗口。

基于 qfluentwidgets.FluentWindow 的标准范式：
- 左侧导航栏 navigationInterface 六个入口：出图 / 读图 / 深化 / 计算 / 建模 / 算量；
- 首页(Home)概览页：六张 CardWidget 卡片对应六工具，点击卡片跳转对应页；
- 窗口默认 1280x800，首次打开即完整精致界面。

绑定说明：PyQt-Fluent-Widgets 1.11.3 在本机绑定 PyQt5，故统一使用 PyQt5。
core 层不在此 import，由集成方在 main.py 接线。
"""
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QWidget, QLabel, QVBoxLayout, QHBoxLayout, QGridLayout, QSizePolicy
)
from qfluentwidgets import (
    FluentWindow, FluentIcon, NavigationItemPosition,
    CardWidget, SimpleCardWidget, PushButton,
    TitleLabel, SubtitleLabel, StrongBodyLabel, BodyLabel, CaptionLabel,
)

from . import style as S
from .widgets import TOOL_META, TOOL_KEYS, PAGE_CLASSES, create_tool_page


class HomeInterface(QWidget):
    """首页概览：六张卡片，点击跳转到对应工具页。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("homeInterface")
        self._cards = {}
        self._build_ui()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(S.PAGE_MARGIN, S.SPACE_XL, S.PAGE_MARGIN, S.SPACE_LG)
        root.setSpacing(S.SPACE_MD)

        # 页头
        title = TitleLabel("设计工作台")
        title.setObjectName("homeTitle")
        subtitle = SubtitleLabel("出图 · 读图 · 深化 · 计算 · 建模 · 算量，一体化设计作业")
        hint = CaptionLabel("选择一个工具开始 · 六项能力由 core 层驱动，界面骨架已就绪")
        hint.setObjectName("hintText")
        root.addWidget(title)
        root.addWidget(subtitle)
        root.addSpacing(S.SPACE_XS)
        root.addWidget(hint)
        root.addSpacing(S.SPACE_MD)

        # 六张卡片（3 列 x 2 行）
        grid = QGridLayout()
        grid.setSpacing(S.SPACE_LG)
        grid.setContentsMargins(0, 0, 0, 0)
        for idx, key in enumerate(TOOL_KEYS):
            card = self._build_tool_card(key)
            self._cards[key] = card
            grid.addWidget(card, idx // 3, idx % 3)
        root.addLayout(grid, 1)
        root.addStretch(1)

    def _build_tool_card(self, key):
        meta = TOOL_META[key]
        card = CardWidget()
        card.setObjectName("toolCard_" + key)
        card.setMinimumHeight(S.CARD_MIN_H)
        card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        card.setCursor(Qt.PointingHandCursor)

        v = QVBoxLayout(card)
        v.setContentsMargins(S.SPACE_LG, S.SPACE_LG, S.SPACE_LG, S.SPACE_MD)
        v.setSpacing(S.SPACE_SM)

        # 图标徽标 + 副标题
        icon_label = QLabel()
        icon_label.setPixmap(meta["icon"].icon().pixmap(S.CARD_ICON, S.CARD_ICON))
        icon_label.setFixedSize(S.CARD_ICON, S.CARD_ICON)
        icon_label.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        v.addWidget(icon_label)

        name = StrongBodyLabel(meta["name"])
        v.addWidget(name)
        sub = CaptionLabel(meta["subtitle"])
        sub.setObjectName("hintText")
        v.addWidget(sub)

        desc = BodyLabel(meta["desc"])
        desc.setWordWrap(True)
        v.addWidget(desc)
        v.addStretch(1)

        # 进入按钮（同样触发跳转）
        btn = PushButton("进入 " + meta["name"])
        btn.setObjectName("enterBtn_" + key)
        btn.setFixedWidth(120)
        btn.clicked.connect(lambda _=False, k=key: self._emit_open(k))
        v.addWidget(btn, 0, Qt.AlignLeft)

        # 卡片整体可点击
        card.mousePressEvent = lambda e, k=key: self._emit_open(k)
        return card

    def _emit_open(self, key):
        win = self.window()
        if isinstance(win, MainWindow):
            win.open_tool(key)


class MainWindow(FluentWindow):
    """主窗口：导航 + 首页 + 六个工具页。

    集成契约：main.py 只需连接统一信号 toolRunRequested(str page_id, dict payload)，
    按 page_id 分派到 core/engine.py，再用 tool_page(page_id).set_result(text) 回填。
    """

    # 统一转发：六个工具页的 runRequested 都汇到这里
    toolRunRequested = pyqtSignal(str, dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        S.apply_theme()
        self.setWindowTitle("设计工作台")
        self.setWindowFlags(Qt.FramelessWindowHint)
        self.resize(1280, 800)
        self.setMinimumSize(1024, 680)
        self.setStyleSheet(S.build_stylesheet())

        self._tool_pages = {}
        self._init_navigation()
        self._init_pages()

        # 默认展示首页（用 FluentWindow.switchTo，StackedWidget 自定义了切换逻辑）
        self.switchTo(self.home_interface)
        try:
            self.navigationInterface.setCurrentItem("首页")
        except Exception:
            pass

    # ---------------------------------------------------------------- 导航
    def _init_navigation(self):
        """先建首页导航项；导航栏保持展开，入口与卡片一一对应。"""
        self.addSubInterface(
            self._make_home(), FluentIcon.HOME, "首页", NavigationItemPosition.TOP
        )
        try:
            self.navigationInterface.setExpandWidth(S.NAV_WIDTH)
            self.navigationInterface.expand()
        except Exception:
            pass  # 主题/版本差异导致不可展开时忽略，不影响功能

    def _make_home(self):
        self.home_interface = HomeInterface(self)
        self.home_interface.setObjectName("homeInterface")
        return self.home_interface

    def _init_pages(self):
        """六个工具页挂到导航；objectName 与 setCurrentItem 的 name 保持一致。"""
        for key in TOOL_KEYS:
            meta = TOOL_META[key]
            page_cls = PAGE_CLASSES[key]
            page = page_cls(self)
            page.setObjectName(key + "Interface")
            self._tool_pages[key] = page
            # 关键：把每页的 runRequested 汇到主窗口统一信号
            page.runRequested.connect(self.toolRunRequested)
            self.addSubInterface(
                page, meta["icon"], meta["name"], NavigationItemPosition.TOP
            )

    # ---------------------------------------------------------------- 跳转
    def open_tool(self, key):
        """首页卡片点击入口：切换到对应工具页。"""
        page = self._tool_pages.get(key)
        if page is None:
            return
        # 该版本 FluentWindow 必须用 switchTo() 切换（StackedWidget 覆盖了 setCurrentIndex）
        self.switchTo(page)
        try:
            self.navigationInterface.setCurrentItem(self.meta_name(key))
        except Exception:
            pass

    @staticmethod
    def meta_name(key):
        return TOOL_META[key]["name"]

    def tool_page(self, key):
        """供集成方获取工具页实例以接线 core。"""
        return self._tool_pages.get(key)

    @property
    def tool_pages(self):
        return dict(self._tool_pages)
