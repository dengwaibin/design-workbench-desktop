# -*- coding: utf-8 -*-
"""集成层自测：验证 main.py 的 dispatch 能把六页 payload 正确分派到 core。

纯逻辑测试，不需要显示环境；造最小真实 DXF/IFC 数据跑真实函数。
用法：PYTHONIOENCODING=utf-8 python selftest_integration.py
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
CORE_DIR = os.path.join(HERE, "core")
for _p in (HERE, CORE_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import main as M
# core/selftest.py 内部用裸 `import engine`，需 core 目录在 path 上
import selftest as CORE_ST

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


def make_dxf(path):
    """造一张含闭合多段线的 DXF，供 出图/读图/计算/建模 四页用。"""
    ents = [
        {"type": "lwpolyline",
         "points": [[0, 0], [3000, 0], [3000, 2000], [0, 2000]],
         "closed": True, "layer": "图形"},
        {"type": "line", "start": [0, 0], "end": [3000, 0], "layer": "轴线"},
        {"type": "text", "text": "集成层自测", "pos": [100, 100], "height": 50},
    ]
    return M.engine.draw_dxf(path, ents, title="集成层自测图")


def main():
    print("=" * 64)
    print("design-workbench-desktop · 集成层自测（dispatch 六页分派）")
    print("=" * 64)
    tmp = tempfile.mkdtemp(prefix="dwd_integration_")
    dxf = os.path.join(tmp, "plan.dxf")
    ifc = os.path.join(tmp, "model.ifc")
    out_dir = os.path.join(tmp, "out")

    r = make_dxf(dxf)
    check("准备样例 DXF", r.get("ok"), r.get("error", ""))
    check("准备样例 IFC", CORE_ST.make_ifc(ifc))

    print("\n[1] 出图 draw —— entities 留空走内置示例")
    res = M.dispatch("draw", {
        "title": "屋面平面图", "layers": "轴线,梁,板",
        "out_path": os.path.join(out_dir, "draw.dxf"), "entities": "",
    })
    d = res.get("data") or {}
    check("draw 成功", res.get("ok"), res.get("error", ""))
    check("draw 用了内置示例", "内置 A3 示例" in d.get("note", ""))

    print("\n[2] 出图 draw —— entities 传 JSON")
    res = M.dispatch("draw", {
        "title": "JSON图元", "layers": "",
        "out_path": os.path.join(out_dir, "draw2.dxf"),
        "entities": '[{"type":"circle","center":[100,100],"r":50}]',
    })
    check("draw JSON 图元成功", res.get("ok"), res.get("error", ""))
    check("draw JSON 未用示例", "内置 A3 示例" not in (res.get("data") or {}).get("note", ""))

    print("\n[3] 出图 draw —— entities 非法 JSON 应报中文")
    res = M.dispatch("draw", {
        "title": "坏图元", "out_path": os.path.join(out_dir, "bad.dxf"),
        "entities": "这不是JSON",
    })
    check("draw 非法 JSON 被拦", (not res.get("ok")) and "JSON" in res.get("error", ""),
          res.get("error", ""))

    print("\n[4] 读图 read —— measure 动作解析")
    res = M.dispatch("read", {"action": "几何量测(measure)", "path": dxf, "max_entities": 500})
    d = res.get("data") or {}
    check("read measure 成功", res.get("ok"), res.get("error", ""))
    check("read 返回闭合区", len(d.get("closed_areas", [])) >= 1,
          "闭合区=%d" % len(d.get("closed_areas", [])))

    print("\n[5] 读图 read —— extract 动作解析")
    res = M.dispatch("read", {"action": "提取实体(read)", "path": dxf, "max_entities": 500})
    check("read extract 成功", res.get("ok"), res.get("error", ""))

    print("\n[6] 计算 calc")
    res = M.dispatch("calc", {"path": dxf})
    d = res.get("data") or {}
    check("calc 成功", res.get("ok"), res.get("error", ""))
    check("calc 总面积>0", d.get("total_area", 0) > 0, "面积=%s" % d.get("total_area"))

    print("\n[7] 深化 deepen —— archive 建目录")
    res = M.dispatch("deepen", {"action": "建归档目录(archive)", "path": "",
                                "out_dir": os.path.join(out_dir, "archive")})
    d = res.get("data") or {}
    check("deepen archive 成功", res.get("ok"), res.get("error", ""))
    check("deepen 真建了目录", d.get("created_dirs", 0) > 0,
          "新建=%s" % d.get("created_dirs"))

    print("\n[8] 深化 deepen —— html 导出")
    res = M.dispatch("deepen", {"action": "图纸导出HTML(html)", "path": dxf,
                                "out_dir": os.path.join(out_dir, "html")})
    check("deepen html 调用完成", isinstance(res, dict),
          "ok=%s error=%s" % (res.get("ok"), res.get("error", "")))

    print("\n[9] 建模 model —— from_dxf")
    res = M.dispatch("model", {"action": "图纸建模(from_dxf)", "path": dxf,
                               "out_dir": os.path.join(out_dir, "model"),
                               "height": 3000.0, "mode": "extrude"})
    d = res.get("data") or {}
    check("model from_dxf 成功", res.get("ok"), res.get("error", ""))
    check("model 导出 GLB", bool((d.get("outputs") or {}).get("glb")))

    print("\n[10] 建模 model —— from_dxf stack 回退")
    res = M.dispatch("model", {"action": "图纸建模(from_dxf)", "path": dxf,
                               "out_dir": os.path.join(out_dir, "model2"),
                               "height": 3000.0, "mode": "stack"})
    d = res.get("data") or {}
    check("model stack 回退成功", res.get("ok"), res.get("error", ""))
    check("model stack 有回退提示", "回退" in d.get("note", ""), d.get("note", ""))

    print("\n[11] 建模 model —— list 构件")
    res = M.dispatch("model", {"action": "列出构件(list)", "path": ifc,
                               "ifc_type": "IfcWall", "limit": 100})
    d = res.get("data") or {}
    check("model list 成功", res.get("ok"), res.get("error", ""))
    check("model list 返回墙", d.get("returned", 0) >= 2, "返回=%s" % d.get("returned"))

    print("\n[12] 算量 takeoff —— level→storey 映射")
    res = M.dispatch("takeoff", {"path": ifc, "group_by": "level"})
    d = res.get("data") or {}
    check("takeoff level 映射成功", res.get("ok"), res.get("error", ""))
    check("takeoff 用 storey 分组", d.get("group_by") == "storey",
          "group_by=%s" % d.get("group_by"))

    print("\n[13] 算量 takeoff —— type 直传")
    res = M.dispatch("takeoff", {"path": ifc, "group_by": "type"})
    check("takeoff type 成功", res.get("ok"), res.get("error", ""))

    print("\n[14] format_result 文本化")
    txt = M.format_result("calc", {"ok": True, "data": {"total_area": 6000000, "conclusion": "OK"}})
    check("format_result 含完成标记", "完成" in txt and "total_area" in txt)

    print("\n" + "=" * 64)
    print("集成层自测：PASS=%d FAIL=%d" % (PASS, FAIL))
    print("临时数据目录：", tmp)
    print("=" * 64)
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
