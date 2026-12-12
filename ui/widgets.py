# -*- coding: utf-8 -*-
"""六个工具页骨架（每页：标题 / 功能说明 / 输入表单 / 结果区）。

集成契约（与 main.py 对接，务必以此为准）：
------------------------------------------------------------------
每个工具页提供：
  * 信号 runRequested(str page_id, dict payload)
        用户点击"开始"按钮时 emit。payload 为该页表单当前输入值。
  * 方法 set_result(str text)   把结果显示到结果区（主线程调用）。
  * 方法 set_status(str text)   更新状态栏。
  * 方法 collect_payload() -> dict  主动取当前表单值（等价信号里的 payload）。

主窗口 MainWindow 提供统一转发信号：
  * toolRunRequested(str page_id, dict payload)
        已连接六个页面的 runRequested。main.py 只接这一个信号即可，
        按 page_id 分派到 core/engine.py，再调用 page.set_result(...)。

六个固定 page_id：draw / read / deepen / calc / model / takeoff
------------------------------------------------------------------
core 层不在此 import。
"""
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QWidget, QLabel, QVBoxLayout, QHBoxLayout, QSizePolicy
)
from qfluentwidgets import (
    FluentIcon, SimpleCardWidget, PushButton,
    LineEdit, ComboBox, SpinBox, DoubleSpinBox,
    TitleLabel, StrongBodyLabel, BodyLabel, CaptionLabel,
)
from . import style as S


# ---------------------------------------------------------------------------
# 六工具元数据（首页卡片与导航共用；page_id 与集成契约一致）
# ---------------------------------------------------------------------------
TOOL_META = {
    "draw": {
        "name": "出图", "icon": FluentIcon.PENCIL_INK,
        "subtitle": "参数化出图 · DXF",
        "desc": "按图纸参数与出图规则自动生成施工图纸，支持图框、图层、标注与 DXF 输出。",
        "points": ["参数化生成平面图 / 节点详图", "图框图层与出图标准统一", "导出 DXF"],
    },
    "read": {
        "name": "读图", "icon": FluentIcon.DOCUMENT,
        "subtitle": "图纸解析 · 数据提取",
        "desc": "解析 DWG / DXF 图纸，提取图层、文字、尺寸、图块等结构化数据并做几何测量。",
        "points": ["图层 / 文字 / 尺寸 / 块提取", "房间面积与拓扑识别", "精确数据 + 可视化校验"],
    },
    "deepen": {
        "name": "深化", "icon": FluentIcon.DEVELOPER_TOOLS,
        "subtitle": "节点深化 · 资料模板",
        "desc": "图纸深化与工程资料准备：归档目录、技术交底模板转换、图纸在线查看导出。",
        "points": ["按筑业目录建资料体系", "RTF 交底模板转 docx", "DXF 导出交互 HTML"],
    },
    "calc": {
        "name": "计算", "icon": FluentIcon.CHECKBOX,
        "subtitle": "几何计算 · 校核",
        "desc": "对模型 / 图纸做几何计算与校核，输出可复核的计算结果。",
        "points": ["几何量测与复核", "参数化计算", "结果明细输出"],
    },
    "model": {
        "name": "建模", "icon": FluentIcon.CONSTRACT,
        "subtitle": "图纸转模型 · BIM / 3D",
        "desc": "由 CAD 图纸自动重建三维模型，读取 IFC/BIM 构件并输出 GLB / STL 查看。",
        "points": ["DXF 轮廓提取与拉伸重建", "IFC / BIM 构件清点", "GLB / STL 在线查看"],
    },
    "takeoff": {
        "name": "算量", "icon": FluentIcon.PIE_SINGLE,
        "subtitle": "工程量统计 · 清单",
        "desc": "从 BIM 中按类型、楼层等提取工程量，汇总生成工程量清单。",
        "points": ["按构件类型 / 楼层分组", "体积 / 面积 / 数量提取", "清单与汇总表"],
    },
}

