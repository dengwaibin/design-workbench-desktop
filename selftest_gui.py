# -*- coding: utf-8 -*-
"""端到端 GUI 实测：offscreen 起真窗口，模拟点击六页「开始」按钮，
验证 toolRunRequested 信号 → Controller 分派 → set_result 回填的完整链路，并截图。

用法：QT_QPA_PLATFORM=offscreen PYTHONIOENCODING=utf-8 python selftest_gui.py
"""
import os
import sys
import time
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (HERE, os.path.join(HERE, "core")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtWidgets import QApplication
from PyQt5.QtCore import QTimer
from qfluentwidgets import SimpleCardWidget

from ui import MainWindow
from ui.widgets import TOOL_KEYS
from main import Controller
from core import selftest as CORE_ST
import main as M

SHOT_DIR = os.path.join(HERE, "_selftest_shots")
os.makedirs(SHOT_DIR, exist_ok=True)
TMP = tempfile.mkdtemp(prefix="dwd_gui_")
DXF = os.path.join(TMP, "plan.dxf")
IFC = os.path.join(TMP, "model.ifc")

PASS = 0
FAIL = 0


def check(name, cond, extra=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("  [PASS] %s %s" % (name, extra))
    else:
        FAIL += 1
        print("  [FAIL] %s %s" % (name, extra))


def pump(app, controller, max_ms=15000):
    """跑事件循环直到所有后台任务完成（或超时）。"""
    t0 = time.time()
    while controller._running > 0 and (time.time() - t0) * 1000 < max_ms:
        app.processEvents()
        time.sleep(0.02)
    app.processEvents()


def result_text(page):
    lbl = getattr(page, "_result_label", None)
    return lbl.text() if lbl is not None else ""


def fill_and_run(win, controller, app, page_id, payload):
    """填 payload 到页面控件 → 点真实「开始」按钮 → 等回填。"""
    page = win.tool_page(page_id)
    # 把 payload 写回控件（因为真实点击会重新 collect_payload）
    for key, widget, kind in page._fields:
        if key not in payload:
            continue
        val = payload[key]
        if kind == "text":
            widget.setText(str(val))
        elif kind == "combo":
            idx = widget.findText(str(val))
            if idx >= 0:
                widget.setCurrentIndex(idx)
    # 真实按钮点击 → 发 runRequested 信号
    page._run_button.click()
    pump(app, controller)
    return result_text(page)


def main():
    global PASS, FAIL
    print("=" * 64)
    print("design-workbench-desktop · 端到端 GUI 实测（offscreen 真窗口）")
    print("=" * 64)

    # 造样例
    ents = [
        {"type": "lwpolyline",
         "points": [[0, 0], [3000, 0], [3000, 2000], [0, 2000]],
         "closed": True, "layer": "图形"},
        {"type": "line", "start": [0, 0], "end": [3000, 0], "layer": "轴线"},
    ]
    M.engine.draw_dxf(DXF, ents, title="GUI 实测图")
    CORE_ST.make_ifc(IFC)

    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("设计工作台")
    win = MainWindow()
    ctrl = Controller(win)
    win.show()
    app.processEvents()

    print("\n[窗口体检]")
    check("窗口实例创建", win is not None)
    check("六页齐全", len(win.tool_pages) == 6, str(list(win.tool_pages)))
    check("窗口标题", win.windowTitle() == "设计工作台", win.windowTitle())
    # 新增：首页作业流水线六步 + 关键数字区（行业规范升级）
    home = win.home_interface
    flow_steps = [home.findChild(SimpleCardWidget, "flowStep_" + k) for k in TOOL_KEYS]
    check("首页流水线六步齐全", all(s is not None for s in flow_steps),
          str([bool(s) for s in flow_steps]))
    stat_cards = home.findChildren(SimpleCardWidget, "statCard")
    check("首页关键数字区存在", len(stat_cards) >= 3, "count=%d" % len(stat_cards))
    win.grab().save(os.path.join(SHOT_DIR, "00_home.png"))
    print("  截图：00_home.png")

    # 逐页真实点击测试
    cases = [
        ("draw", {"title": "GUI出图", "layers": "轴线,图形",
                  "out_path": os.path.join(TMP, "g_draw.dxf"), "entities": ""}),
        ("read", {"action": "几何量测(measure)", "path": DXF,
                  "max_entities": 500}),
        ("deepen", {"action": "建归档目录(archive)", "path": "",
                    "out_dir": os.path.join(TMP, "g_archive")}),
        ("calc", {"path": DXF}),
        ("model", {"action": "图纸建模(from_dxf)", "path": DXF,
                   "out_dir": os.path.join(TMP, "g_model"),
                   "height": 3000.0, "mode": "extrude"}),
        ("takeoff", {"path": IFC, "group_by": "type"}),
    ]
    for i, (pid, payload) in enumerate(cases, 1):
        print("\n[%d] 真实点击「%s」页开始按钮" % (i, pid))
        txt = fill_and_run(win, ctrl, app, pid, payload)
        ok = ("完成" in txt) and ("失败" not in txt)
        check("%s 结果回填" % pid, ok, (txt[:120].replace("\n", " ") if txt else "（空）"))
        win.open_tool(pid)
        app.processEvents()
        win.grab().save(os.path.join(SHOT_DIR, "%02d_%s.png" % (i, pid)))
        print("  截图：%02d_%s.png" % (i, pid))

    print("\n" + "=" * 64)
    print("端到端 GUI 实测：PASS=%d FAIL=%d" % (PASS, FAIL))
    print("截图目录：", SHOT_DIR)
    print("=" * 64)
    win.close()
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
