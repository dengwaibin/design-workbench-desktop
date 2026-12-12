# -*- coding: utf-8 -*-
"""集中管理设计工作台的 Fluent 主题色、尺寸常量与 QSS。

配色原则（工程软件气质）：克制、专业、可长时间盯看。
- 主色用沉稳钢蓝，避免高饱和亮色；
- 深浅模式跟随 Fluent 主题，样式表里不写死大面积背景色，
  保证切换到深色模式后依旧协调；
- 暖色只做极小面积的点缀（状态/强调），不铺开。
"""
from PyQt5.QtGui import QColor
from qfluentwidgets import setThemeColor

# ---------------------------------------------------------------- 主题色
PRIMARY_COLOR = "#2B579A"      # 钢蓝：专业、克制（Office 经典蓝）
PRIMARY_LIGHT = "#5B8FD9"      # 主色浅阶：图标底/悬停
ACCENT_COLOR = "#B26A1B"       # 暖色点缀：仅用于状态强调，克制使用
SUCCESS_COLOR = "#2E7D52"      # 状态：就绪/成功

# ---------------------------------------------------------------- 圆角 / 尺寸
CARD_RADIUS = 8                # 卡片圆角(px)
CARD_BORDER_RADIUS = "%dpx" % CARD_RADIUS

SPACE_XS = 4
SPACE_SM = 8
SPACE_MD = 16
SPACE_LG = 24
SPACE_XL = 32

PAGE_MARGIN = SPACE_XL         # 页面左右留白
CARD_MIN_H = 196               # 首页工具卡片最小高度（内容不重叠的下限，勿再调低）
CARD_ICON = 40                 # 首页卡片图标边长
FLOW_STEP_H = 64               # 首页流水线单步高度
STAT_CARD_H = 56               # 首页关键数字卡片高度
TOOL_ICON = 28                 # 工具页标题图标边长
INPUT_MIN_H = 130              # 输入区占位最小高度
RESULT_MIN_H = 210             # 结果区占位最小高度
NAV_WIDTH = 220                # 导航展开宽度


def apply_theme():
    """应用 Fluent 全局主色。深浅模式由 FluentWindow 自带按钮切换。"""
    setThemeColor(QColor(PRIMARY_COLOR))


def build_stylesheet():
    """返回统一 QSS。

    只做"结构性"修饰（占位框虚线、次要文字、圆角），
    不覆盖 Fluent 控件自身的配色，避免深浅主题割裂。
    """
    return """
    /* 输入/结果占位面板：中性虚线，深浅主题下均可见 */
    QWidget#inputPanel, QWidget#resultPanel {
        border: 1px dashed rgba(128, 128, 128, 110);
        border-radius: %s;
    }
    /* 占位/次要提示文字 */
    QLabel#hintText {
        color: #808080;
        font-size: 12px;
    }
    /* 状态文字 */
    QLabel#statusText {
        font-size: 12px;
    }
    /* 首页分区标题：加粗强调，不写死颜色以兼容深浅主题 */
    QLabel#sectionTitle {
        font-size: 13px;
        font-weight: 600;
    }
    """ % CARD_BORDER_RADIUS