TOOL_KEYS = ["draw", "read", "deepen", "calc", "model", "takeoff"]


# ---------------------------------------------------------------------------
# 工具页基类
# ---------------------------------------------------------------------------
class ToolPageBase(QWidget):
    """工具页通用骨架。子类设置 PAGE_ID，并实现 _build_form()。"""

    PAGE_ID = ""

    # 用户点"开始"时发出：(page_id, payload)
    runRequested = pyqtSignal(str, dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.page_id = self.PAGE_ID or "tool"
        self.meta = TOOL_META[self.page_id]
        self.setObjectName(self.page_id + "Page")
        self._fields = []          # [(key, widget, kind), ...]
        self._result_label = None
        self._status_label = None
        self._build_ui()

    # ---------------------------------------------------------------- UI 构建
    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(S.PAGE_MARGIN, S.SPACE_LG, S.PAGE_MARGIN, S.SPACE_LG)
        root.setSpacing(S.SPACE_MD)
        root.addLayout(self._build_header())
        root.addWidget(self._build_desc_card())
        root.addWidget(self._build_input_card(), 1)
        root.addWidget(self._build_result_card(), 1)
        root.addStretch(1)

    def _build_header(self):
        row = QHBoxLayout()
        row.setSpacing(S.SPACE_MD)
        icon_label = QLabel()
        icon_label.setPixmap(self.meta["icon"].icon().pixmap(S.TOOL_ICON, S.TOOL_ICON))
        icon_label.setFixedSize(S.TOOL_ICON + 8, S.TOOL_ICON + 8)
        icon_label.setAlignment(Qt.AlignCenter)
        row.addWidget(icon_label, 0, Qt.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(S.SPACE_XS)
        t = TitleLabel(self.meta["name"])
        t.setObjectName("pageTitle")
        sub = CaptionLabel(self.meta["subtitle"])
        sub.setObjectName("hintText")
        col.addWidget(t); col.addWidget(sub)
        row.addLayout(col, 1)
        return row

    def _build_desc_card(self):
        card = SimpleCardWidget()
        card.setObjectName("descCard")
        card.setMinimumHeight(92)
        v = QVBoxLayout(card)
        v.setContentsMargins(S.SPACE_LG, S.SPACE_MD, S.SPACE_LG, S.SPACE_MD)
        v.setSpacing(S.SPACE_XS)
        v.addWidget(StrongBodyLabel("功能说明"))
        v.addWidget(BodyLabel(self.meta["desc"]))
        hint = CaptionLabel("    ·  ".join(self.meta["points"]))
        hint.setObjectName("hintText")
        v.addWidget(hint)
        return card

    def _build_input_card(self):
        card = SimpleCardWidget()
        card.setObjectName("inputCard")
        card.setMinimumHeight(S.INPUT_MIN_H + 150)
        v = QVBoxLayout(card)
        v.setContentsMargins(S.SPACE_LG, S.SPACE_MD, S.SPACE_LG, S.SPACE_LG)
        v.setSpacing(S.SPACE_SM)
        head = QHBoxLayout()
        head.addWidget(StrongBodyLabel("① 输入"))
        head.addStretch(1)
        tip = CaptionLabel("填写参数后点击「开始」· 结果见下方")
        tip.setObjectName("hintText")
        head.addWidget(tip)
        v.addLayout(head)

        # 子类往 host 里放真实输入控件（即 payload 来源）
        self._input_host = QWidget()
        self._form_layout = QVBoxLayout(self._input_host)
        self._form_layout.setContentsMargins(0, S.SPACE_SM, 0, S.SPACE_SM)
        self._form_layout.setSpacing(S.SPACE_SM)
        self._build_form(self._input_host)
        v.addWidget(self._input_host, 1)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        self._run_button = PushButton("开始 " + self.meta["name"])
        self._run_button.setFixedWidth(150)
        self._run_button.clicked.connect(self.on_run)
        btn_row.addWidget(self._run_button)
        v.addLayout(btn_row)
        return card

    def _build_result_card(self):
        card = SimpleCardWidget()
        card.setObjectName("resultCard")
        card.setMinimumHeight(S.RESULT_MIN_H + 56)
        v = QVBoxLayout(card)
        v.setContentsMargins(S.SPACE_LG, S.SPACE_MD, S.SPACE_LG, S.SPACE_LG)
        v.setSpacing(S.SPACE_SM)
        head = QHBoxLayout()
        head.addWidget(StrongBodyLabel("② 结果"))
        head.addStretch(1)
        v.addLayout(head)

        panel = QWidget()
        panel.setObjectName("resultPanel")
        panel.setMinimumHeight(S.RESULT_MIN_H)
        pv = QVBoxLayout(panel)
        pv.setContentsMargins(S.SPACE_MD, S.SPACE_MD, S.SPACE_MD, S.SPACE_MD)
        self._result_host = QWidget()
        rh = QVBoxLayout(self._result_host)
        rh.setContentsMargins(0, 0, 0, 0)
        rh.setSpacing(S.SPACE_XS)
        lbl = CaptionLabel("结果将显示在这里 · 由 main.py 调用 set_result() 回填")
        lbl.setObjectName("hintText")
        lbl.setWordWrap(True)
        lbl.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        rh.addWidget(lbl)
        self._result_label = lbl
        pv.addWidget(self._result_host, 1)
        v.addWidget(panel, 1)

        self._status_label = CaptionLabel("状态：就绪（等待 core 层接线）")
        self._status_label.setObjectName("statusText")
        v.addWidget(self._status_label)
        return card

    # ---------------------------------------------------------------- 表单辅助
    def _build_form(self, host):
        """子类覆写：用 _field_row 添加本页输入控件。"""
        pass

    def _field_row(self, label_text, widget, key, kind="text"):
        row = QHBoxLayout()
        row.setSpacing(S.SPACE_MD)
        lbl = BodyLabel(label_text)
        lbl.setFixedWidth(96)
        lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        row.addWidget(lbl)
        row.addWidget(widget, 1)
        self._form_layout.addLayout(row)
        self._fields.append((key, widget, kind))
        return widget

    @staticmethod
    def _line(placeholder=""):
        w = LineEdit()
        w.setPlaceholderText(placeholder)
        return w

    @staticmethod
    def _combo(options):
        w = ComboBox()
        w.addItems(options)
        return w

    @staticmethod
    def _spin(default, minimum, maximum, step=1):
        w = SpinBox()
        w.setRange(minimum, maximum)
        w.setValue(default)
        w.setSingleStep(step)
        return w

    @staticmethod
    def _dspin(default, minimum, maximum, decimals=1, step=0.5):
        w = DoubleSpinBox()
        w.setRange(minimum, maximum)
        w.setDecimals(decimals)
        w.setValue(default)
        w.setSingleStep(step)
        return w

    # ---------------------------------------------------------------- 契约接口
    def collect_payload(self):
        """收集当前表单输入 -> dict（payload）。"""
        payload = {}
        for key, widget, kind in self._fields:
            if kind == "text":
                payload[key] = widget.text().strip()
            elif kind == "combo":
                payload[key] = widget.currentText()
            elif kind in ("int", "float"):
                payload[key] = widget.value()
        return payload

    def on_run(self):
        """点击「开始」按钮：发出 runRequested(page_id, payload)。
        这是默认实现，集成方无需覆写；如需自定义可覆写并自行 emit。"""
        payload = self.collect_payload()
        self.set_status("已提交，等待 core 处理")
        self.runRequested.emit(self.page_id, payload)

    def set_result(self, text):
        """把结果显示到结果区（主线程调用）。"""
        if self._result_label is None:
            return
        layout = self._result_host.layout()
        while layout.count():
            item = layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None); w.deleteLater()
        lbl = BodyLabel(str(text))
        lbl.setWordWrap(True)
        lbl.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        layout.addWidget(lbl)
        self._result_label = lbl

    def set_status(self, text):
        if self._status_label is not None:
            self._status_label.setText("状态：" + text)


# ---------------------------------------------------------------------------
# 六个工具页（page_id 固定，与 engine 分派一致）
# ---------------------------------------------------------------------------
class DrawPage(ToolPageBase):
    """出图 → engine.draw_dxf(out_path, entities, title, layers)"""
    PAGE_ID = "draw"

    def _build_form(self, host):
        self._field_row("图纸标题", self._line("如：屋面结构平面图"), "title")
        self._field_row("图层", self._line("多个用英文逗号分隔，如：轴线,梁,板"), "layers")
        self._field_row("输出路径", self._line("如：D:/out/plan.dxf"), "out_path")
        self._field_row("图元描述", self._line("可选，entities 描述文本"), "entities")


class ReadPage(ToolPageBase):
    """读图 → engine.read_dxf(path, max_entities) / measure_dxf(path)"""
    PAGE_ID = "read"

    def _build_form(self, host):
        self._field_row("操作", self._combo(["提取实体(read)", "几何量测(measure)"]), "action", "combo")
        self._field_row("图纸路径", self._line("DWG / DXF 文件路径"), "path")
        self._field_row("最大实体数", self._spin(500, 1, 100000, 100), "max_entities", "int")


class DeepenPage(ToolPageBase):
    """深化 → build_archive_tree / convert_template_to_docx / export_dxf_html"""
    PAGE_ID = "deepen"

    def _build_form(self, host):
        self._field_row("操作", self._combo(["建归档目录(archive)", "交底模板转docx(template)", "图纸导出HTML(html)"]), "action", "combo")
        self._field_row("源路径", self._line("源文件 / 源目录"), "path")
        self._field_row("输出目录", self._line("结果输出目录"), "out_dir")


class CalcPage(ToolPageBase):
    """计算 → engine.calculate_geometry(path)"""
    PAGE_ID = "calc"

    def _build_form(self, host):
        self._field_row("模型路径", self._line("IFC / DXF 等模型或图纸路径"), "path")


class ModelPage(ToolPageBase):
    """建模 → open_bim / list_bim_elements / model_from_dxf"""
    PAGE_ID = "model"

    def _build_form(self, host):
        self._field_row("操作", self._combo(["打开BIM(open)", "列出构件(list)", "图纸建模(from_dxf)"]), "action", "combo")
        self._field_row("源路径", self._line("IFC / DXF 路径"), "path")
        self._field_row("输出目录", self._line("from_dxf 时填写"), "out_dir")
        self._field_row("拉伸高度", self._dspin(3000.0, 1.0, 100000.0, 0, 500.0), "height", "float")
        self._field_row("建模方式", self._combo(["extrude", "stack"]), "mode", "combo")
        self._field_row("构件类型", self._line("list 时可选，如 IfcWall"), "ifc_type")
        self._field_row("明细上限", self._spin(100, 1, 10000, 50), "limit", "int")


class TakeoffPage(ToolPageBase):
    """算量 → engine.takeoff_from_bim(path, group_by)"""
    PAGE_ID = "takeoff"

    def _build_form(self, host):
        self._field_row("BIM路径", self._line("IFC 模型文件路径"), "path")
        self._field_row("分组维度", self._combo(["type", "level", "zone"]), "group_by", "combo")


PAGE_CLASSES = {
    "draw": DrawPage, "read": ReadPage, "deepen": DeepenPage,
    "calc": CalcPage, "model": ModelPage, "takeoff": TakeoffPage,
}


def create_tool_page(page_id, parent=None):
    """工厂：按 page_id 创建工具页。"""
    cls = PAGE_CLASSES.get(page_id, ToolPageBase)
    return cls(parent)
