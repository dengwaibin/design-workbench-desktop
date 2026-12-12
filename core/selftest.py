# -*- coding: utf-8 -*-
"""core 底层能力层自测（不依赖品茗/筑业等商业软件）

对每个能力函数，用临时目录造最小真实测试数据跑一遍，打印中文测试结果：
  * 出图 draw_dxf        —— 用 ezdxf 图元生成真实 DXF
  * 读图 read_dxf        —— 读回刚生成的 DXF
  * 计算 measure_dxf / calculate_geometry —— 精算矩形面积（应为 360×160=57600）
  * 深化 build_archive_tree —— 用内置归档模板建真实目录树
  * 建模 model_from_dxf  —— 从 DXF 闭合矩形重建 GLB/STL
  * 建模 open_bim / list_bim_elements / 算量 takeoff_from_bim —— 现场造最小 IFC 模型
  * 算量 search_ddc_skills —— 检索 DDC 技能/内置领域表

依赖商业软件的 convert_template_to_docx（Word COM）、export_dxf_html（本机 CLI）
做“跳过并说明”处理，不判定为失败。

运行：python core/selftest.py
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import traceback

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import engine as E

PASS, FAIL, SKIP = "通过", "失败", "跳过"
_results = {"pass": 0, "fail": 0, "skip": 0}


def report(name: str, ok: bool, detail: str = "", result=None):
    if result is not None and not result.get("ok"):
        FAIL_TAG = True
        reason = result.get("error", "未知错误")
        print("  [失败] %s —— %s" % (name, reason))
        _results["fail"] += 1
        return False
    tag = PASS if ok else FAIL
    print("  [%s] %s%s" % (tag, name, ("  · " + detail) if detail else ""))
    _results["pass" if ok else "fail"] += 1
    return ok


def skip(name: str, why: str):
    print("  [跳过] %s —— %s" % (name, why))
    _results["skip"] += 1


def make_dxf(path: str) -> dict:
    """造一张真实 DXF：一个 A3 图框内的 360×160 闭合矩形 + 文字。"""
    ents = [
        {"type": "lwpolyline", "layer": "图形", "closed": True,
         "points": [[10, 10], [370, 10], [370, 170], [10, 170]]},
        {"type": "line", "layer": "图形", "start": [10, 10], "end": [370, 10]},
        {"type": "text", "layer": "文字", "text": "自测矩形 360x160", "pos": [20, 180], "height": 6},
        {"type": "circle", "layer": "图形", "center": [200, 90], "r": 20},
    ]
    return E.draw_dxf(path, ents, title="selftest 平面图")


def make_ifc(path: str) -> bool:
    """用 ifcopenshell 现场造一个最小 IFC4 模型：项目+场地+建筑+楼层+2面墙+1个空间。"""
    try:
        import ifcopenshell
        import ifcopenshell.api
        import ifcopenshell.guid
    except Exception:
        return False
    f = ifcopenshell.file(schema="IFC4")
    proj = f.createIfcProject(GlobalId=ifcopenshell.guid.new(), Name="Selftest 项目")
    site = f.createIfcSite(GlobalId=ifcopenshell.guid.new(), Name="场地")
    bldg = f.createIfcBuilding(GlobalId=ifcopenshell.guid.new(), Name="单体")
    storey = f.createIfcBuildingStorey(GlobalId=ifcopenshell.guid.new(), Name="一层", Elevation=0.0)
    f.createIfcRelAggregates(GlobalId=ifcopenshell.guid.new(), RelatingObject=proj,
                             RelatedObjects=[site])
    f.createIfcRelAggregates(GlobalId=ifcopenshell.guid.new(), RelatingObject=site,
                             RelatedObjects=[bldg])
    f.createIfcRelAggregates(GlobalId=ifcopenshell.guid.new(), RelatingObject=bldg,
                             RelatedObjects=[storey])
    for i in range(2):
        wall = f.createIfcWall(GlobalId=ifcopenshell.guid.new(), Name="墙体-%d" % (i + 1))
        f.createIfcRelContainedInSpatialStructure(
            GlobalId=ifcopenshell.guid.new(), RelatedElements=[wall], RelatingStructure=storey)
    space = f.createIfcSpace(GlobalId=ifcopenshell.guid.new(), Name="房间-1")
    f.createIfcRelContainedInSpatialStructure(
        GlobalId=ifcopenshell.guid.new(), RelatedElements=[space], RelatingStructure=storey)
    f.write(path)
    return True


def main() -> int:
    print("=" * 64)
    print("design-workbench-desktop · core 底层能力层自测")
    print("Python:", sys.version.split()[0], "| 工作模式: 临时目录最小真实数据")
    print("=" * 64)

    # 环境体检
    print("\n[0] 环境体检 capabilities()")
    cap = E.capabilities()
    report("capabilities", bool(cap.get("ok")),
           "开源库: " + ", ".join("%s=%s" % (k, "就绪" if v["ok"] else "缺失")
                                for k, v in cap.get("data", {}).get("libs", {}).items()), cap)
    if not cap.get("ok"):
        print("环境体检失败，终止自测。")
        return 1

    tmp = tempfile.mkdtemp(prefix="dwd_core_selftest_")
    print("\n临时目录:", tmp)
    try:
        # ---------- 出图 ----------
        print("\n[1] 出图 draw_dxf")
        dxf = os.path.join(tmp, "test.dxf")
        r = make_dxf(dxf)
        d = r.get("data") or {}
        ok = report("draw_dxf", bool(r.get("ok")) and d.get("entities") == 4 and os.path.isfile(dxf),
                    "实体=%s 文件=%s" % (d.get("entities"), os.path.basename(dxf)), r)

        # ---------- 读图 ----------
        print("\n[2] 读图 read_dxf")
        r = E.read_dxf(dxf)
        d = r.get("data") or {}
        ok = report("read_dxf", bool(r.get("ok")) and d.get("entity_count", 0) > 0
                    and d.get("rendered", 0) > 0,
                    "实体=%s 渲染=%s 图层=%s" % (d.get("entity_count"), d.get("rendered"), d.get("layers")), r)

        # ---------- 计算 ----------
        print("\n[3] 计算 measure_dxf / calculate_geometry")
        r = E.measure_dxf(dxf)
        d = r.get("data") or {}
        areas = d.get("closed_areas", [])
        # 矩形 360×160=57600，圆 π×20²≈1256.64，合计≈58856.64；校验矩形面积命中即可
        hit_rect = any(abs(a["area"] - 57600) < 1 for a in areas)
        report("measure_dxf", bool(r.get("ok")) and hit_rect and d.get("entity_count", 0) > 0,
               "闭合区=%s 总面积=%.2f %s" % (len(areas), d.get("total_area", 0), d.get("units", "")), r)
        r2 = E.calculate_geometry(dxf)
        d2 = r2.get("data") or {}
        report("calculate_geometry", bool(r2.get("ok")) and "conclusion" in d2,
               d2.get("conclusion", ""), r2)

        # ---------- 深化 ----------
        print("\n[4] 深化 build_archive_tree（内置标准模板，无需筑业）")
        arc = os.path.join(tmp, "归档")
        r = E.build_archive_tree(arc, template="建筑归档目录", level=3)
        d = r.get("data") or {}
        # 幂等性：再跑一次，应全部 existed
        r_again = E.build_archive_tree(arc, template="建筑归档目录", level=3)
        d_again = r_again.get("data") or {}
        ok = (bool(r.get("ok")) and d.get("created_dirs", 0) > 0
              and d_again.get("existed_dirs", 0) == d.get("target_dirs", 0))
        report("build_archive_tree", ok,
               "建目录=%s 幂等复检已存在=%s 模板=%s" % (
                   d.get("created_dirs"), d_again.get("existed_dirs"), d.get("template")), r)

        print("\n[5] 深化 convert_template_to_docx（依赖 Microsoft Word COM）")
        word_ok = E.capabilities().get("data", {}).get("commercial", {}).get("word_com", False)
        if word_ok:
            skip("convert_template_to_docx", "需真实 RTF 模板；本自测不内置商业模板素材，"
                 "方法已实现，GUI 传入品茗/通用 RTF 即可转换")
        else:
            skip("convert_template_to_docx", "本机未检测到 Word COM 能力（商业软件），按约定跳过")

        # ---------- 建模 ----------
        print("\n[6] 建模 model_from_dxf（DXF 闭合轮廓 → 3D GLB/STL）")
        mdl = os.path.join(tmp, "model")
        r = E.model_from_dxf(dxf, mdl, height=3000, min_area=1000)
        d = r.get("data") or {}
        glb = (d.get("outputs") or {}).get("glb")
        report("model_from_dxf", bool(r.get("ok")) and bool(glb) and os.path.isfile(glb),
               "轮廓=%s 体积=%.0f GLB=%s" % (d.get("profiles_total"), d.get("total_volume", 0),
                                            os.path.basename(glb or "")), r)

        print("\n[7] 建模/算量 open_bim / list_bim_elements / takeoff_from_bim")
        ifc = os.path.join(tmp, "test.ifc")
        if make_ifc(ifc):
            r = E.open_bim(ifc)
            d = r.get("data") or {}
            report("open_bim", bool(r.get("ok")) and d.get("total_elements", 0) >= 3,
                   "项目=%s 构件统计=%s 楼层=%s" % (d.get("project"), d.get("element_counts"),
                                                [s["name"] for s in d.get("storeys", [])]), r)
            r = E.list_bim_elements(ifc, ifc_type="IfcWall")
            d = r.get("data") or {}
            report("list_bim_elements", bool(r.get("ok")) and d.get("returned") == 2,
                   "返回墙体=%s" % d.get("returned"), r)
            r = E.takeoff_from_bim(ifc, group_by="type")
            d = r.get("data") or {}
            report("takeoff_from_bim", bool(r.get("ok")) and d.get("total_products", 0) >= 3,
                   "汇总项=%s 明细=%s" % (d.get("item_count"), d.get("items")), r)
        else:
            skip("open_bim/list_bim_elements/takeoff_from_bim", "ifcopenshell 现场造 IFC 失败")

        # ---------- 算量辅助 ----------
        print("\n[8] 算量辅助 search_ddc_skills")
        r = E.search_ddc_skills("算量", limit=5)
        d = r.get("data") or {}
        report("search_ddc_skills", bool(r.get("ok")) and d.get("returned", 0) > 0,
               "来源=%s 命中=%s" % (d.get("source"), d.get("returned")), r)

        # ---------- 中文错误兜底 ----------
        print("\n[9] 错误中文化校验（ENOENT 不应冒到界面）")
        r = E.read_dxf(os.path.join(tmp, "不存在.dxf"))
        err = r.get("error", "")
        no_en = "ENOENT" not in err and "Traceback" not in err and "FileNotFound" not in err
        report("中文错误兜底", (not r.get("ok")) and no_en and ("不存在" in err), err)

    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        print("\n已清理临时目录:", tmp)

    print("\n" + "=" * 64)
    print("自测汇总：通过 %d · 失败 %d · 跳过 %d" % (
        _results["pass"], _results["fail"], _results["skip"]))
    print("=" * 64)
    return 0 if _results["fail"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
