# -*- coding: utf-8 -*-
"""设计工作台 Desktop — 程序入口与集成层。

职责：
1. 用 PyQt5 起 QApplication（本机的 PyQt-Fluent-Widgets 1.11.3 硬绑 PyQt5，
   混用 PySide6 会崩溃，切勿改回）；
2. 建 MainWindow，连接统一信号 toolRunRequested(str page_id, dict payload)；
3. 按 page_id 把 payload 分派到 core/engine.py 的对应函数；
4. 耗时操作放后台线程，避免卡 UI；结果用 MainWindow.tool_page(id).set_result() 回填主线程。

集成层额外做三处契约修补（不改 UI / core 源码）：
  - draw 页 entities 文本 → 解析为 list；空则用一张 A3 示例图元；
  - takeoff 页 group_by 的 level/zone → 映射为 engine 认的 storey/name；
  - read/deepen/model 页 action 中文标签 → 截取括号内英文动作码。
"""
import json
import os
import sys
import traceback

# 保证从任意目录启动都能 import 到 core / ui
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from PyQt5.QtCore import QObject, QRunnable, QThreadPool, pyqtSignal, pyqtSlot
from PyQt5.QtWidgets import QApplication

from ui import MainWindow
from core import engine


# ---------------------------------------------------------------------------
# 工具：把 UI 的中文动作标签解析成 engine 要的动作码
#   "提取实体(read)" -> "read"；纯 "read" 原样返回
# ---------------------------------------------------------------------------
def _action_code(label):
    if not isinstance(label, str):
        return ""
    s = label.strip()
    if s.endswith(")") and "(" in s:
        return s[s.rfind("(") + 1:-1].strip()
    return s


# ---------------------------------------------------------------------------
# draw 页 entities 文本解析
#   1) 空 -> 返回内置 A3 示例图元（一条轴线 + 一个圆 + 一行文字）
#   2) 合法 JSON 数组 -> 直接用
#   3) JSON 对象 -> 包成单元素列表
#   4) 解析失败 -> 抛 ValueError，界面显示中文提示
# ---------------------------------------------------------------------------
_SAMPLE_ENTITIES = [
    {"type": "line", "start": [20, 40], "end": [400, 40], "layer": "轴线"},
    {"type": "line", "start": [20, 257], "end": [400, 257], "layer": "轴线"},
    {"type": "circle", "center": [210, 148], "r": 60, "layer": "图形"},
    {"type": "text", "text": "设计工作台示例图", "pos": [150, 90], "height": 8},
]


def _parse_entities(raw):
    text = (raw or "").strip()
    if not text:
        return list(_SAMPLE_ENTITIES), True
    try:
        obj = json.loads(text)
    except Exception as exc:
        raise ValueError(
            "图元描述不是合法的 JSON。请填 JSON 数组，例如：\n"
            '[{"type":"line","start":[10,10],"end":[100,10]}]\n'
            "留空则使用内置示例图元。\n解析错误：%s" % exc
        )
    if isinstance(obj, dict):
        obj = [obj]
    if not isinstance(obj, list):
        raise ValueError("图元描述必须是 JSON 数组或单个 JSON 对象")
    return obj, False


# ---------------------------------------------------------------------------
# 分派：page_id + payload -> engine 调用 -> dict（成功含 ok/data）
# ---------------------------------------------------------------------------
def dispatch(page_id, payload):
    """分派入口：统一把内部异常包成 {"ok":False,...}，与 engine._guard 契约一致。"""
    try:
        return _dispatch_impl(page_id, payload)
    except Exception as exc:
        return {"ok": False, "data": None,
                "error": "%s: %s" % (type(exc).__name__, exc)}


