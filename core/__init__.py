# -*- coding: utf-8 -*-
"""design-workbench-desktop · core 底层能力层

GUI 层直接 import 本包即可调用六工具的全部底层能力，无需 subprocess / JSON CLI：

    from core import draw_dxf, read_dxf, measure_dxf, open_bim, ...

    r = draw_dxf("出图.dxf", entities=[...], title="平面图")
    if r["ok"]:
        print(r["data"]["path"])
    else:
        print(r["error"])   # 中文可读错误

所有公开函数统一返回 {"ok": bool, "data": dict|None, "error": str|None}。
错误均为中文，不含 ENOENT / Traceback 等英文原文。

详见 engine.py 中各函数的中文 docstring；运行 python core/selftest.py 自测。
"""

from .engine import (
    EngineError,
    capabilities,
    # 出图
    draw_dxf,
    export_dxf_html,
    # 读图 + 计算
    read_dxf,
    measure_dxf,
    calculate_geometry,
    # 深化
    build_archive_tree,
    convert_template_to_docx,
    # 建模
    open_bim,
    list_bim_elements,
    model_from_dxf,
    # 算量
    takeoff_from_bim,
    search_ddc_skills,
)

__all__ = [
    "EngineError", "capabilities",
    "draw_dxf", "export_dxf_html",
    "read_dxf", "measure_dxf", "calculate_geometry",
    "build_archive_tree", "convert_template_to_docx",
    "open_bim", "list_bim_elements", "model_from_dxf",
    "takeoff_from_bim", "search_ddc_skills",
]