def _dispatch_impl(page_id, payload):
    p = payload or {}
    act = _action_code(p.get("action", ""))

    if page_id == "draw":
        ents, used_sample = _parse_entities(p.get("entities", ""))
        layers_raw = (p.get("layers") or "").strip()
        layers = None
        if layers_raw:
            names = [x.strip() for x in layers_raw.replace("，", ",").split(",") if x.strip()]
            layers = {name: (idx % 7) + 1 for idx, name in enumerate(names)}
        res = engine.draw_dxf(
            p.get("out_path", ""), ents, p.get("title", ""), layers
        )
        if res.get("ok") and used_sample:
            res["data"]["note"] += "｜图元留空，已用内置 A3 示例（1 轴线组+1 圆+1 文字）"
        return res

    if page_id == "read":
        if act == "measure":
            return engine.measure_dxf(p.get("path", ""))
        return engine.read_dxf(p.get("path", ""), int(p.get("max_entities", 500)))

    if page_id == "deepen":
        if act == "template":
            src = p.get("path", "").strip()
            out_dir = (p.get("out_dir") or "").strip() or os.path.dirname(src)
            name = os.path.splitext(os.path.basename(src))[0] + ".docx"
            return engine.convert_template_to_docx(src, os.path.join(out_dir, name))
        if act == "html":
            return engine.export_dxf_html(p.get("path", ""), p.get("out_dir", ""))
        return engine.build_archive_tree(
            (p.get("out_dir") or p.get("path") or "").strip(), level=3
        )

    if page_id == "calc":
        # calc 页只有 path；calculate_geometry 内部走 measure_dxf，对 DXF 精算
        return engine.calculate_geometry(p.get("path", ""))

    if page_id == "model":
        if act == "list":
            return engine.list_bim_elements(
                p.get("path", ""), p.get("ifc_type", "") or "", int(p.get("limit", 100))
            )
        if act == "from_dxf":
            mode = (p.get("mode") or "extrude").strip()
            note_extra = ""
            # engine 目前仅支持 extrude；UI 给了 stack 选项，自动回退并明确告知
            if mode != "extrude":
                note_extra = "｜所选 %s 模式暂未实现，已回退为 extrude" % mode
                mode = "extrude"
            res = engine.model_from_dxf(
                p.get("path", ""), p.get("out_dir", ""),
                height=float(p.get("height", 3000.0)),
                mode=mode,
            )
            if res.get("ok") and note_extra:
                res["data"]["note"] += note_extra
            return res
        return engine.open_bim(p.get("path", ""))

    if page_id == "takeoff":
        gb = (p.get("group_by") or "type").strip()
        # UI 下拉是 type/level/zone，engine 只认 type/storey/name
        gb = {"level": "storey", "zone": "name"}.get(gb, gb)
        return engine.takeoff_from_bim(p.get("path", ""), gb)

    return {"ok": False, "data": None, "error": "未知工具页：%r" % page_id}


# ---------------------------------------------------------------------------
# 结果 → 人类可读文本
# ---------------------------------------------------------------------------
def format_result(page_id, res):
    if not isinstance(res, dict):
        return str(res)
    if not res.get("ok", False):
        return "执行失败：%s" % res.get("error", "未知原因")
    data = res.get("data") or {}
    if not isinstance(data, dict):
        return str(data)

    lines = ["✅ %s 完成" % page_id, ""]
    for key, val in data.items():
        if isinstance(val, (list, dict)):
            txt = json.dumps(val, ensure_ascii=False)
            if len(txt) > 1200:
                txt = txt[:1200] + "\n…（已截断，完整结果见输出文件）"
        else:
            txt = str(val)
        lines.append("• %s：%s" % (key, txt))
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 后台任务：QRunnable 跑 dispatch，结果用信号回主线程
# ---------------------------------------------------------------------------
class _Signals(QObject):
    done = pyqtSignal(str, dict)   # page_id, result dict


class _Task(QRunnable):
    def __init__(self, page_id, payload):
        super().__init__()
        self.page_id = page_id
        self.payload = payload
        self.signals = _Signals()

    @pyqtSlot()
    def run(self):
        try:
            res = dispatch(self.page_id, self.payload)
        except Exception as exc:
            res = {"ok": False, "data": None, "error": "%s: %s" % (type(exc).__name__, exc)}
            traceback.print_exc()
        self.signals.done.emit(self.page_id, res)


class Controller:
    """把主窗口信号接到线程池；结果回填对应工具页。"""

    def __init__(self, window):
        self.window = window
        self.pool = QThreadPool.globalInstance()
        self._running = 0
        window.toolRunRequested.connect(self.on_run)

    def on_run(self, page_id, payload):
        page = self.window.tool_page(page_id)
        if page is not None:
            page.set_status("后台处理中…")
        task = _Task(page_id, payload)
        task.signals.done.connect(self.on_done)
        self._running += 1
        self.pool.start(task)

    def on_done(self, page_id, res):
        self._running = max(0, self._running - 1)
        page = self.window.tool_page(page_id)
        if page is None:
            return
        ok = bool(res.get("ok")) if isinstance(res, dict) else False
        page.set_result(format_result(page_id, res))
        page.set_status("完成" if ok else "失败")


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("设计工作台")
    win = MainWindow()
    controller = Controller(win)  # noqa: F841  保持引用，防止被回收
    win.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
