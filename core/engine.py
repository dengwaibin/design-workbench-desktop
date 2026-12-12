# -*- coding: utf-8 -*-
"""design-workbench-desktop · 底层能力层 engine

自包含（self-contained）的 Python 模块：GUI 层可直接 ``import engine`` 并调用
公开函数，不走 subprocess / JSON 那套 CLI 分派。所有公开函数：

  * 中文 docstring；
  * 参数校验（路径、类型、取值）；
  * 异常统一转成中文可读错误，ENOENT / ImportError 这类英文不会冒到界面；
  * 返回结构化 dict：{"ok": bool, "data": ..., "error": str|None}。

六工具 → 能力映射（对应源脚本 software_bridge.py 的实测函数）
-------------------------------------------------------------
  出图 → draw_dxf / export_dxf_html          (dxf_draw / cad_draw_any / cad_html)
  读图 → read_dxf / measure_dxf              (dxf_read_full / dxf_measure)
  深化 → build_archive_tree / convert_template_to_docx (build_archive / rtf_to_docx)
  计算 → measure_dxf / calculate_geometry    (dxf_measure：长度/面积精算)
  建模 → open_bim / list_bim_elements / model_from_dxf (bim_open / bim_list_elements / cad_to_model)
  算量 → takeoff_from_bim / search_ddc_skills (bim_list_elements 统计 + ddc 相关)

依赖仅为本目录 requirements.txt 列出的开源库（ezdxf / ifcopenshell / trimesh /
shapely / numpy / Pillow）。品茗、筑业为加密锁闭源软件，无公开 API；本层只复用
其“内容资产形态”（内置标准归档目录树）与开源生态能力，不调用其计算引擎。
"""

from __future__ import annotations

import errno
import json
import os
import re
from functools import wraps

__all__ = [
    "EngineError", "capabilities",
    "draw_dxf", "export_dxf_html",
    "read_dxf", "measure_dxf", "calculate_geometry",
    "build_archive_tree", "convert_template_to_docx",
    "open_bim", "list_bim_elements", "model_from_dxf",
    "takeoff_from_bim", "search_ddc_skills",
]

# ---------------------------------------------------------------- 错误与返回封装


class EngineError(Exception):
    """底层能力的可读中文异常。GUI 层只需显示 str(e)。"""


# errno → 中文，确保 OSError 的英文码不冒到界面
_ERRNO_ZH = {
    errno.ENOENT: "文件或路径不存在",
    errno.EACCES: "权限不足，无法访问",
    errno.EPERM: "权限不足，操作被拒绝",
    errno.EISDIR: "目标是文件夹而不是文件",
    errno.ENOTDIR: "路径中某段不是文件夹",
    errno.EEXIST: "目标已存在",
    errno.ENOSPC: "磁盘空间不足",
    errno.EINVAL: "参数无效",
    errno.ETIMEDOUT: "操作超时",
}


def _friendly_error(exc: Exception) -> str:
    """把任意异常翻译成中文可读错误，杜绝 ENOENT / ModuleNotFound 等英文原文。"""
    if isinstance(exc, EngineError):
        return str(exc)
    if isinstance(exc, ModuleNotFoundError):
        return "缺少 Python 依赖库：%s。请先执行 pip install -r core/requirements.txt" % (exc.name or "未知库")
    if isinstance(exc, ImportError):
        return "依赖库导入失败：%s。请检查 core/requirements.txt 中的依赖是否安装完整" % exc
    if isinstance(exc, FileNotFoundError):
        p = getattr(exc, "filename", "") or (exc.args[0] if exc.args else "")
        return "文件不存在：%s" % p
    if isinstance(exc, PermissionError):
        p = getattr(exc, "filename", "") or (exc.args[0] if exc.args else "")
        return "没有访问权限：%s" % p
    if isinstance(exc, IsADirectoryError):
        return "这里需要文件，但给的是文件夹：%s" % (getattr(exc, "filename", "") or exc)
    if isinstance(exc, NotADirectoryError):
        return "路径中的某一级不是文件夹：%s" % (getattr(exc, "filename", "") or exc)
    if isinstance(exc, OSError):
        code = exc.errno
        zh = _ERRNO_ZH.get(code) if code is not None else None
        if zh:
            return "%s：%s" % (zh, getattr(exc, "filename", "") or exc)
        return "系统操作失败（错误码 %s）：%s" % (code, exc)
    if isinstance(exc, UnicodeDecodeError):
        return "文件编码无法识别，请确认是 UTF-8 或 GBK 文本：%s" % exc
    if isinstance(exc, ValueError):
        return "参数或数据格式有误：%s" % exc
    if isinstance(exc, KeyError):
        return "缺少必需字段：%s" % exc
    if isinstance(exc, TypeError):
        return "参数类型不正确：%s" % exc
    return "操作失败：%s（%s）" % (exc, type(exc).__name__)


def _guard(fn):
    """统一把函数体抛出的异常包成 {"ok":False,"error":中文}，成功包成 {"ok":True,"data":...}。"""
    @wraps(fn)
    def _wrapped(*args, **kwargs):
        try:
            return {"ok": True, "data": fn(*args, **kwargs)}
        except Exception as exc:  # noqa: BLE001 - 边界处统一兜底翻译
            return {"ok": False, "error": _friendly_error(exc), "data": None}
    return _wrapped


# ---------------------------------------------------------------- 参数校验助手


def _require_file(path, label="文件") -> str:
    if not isinstance(path, str) or not path.strip():
        raise EngineError("请提供%s路径（不能为空）" % label)
    path = path.strip()
    if not os.path.isfile(path):
        raise EngineError("%s不存在：%s" % (label, path))
    return path


def _require_dir(path, label="目录", create=True) -> str:
    if not isinstance(path, str) or not path.strip():
        raise EngineError("请提供%s路径（不能为空）" % label)
    path = path.strip()
    if create:
        try:
            os.makedirs(path, exist_ok=True)
        except OSError as exc:
            raise EngineError("无法创建%s「%s」：%s" % (label, path, _friendly_error(exc)))
    elif not os.path.isdir(path):
        raise EngineError("%s不存在：%s" % (label, path))
    return path


def _require_list(value, label="列表") -> list:
    if not isinstance(value, list):
        raise EngineError("%s必须是列表，收到的是 %s" % (label, type(value).__name__))
    return value


def _require_int(value, label="数值", default=None, minimum=0) -> int:
    if value is None and default is not None:
        return default
    try:
        v = int(value)
    except (TypeError, ValueError):
        raise EngineError("%s必须是整数，收到的是 %r" % (label, value))
    if v < minimum:
        raise EngineError("%s不能小于 %d，收到的是 %d" % (label, minimum, v))
    return v


def _import(name: str, zh: str):
    """导入第三方库，失败时抛中文错误（不让 ModuleNotFoundError 冒出去）。"""
    try:
        return __import__(name)
    except ModuleNotFoundError:
        raise EngineError("缺少依赖库「%s」（%s）。请执行 pip install -r core/requirements.txt" % (name, zh))


# ================================================================ 环境体检


@_guard
def capabilities() -> dict:
    """体检本机底层能力：开源库是否就绪、是否具备 Word/筑业等商业软件条件。

    供 GUI 在启动时判断哪些工具可用、哪些需要提示用户安装依赖。
    """
    libs = {}
    for mod, zh in (("ezdxf", "DXF 读写"), ("ifcopenshell", "BIM/IFC"),
                    ("shapely", "几何计算"), ("trimesh", "三维重建"),
                    ("numpy", "数值计算"), ("PIL", "图像处理")):
        try:
            m = __import__(mod)
            libs[zh] = {"ok": True, "version": getattr(m, "__version__", "")}
        except Exception:
            libs[zh] = {"ok": False, "version": ""}
    word_ok = False
    try:
        import win32com.client  # noqa: F401
        word_ok = True
    except Exception:
        pass
    return {
        "libs": libs,
        "commercial": {
            "word_com": word_ok,
            "note": "RTF→docx 依赖 Microsoft Word（商业软件）；筑业归档目录已内置标准模板，无需商业软件。",
        },
        "tools": ["出图", "读图", "深化", "计算", "建模", "算量"],
        "note": "本层直接函数调用，不走 subprocess/JSON CLI；错误均为中文。",
    }


# ================================================================ 出图


@_guard
def draw_dxf(out_path: str, entities: list, title: str = "", layers: dict = None) -> dict:
    """出图：用 ezdxf 生成 DXF 图纸（不依赖 AutoCAD，稳定可重复）。

    参数
      out_path : 输出 .dxf 文件路径；
      entities : 图元列表，每项 {"type": ...}，支持
                 line(start,end,layer) / lwpolyline(points,closed,layer) /
                 text(text,pos,height) / circle(center,r,layer) /
                 dim_linear(p1,p2,base)；
      title    : 图框标题（自动带 A3 420x297 图框与中文字体）；
      layers   : 可选图层名→颜色号字典，缺省「图框/文字/图形/标注」四层。
    返回
      {"path","entities","layers","size", "note"}。依据：坐标 100% 来自入参图元。
    """
    ezdxf = _import("ezdxf", "DXF 读写")
    if not isinstance(out_path, str) or not out_path.strip().lower().endswith(".dxf"):
        raise EngineError("输出路径必须是 .dxf 文件：%r" % out_path)
    entities = _require_list(entities, "图元列表")
    if layers is not None and not isinstance(layers, dict):
        raise EngineError("图层配置必须是字典（图层名→颜色号）")

    doc = ezdxf.new("R2018", setup=True)
    msp = doc.modelspace()
    try:
        doc.styles.add("CJK", font="simhei.ttf")  # 中文字体，避免乱码
    except Exception:
        pass
    layer_defs = layers or {"图框": 7, "文字": 2, "图形": 3, "标注": 4}
    for lname, color in layer_defs.items():
        if lname not in doc.layers:
            doc.layers.add(lname, color=color)

    made = 0
    for idx, ent in enumerate(entities):
        if not isinstance(ent, dict):
            raise EngineError("第 %d 个图元必须是字典" % (idx + 1))
        t = ent.get("type")
        layer = ent.get("layer", "图形")
        try:
            if t == "line":
                msp.add_line(tuple(ent["start"]), tuple(ent["end"]), dxfattribs={"layer": layer})
            elif t == "lwpolyline":
                pts = _require_list(ent.get("points"), "points")
                msp.add_lwpolyline([tuple(p) for p in pts], close=bool(ent.get("closed")),
                                   dxfattribs={"layer": layer})
            elif t == "text":
                msp.add_text(str(ent["text"]), height=float(ent.get("height", 5)),
                             dxfattribs={"layer": ent.get("layer", "文字"), "style": "CJK"}) \
                   .set_placement(tuple(ent["pos"]))
            elif t == "circle":
                msp.add_circle(tuple(ent["center"]), float(ent["r"]), dxfattribs={"layer": layer})
            elif t == "dim_linear":
                dim = msp.add_linear_dim(base=tuple(ent["base"]), p1=tuple(ent["p1"]),
                                         p2=tuple(ent["p2"]), dxfattribs={"layer": "标注"})
                dim.render()
            else:
                raise EngineError("第 %d 个图元类型不支持：%r（支持 line/lwpolyline/text/circle/dim_linear）"
                                  % (idx + 1, t))
            made += 1
        except EngineError:
            raise
        except Exception as exc:
            raise EngineError("绘制第 %d 个图元（%s）失败：%s" % (idx + 1, t, _friendly_error(exc)))

    if entities or title:
        for a, b in (((0, 0), (420, 0)), ((420, 0), (420, 297)),
                     ((420, 297), (0, 297)), ((0, 297), (0, 0))):
            msp.add_line(a, b, dxfattribs={"layer": "图框"})
        if title:
            msp.add_text(str(title), height=7, dxfattribs={"layer": "文字", "style": "CJK"}) \
               .set_placement((10, 278))

    out_path = os.path.abspath(out_path.strip())
    _require_dir(os.path.dirname(out_path), "输出目录")
    doc.saveas(out_path)
    return {"path": out_path, "entities": made, "layers": list(layer_defs.keys()),
            "size": os.path.getsize(out_path),
            "note": "图元坐标 100% 来自入参；A3 图框 420x297，中文字体 simhei"}


@_guard
def export_dxf_html(path: str, out_dir: str) -> dict:
    """出图增强：把 DXF/DWG 导出为自包含可交互 HTML（带测量/图层工具，离线可开）。

    依赖本机已构建的 mlightcad cad-viewer CLI；未安装时抛中文错误说明前置条件。
    （此能力依赖外部 CLI，不属于核心六工具的必需路径）
    """
    path = _require_file(path, "图纸")
    out_dir = _require_dir(out_dir, "输出目录")
    import subprocess
    # 与源脚本 software_bridge.py 相同的本机已知路径
    root = os.path.join(os.path.expanduser("~"), ".dsh", "deepseek-web", "workspace",
                        "_oss_refs", "mlightcad__cad-viewer")
    cli = os.path.join(root, "packages", "cad-simple-viewer-cli", "dist", "cli.js")
    scr = os.path.join(root, "packages", "cad-simple-viewer-cli", "examples", "export-html.scr")
    node_dir = os.path.join(os.path.expanduser("~"), ".dsh", "dsh-runtimes",
                            "dsh-primary-runtime", "dependencies", "node", "bin")
    node = os.path.join(node_dir, "node.exe")
    if not (os.path.isfile(cli) and os.path.isfile(scr) and os.path.isfile(node)):
        raise EngineError("未检测到 mlightcad cad-viewer CLI（%s）。此增强能力需先构建该 CLI；"
                          "核心出图请用 draw_dxf 生成 DXF。" % root)
    env = os.environ.copy()
    env["PATH"] = node_dir + os.pathsep + env.get("PATH", "")
    env["PLAYWRIGHT_BROWSER_CHANNEL"] = "msedge"
    try:
        cp = subprocess.run([node, cli, "-i", path, "-s", scr, "-o", out_dir],
                            env=env, capture_output=True, text=True, encoding="utf-8",
                            errors="replace", timeout=180, cwd=root)
    except subprocess.TimeoutExpired:
        raise EngineError("HTML 导出超时（180 秒），请重试或检查图纸大小")
    except OSError as exc:
        raise EngineError("无法启动 HTML 导出进程：%s" % _friendly_error(exc))
    if cp.returncode != 0:
        tail = ((cp.stdout or "") + "\n" + (cp.stderr or ""))[-600:]
        raise EngineError("HTML 导出失败：%s" % tail)
    htmls = [{"path": os.path.join(out_dir, fn),
              "size": os.path.getsize(os.path.join(out_dir, fn))}
             for fn in sorted(os.listdir(out_dir)) if fn.lower().endswith(".html")]
    if not htmls:
        raise EngineError("导出完成但未找到 HTML 文件，请检查输出目录：%s" % out_dir)
    return {"source": path, "outputs": htmls, "engine": "mlightcad cad-viewer (Playwright + Edge)",
            "note": "几何 100% 来自 DXF 原始坐标，自包含 HTML 双击离线可开"}


# ================================================================ 读图


@_guard
def read_dxf(path: str, max_entities: int = 4000) -> dict:
    """读图：完整解析 DXF 的实体几何/图层/文字/尺寸/块与边界框，供画布渲染与属性面板。

    参数 max_entities 限制渲染实体数，防止画布卡顿（默认 4000）。
    返回 {"file","units","layers","layer_counts","layer_lengths","layer_colors",
    "entities","texts","dims","blocks","extents","entity_count","note"}。
    依据：实体坐标 100% 来自 DXF 原始值，渲染层不重新量尺寸。
    """
    ezdxf = _import("ezdxf", "DXF 读写")
    path = _require_file(path, "图纸")
    max_entities = _require_int(max_entities, "实体上限", default=4000, minimum=1)
    try:
        from ezdxf import bbox
        doc = ezdxf.readfile(path)
    except OSError as exc:
        raise EngineError("无法读取图纸「%s」：%s" % (path, _friendly_error(exc)))
    except Exception as exc:
        raise EngineError("DXF 解析失败，请确认文件是有效的 DXF：%s" % _friendly_error(exc))
    msp = doc.modelspace()

    entities, texts, dims, blocks = [], [], [], []
    layer_count, layer_len, layer_color = {}, {}, {}
    n = 0
    for lay_obj in doc.layers:
        try:
            layer_color[lay_obj.dxf.name] = int(lay_obj.dxf.color)
        except Exception:
            pass

    for e in msp:
        lay = getattr(e.dxf, "layer", "0")
        layer_count[lay] = layer_count.get(lay, 0) + 1
        t = e.dxftype()
        try:
            if t == "LINE" and n < max_entities:
                s, en = e.dxf.start, e.dxf.end
                entities.append({"t": "line", "layer": lay,
                                 "p": [round(s.x, 2), round(s.y, 2), round(en.x, 2), round(en.y, 2)]})
                layer_len[lay] = layer_len.get(lay, 0.0) + ((en.x - s.x) ** 2 + (en.y - s.y) ** 2) ** 0.5
                n += 1
            elif t == "LWPOLYLINE" and n < max_entities:
                pts = [[round(p[0], 2), round(p[1], 2)] for p in e.get_points("xy")]
                entities.append({"t": "poly", "layer": lay, "p": pts, "closed": bool(e.closed)})
                layer_len[lay] = layer_len.get(lay, 0.0) + sum(
                    ((pts[i + 1][0] - pts[i][0]) ** 2 + (pts[i + 1][1] - pts[i][1]) ** 2) ** 0.5
                    for i in range(len(pts) - 1))
                n += 1
            elif t == "CIRCLE" and n < max_entities:
                import math
                c = e.dxf.center
                entities.append({"t": "circle", "layer": lay,
                                 "p": [round(c.x, 2), round(c.y, 2), round(e.dxf.radius, 2)]})
                layer_len[lay] = layer_len.get(lay, 0.0) + 2 * math.pi * e.dxf.radius
                n += 1
            elif t == "ARC" and n < max_entities:
                c = e.dxf.center
                entities.append({"t": "arc", "layer": lay,
                                 "p": [round(c.x, 2), round(c.y, 2), round(e.dxf.radius, 2),
                                       round(float(e.dxf.start_angle), 2), round(float(e.dxf.end_angle), 2)]})
                n += 1
            elif t in ("TEXT", "MTEXT") and len(texts) < 600:
                ins = getattr(e.dxf, "insert", None)
                raw = e.text if t == "MTEXT" else e.dxf.text
                texts.append({"layer": lay,
                              "pos": [round(ins.x, 2), round(ins.y, 2)] if ins else [0, 0],
                              "text": str(raw)[:200]})
            elif t == "DIMENSION" and len(dims) < 600:
                try:
                    val = e.get_measurement()
                except Exception:
                    val = e.dxf.get("actual_measurement", None)
                mp = getattr(e.dxf, "text_midpoint", None)
                dims.append({"layer": lay,
                             "pos": [round(mp.x, 2), round(mp.y, 2)] if mp else [0, 0],
                             "measured": round(float(val), 2) if isinstance(val, (int, float)) else None,
                             "override": str(e.dxf.get("text", "")) or None})
            elif t == "INSERT" and len(blocks) < 400:
                ins = e.dxf.insert
                attrs = []
                try:
                    for a in e.attribs:
                        attrs.append([str(a.dxf.tag), str(a.dxf.text)[:120]])
                except Exception:
                    pass
                blocks.append({"layer": lay, "name": e.dxf.name,
                               "pos": [round(ins.x, 2), round(ins.y, 2)], "attrs": attrs[:20]})
        except Exception:
            continue

    ext = None
    try:
        b = bbox.extents(msp, fast=True)
        if b.has_data:
            ext = {"min": [round(b.extmin.x, 2), round(b.extmin.y, 2)],
                   "max": [round(b.extmax.x, 2), round(b.extmax.y, 2)],
                   "width": round(b.extmax.x - b.extmin.x, 2),
                   "height": round(b.extmax.y - b.extmin.y, 2)}
    except Exception:
        pass

    units = {0: "无单位", 1: "英寸", 2: "英尺", 4: "毫米", 5: "厘米", 6: "米"}.get(
        int(doc.header.get("$INSUNITS", 0)), str(doc.header.get("$INSUNITS", 0)))
    return {
        "file": path, "units": units,
        "layers": sorted(layer_count.keys()), "layer_counts": layer_count,
        "layer_lengths": {k: round(v, 2) for k, v in layer_len.items()},
        "layer_colors": layer_color,
        "entities": entities, "entity_count": sum(layer_count.values()),
        "rendered": len(entities), "texts": texts, "dims": dims, "blocks": blocks,
        "extents": ext,
        "note": "实体坐标 100%% 基于 DXF 原始值，渲染层不重新量尺寸；实体上限 %d" % max_entities,
    }


# ================================================================ 计算（几何精算）


@_guard
def measure_dxf(path: str) -> dict:
    """计算/读图：DXF 精确几何测量——图层、线段总长、闭合区域面积、边界框。

    数值 100% 基于 DXF 原始坐标，非视觉估算，可直接用于核对与算量。
    返回 {"file","units","layers","entity_count","layer_counts","layer_lengths",
    "closed_areas","total_area","extents","note"}。
    """
    ezdxf = _import("ezdxf", "DXF 读写")
    _shapely = _import("shapely", "几何计算")
    from shapely.geometry import Polygon
    path = _require_file(path, "图纸")
    try:
        doc = ezdxf.readfile(path)
    except Exception as exc:
        raise EngineError("无法读取/解析图纸「%s」：%s" % (path, _friendly_error(exc)))
    from ezdxf import bbox
    msp = doc.modelspace()

    layer_len, layer_count, areas = {}, {}, []
    for e in msp:
        lay = getattr(e.dxf, "layer", "0")
        layer_count[lay] = layer_count.get(lay, 0) + 1
        t = e.dxftype()
        try:
            if t == "LINE":
                s, en = e.dxf.start, e.dxf.end
                layer_len[lay] = layer_len.get(lay, 0.0) + ((en.x - s.x) ** 2 + (en.y - s.y) ** 2) ** 0.5
            elif t == "LWPOLYLINE":
                pts = [(p[0], p[1]) for p in e.get_points("xy")]
                layer_len[lay] = layer_len.get(lay, 0.0) + sum(
                    ((pts[i + 1][0] - pts[i][0]) ** 2 + (pts[i + 1][1] - pts[i][1]) ** 2) ** 0.5
                    for i in range(len(pts) - 1))
                if e.closed and len(pts) >= 3:
                    poly = Polygon(pts)
                    if poly.is_valid:
                        areas.append({"layer": lay, "area": round(poly.area, 2)})
            elif t == "CIRCLE":
                import math
                layer_len[lay] = layer_len.get(lay, 0.0) + 2 * math.pi * e.dxf.radius
        except Exception:
            continue

    ext = None
    try:
        b = bbox.extents(msp, fast=True)
        if b.has_data:
            ext = {"min": [round(b.extmin.x, 2), round(b.extmin.y, 2)],
                   "max": [round(b.extmax.x, 2), round(b.extmax.y, 2)],
                   "width": round(b.extmax.x - b.extmin.x, 2),
                   "height": round(b.extmax.y - b.extmin.y, 2)}
    except Exception:
        pass

    return {
        "file": path,
        "units": {0: "无单位", 1: "英寸", 2: "英尺", 4: "毫米", 5: "厘米", 6: "米"}.get(
            int(doc.header.get("$INSUNITS", 0)), str(doc.header.get("$INSUNITS", 0))),
        "layers": sorted(layer_count.keys()), "entity_count": sum(layer_count.values()),
        "layer_counts": layer_count,
        "layer_lengths": {k: round(v, 2) for k, v in layer_len.items()},
        "closed_areas": areas[:100],
        "total_area": round(sum(a["area"] for a in areas), 2),
        "extents": ext,
        "note": "数值 100% 基于 DXF 原始坐标，非视觉估算",
    }


@_guard
def calculate_geometry(path: str) -> dict:
    """计算工具入口：汇总 DXF 的长度与面积，给出可直接用的精算结论。

    在 measure_dxf 基础上提炼出「各图层长度 / 各闭合区面积 / 总面积 / 边界尺寸」，
    语义更适合计算面板直接展示。依据同 measure_dxf（原始坐标精算）。
    """
    measured = measure_dxf(path)
    if not measured.get("ok"):
        raise EngineError(measured.get("error") or "几何计算失败")
    d = measured["data"]
    return {
        "file": d["file"], "units": d["units"],
        "lengths_by_layer": d["layer_lengths"],
        "total_length": round(sum(d["layer_lengths"].values()), 2),
        "areas": d["closed_areas"], "total_area": d["total_area"],
        "bbox": d["extents"], "entity_count": d["entity_count"],
        "conclusion": "共 %d 个实体，%d 个闭合区，总面积 %.2f（单位：%s）" % (
            d["entity_count"], len(d["closed_areas"]), d["total_area"], d["units"]),
        "note": "长度/面积 100% 基于 DXF 原始坐标精算",
    }


# ================================================================ 深化


# 内置标准归档目录树：来源为工程资料归档通用体系（建设单位/监理/施工/竣工/竣工验收五卷）。
# 目的：不依赖筑业商业软件也能建出可直接放资料的目录体系；名目与源脚本筑业模板同构。
_BUILTIN_ARCHIVES = {
    "建筑归档目录": {
        "A 建设单位文件": {
            "A1 立项文件": {}, "A2 建设用地文件": {}, "A3 勘察设计文件": {},
            "A4 招投标及合同文件": {}, "A5 开工文件": {}, "A6 商务文件": {},
        },
        "B 监理单位文件": {
            "B1 监理管理文件": {}, "B2 进度控制文件": {}, "B3 质量控制文件": {},
            "B4 造价控制文件": {}, "B5 分包资质文件": {}, "B6 监理通知": {},
            "B7 合同管理文件": {},
        },
        "C 施工单位文件": {
            "C1 施工管理文件": {}, "C2 施工技术文件": {}, "C3 施工进度造价文件": {},
            "C4 施工物资文件": {}, "C5 施工记录": {}, "C6 施工试验记录": {},
            "C7 施工质量验收记录": {}, "C8 施工安全文件": {},
        },
        "D 竣工图": {
            "D1 建筑竣工图": {}, "D2 结构竣工图": {}, "D3 给排水竣工图": {},
            "D4 电气竣工图": {}, "D5 暖通竣工图": {},
        },
        "E 工程竣工验收文件": {
            "E1 竣工验收与备案文件": {}, "E2 工程移交文件": {}, "E3 工程保修文件": {},
        },
    },
    "市政归档目录": {
        "A 建设单位文件": {"A1 立项文件": {}, "A2 用地文件": {}, "A3 勘察设计文件": {},
                       "A4 招投标合同": {}, "A5 开工文件": {}},
        "B 监理单位文件": {"B1 监理管理": {}, "B2 质量控制": {}, "B3 进度造价": {}},
        "C 施工单位文件": {"C1 施工管理": {}, "C2 施工技术": {}, "C3 物资文件": {},
                       "C4 施工记录": {}, "C5 试验检测": {}, "C6 质量验收": {}, "C7 安全文件": {}},
        "D 竣工图": {"D1 道路竣工图": {}, "D2 桥梁竣工图": {}, "D3 管网竣工图": {}},
        "E 竣工验收文件": {"E1 竣工验收": {}, "E2 移交保修": {}},
    },
}


@_guard
def build_archive_tree(out_dir: str, template: str = "建筑归档目录", level: int = 3) -> dict:
    """深化：按标准归档目录模板，在 out_dir 真实创建项目资料目录树（幂等，已存在不重复建）。

    模板内置「建筑归档目录 / 市政归档目录」两套，来源为工程资料归档通用体系，
    不依赖筑业商业软件。level=展开层数（1 只建卷、2 建分部、3 建到子项、99 建全部）。
    返回 {"template","target_dirs","created_dirs","existed_dirs","level","out_dir","preview","note"}。
    """
    out_dir = _require_dir(out_dir, "归档根目录")
    level = _require_int(level, "展开层数", default=3, minimum=1)
    tpl = None
    for name, tree in _BUILTIN_ARCHIVES.items():
        if template and (template in name or name in template):
            tpl = (name, tree)
            break
    if tpl is None:
        raise EngineError("未知归档模板：%r。可用模板：%s" % (template, "、".join(_BUILTIN_ARCHIVES)))
    tpl_name, tree = tpl

    def safe(seg: str) -> str:
        return re.sub(r'[\\/:*?"<>|]', "_", str(seg)).strip()[:80] or "_"

    created, existed = [], 0

    def walk(node: dict, depth: int, parts: list):
        nonlocal existed
        for name, children in node.items():
            cur = parts + [safe(name)]
            if depth < level:
                full = os.path.join(out_dir, *cur)
                if os.path.isdir(full):
                    existed += 1
                else:
                    try:
                        os.makedirs(full, exist_ok=True)
                        created.append(full)
                    except OSError as exc:
                        raise EngineError("创建目录「%s」失败：%s" % (full, _friendly_error(exc)))
            if depth + 1 < level and isinstance(children, dict) and children:
                walk(children, depth + 1, cur)

    walk(tree, 0, [])
    return {
        "template": tpl_name, "level": level, "out_dir": out_dir,
        "target_dirs": len(created) + existed, "created_dirs": len(created),
        "existed_dirs": existed,
        "preview": [os.path.relpath(p, out_dir) for p in created[:12]],
        "note": "内置标准归档模板（无需筑业商业软件）；目录幂等，已存在不重复建",
    }


@_guard
def convert_template_to_docx(src: str, dst: str) -> dict:
    """深化：把品茗/通用 RTF 技术交底模板转成可编辑 docx，保留原排版（走 Word COM）。

    依赖 Microsoft Word（商业软件，本机需已安装）；未安装时抛中文错误说明。
    返回 {"out","size","note"}。
    """
    src = _require_file(src, "RTF 模板")
    if not isinstance(dst, str) or not dst.strip().lower().endswith(".docx"):
        raise EngineError("输出路径必须是 .docx 文件：%r" % dst)
    dst = os.path.abspath(dst.strip())
    _require_dir(os.path.dirname(dst), "输出目录")
    try:
        import win32com.client as win32
        import pythoncom
    except ModuleNotFoundError:
        raise EngineError("缺少 pywin32（win32com），无法调用 Word COM。请执行 pip install pywin32")
    pythoncom.CoInitialize()
    app = doc = None
    try:
        app = win32.DispatchEx("Word.Application")
        app.Visible = False
        app.DisplayAlerts = 0
        doc = app.Documents.Open(src, ConfirmConversions=False, ReadOnly=True, AddToRecentFiles=False)
        doc.SaveAs2(dst, 16)  # wdFormatDocumentDefault = docx
    except Exception as exc:
        raise EngineError("Word 转换 RTF 失败（请确认已安装 Microsoft Word）：%s" % _friendly_error(exc))
    finally:
        try:
            if doc is not None:
                doc.Close(False)
        except Exception:
            pass
        try:
            if app is not None:
                app.Quit()
        except Exception:
            pass
    if not os.path.isfile(dst):
        raise EngineError("RTF 转 docx 未生成文件：%s" % dst)
    return {"out": dst, "size": os.path.getsize(dst),
            "note": "经 Microsoft Word COM 转换，保留原排版，可直接进施工方案"}


# ================================================================ 建模


@_guard
def open_bim(path: str) -> dict:
    """建模：读取 IFC 模型，给出真实的构件统计、楼层与房间面积（ifcopenshell 开源实现）。

    返回 {"file","project","schema","element_counts","total_elements","storeys",
    "space_count","spaces","note"}。依据：数据直接来自 IFC 模型对象与属性集。
    """
    ifcopenshell = _import("ifcopenshell", "BIM/IFC")
    path = _require_file(path, "IFC 模型")
    if not path.lower().endswith(".ifc"):
        raise EngineError("模型文件应为 .ifc 格式：%s" % path)
    import ifcopenshell.util.element as ue
    try:
        model = ifcopenshell.open(path)
    except Exception as exc:
        raise EngineError("IFC 打开失败，请确认文件有效：%s" % _friendly_error(exc))

    projects = model.by_type("IfcProject")
    proj = projects[0] if projects else None
    name = (getattr(proj, "Name", None) if proj else None) or os.path.basename(path)
    counts = {}
    for t in ("IfcWall", "IfcWallStandardCase", "IfcSlab", "IfcBeam", "IfcColumn",
              "IfcDoor", "IfcWindow", "IfcStair", "IfcRoof", "IfcSpace",
              "IfcBuildingStorey", "IfcBuilding", "IfcSite", "IfcPipeSegment",
              "IfcDuctSegment", "IfcCableCarrierSegment"):
        n = len(model.by_type(t))
        if n:
            counts[t] = n

    storeys = []
    for st in model.by_type("IfcBuildingStorey"):
        elev = None
        try:
            elev = round(st.Elevation, 3) if st.Elevation is not None else None
        except Exception:
            pass
        storeys.append({"name": st.Name or "", "elevation": elev})

    spaces = []
    for sp in model.by_type("IfcSpace")[:200]:
        area = None
        try:
            for ps in ue.get_psets(sp).values():
                for k, v in ps.items():
                    if "Area" in k and isinstance(v, (int, float)):
                        area = round(float(v), 2)
                        break
                if area is not None:
                    break
        except Exception:
            pass
        spaces.append({"name": sp.Name or "", "area": area})

    return {"file": path, "project": name, "schema": model.schema,
            "element_counts": counts, "total_elements": sum(counts.values()),
            "storeys": storeys, "space_count": len(spaces), "spaces": spaces[:60],
            "note": "构件统计与房间面积直接来自 IFC 模型及其属性集"}


@_guard
def list_bim_elements(path: str, ifc_type: str = "", limit: int = 100) -> dict:
    """建模/算量：列出 IFC 构件及关键属性（供检查、算量、导出清单）。

    参数 ifc_type 为空时列出全部 IfcProduct；limit 限制条数。
    返回 {"file","ifc_type","returned","elements","note"}。
    """
    ifcopenshell = _import("ifcopenshell", "BIM/IFC")
    path = _require_file(path, "IFC 模型")
    limit = _require_int(limit, "返回条数", default=100, minimum=1)
    import ifcopenshell.util.element as ue
    try:
        model = ifcopenshell.open(path)
    except Exception as exc:
        raise EngineError("IFC 打开失败，请确认文件有效：%s" % _friendly_error(exc))
    elems = model.by_type(ifc_type) if ifc_type else model.by_type("IfcProduct")
    out = []
    for e in elems[:limit]:
        item = {"type": e.is_a(), "guid": getattr(e, "GlobalId", ""),
                "name": getattr(e, "Name", "") or ""}
        try:
            flat = {}
            for ps in ue.get_psets(e).values():
                for k, v in ps.items():
                    if isinstance(v, (str, int, float)) and len(flat) < 12:
                        flat[k] = v
            item["properties"] = flat
        except Exception:
            pass
        out.append(item)
    return {"file": path, "ifc_type": ifc_type or "IfcProduct", "returned": len(out),
            "elements": out, "note": "构件属性直接来自 IFC 属性集（PropertySet）"}


@_guard
def model_from_dxf(path: str, out_dir: str, height: float = 3000.0, mode: str = "extrude",
                   min_area: float = 1000.0, include_layers: list = None,
                   exclude_layers: list = None) -> dict:
    """建模：从 DXF 的闭合轮廓重建 3D 模型，导出 GLB + STL（自包含，ezdxf+shapely+trimesh）。

    参数
      path           : DXF 图纸路径；
      out_dir        : 输出目录（产出 model.glb / model.stl / report.json）；
      height         : 拉伸高度，单位同 DXF 图纸单位（默认 3000，即 mm 层高）；
      mode           : 目前支持 "extrude"（同一基准面拉伸）；
      min_area       : 最小轮廓面积阈值（过滤图例小符号与图框）；
      include/exclude_layers : 可选，只建模/排除指定图层。
    返回 {"source","profiles_total","layers_modeled","total_volume","scene_bbox",
    "outputs","note"}。依据：几何 100% 来自 DXF 原始坐标。
    """
    ezdxf = _import("ezdxf", "DXF 读写")
    trimesh = _import("trimesh", "三维重建")
    path = _require_file(path, "DXF 图纸")
    out_dir = _require_dir(out_dir, "模型输出目录")
    try:
        height = float(height)
    except (TypeError, ValueError):
        raise EngineError("拉伸高度必须是数字：%r" % height)
    if height <= 0:
        raise EngineError("拉伸高度必须大于 0：%r" % height)
    if mode != "extrude":
        raise EngineError("目前仅支持 extrude 拉伸模式，收到的是 %r" % mode)
    try:
        min_area = float(min_area)
    except (TypeError, ValueError):
        raise EngineError("最小面积阈值必须是数字：%r" % min_area)

    from shapely.geometry import Polygon
    try:
        doc = ezdxf.readfile(path)
    except Exception as exc:
        raise EngineError("无法读取 DXF 图纸：%s" % _friendly_error(exc))
    msp = doc.modelspace()
    inc = set(include_layers) if include_layers else None
    exc_set = set(exclude_layers) if exclude_layers else None
    # 默认排除图框/标注/文字等非建模图层
    default_exclude = {"图框", "标注", "文字", "0"}
    profiles = []
    for e in msp:
        if e.dxftype() != "LWPOLYLINE" or not e.closed:
            continue
        lay = getattr(e.dxf, "layer", "0")
        if inc is not None and lay not in inc:
            continue
        if lay in (exc_set or default_exclude):
            continue
        pts = [(p[0], p[1]) for p in e.get_points("xy")]
        if len(pts) < 3:
            continue
        poly = Polygon(pts)
        if poly.is_valid and poly.area >= min_area:
            profiles.append((lay, poly))
    if not profiles:
        raise EngineError("没有提取到可建模的闭合轮廓。可能原因：图元都在排除图层、图纸无闭合区域、"
                          "或 min_area=%s 过大。可指定 include_layers 或调小 min_area。" % min_area)

    scene = trimesh.Scene()
    for lay, poly in profiles:
        try:
            mesh = trimesh.creation.extrude_polygon(poly, height)
        except Exception as exc:
            raise EngineError("图层「%s」轮廓拉伸失败（可能自相交）：%s" % (lay, _friendly_error(exc)))
        scene.add_geometry(mesh, node_name=lay)
    if len(scene.geometry) == 0:
        raise EngineError("轮廓提取成功但三维重建失败")

    glb = os.path.join(out_dir, "model.glb")
    stl = os.path.join(out_dir, "model.stl")
    try:
        scene.export(glb)
    except Exception as exc:
        raise EngineError("导出 GLB 失败：%s" % _friendly_error(exc))
    try:
        scene.export(stl)
        stl_out = stl
    except Exception:
        stl_out = None
    bounds = scene.bounds
    report = {
        "source": os.path.abspath(path), "mode": mode, "extrude_height": height,
        "profiles_total": len(profiles), "layers_modeled": len(set(l for l, _ in profiles)),
        "scene_bbox": {"min": [round(float(x), 2) for x in bounds[0]],
                       "max": [round(float(x), 2) for x in bounds[1]]},
        "total_volume": round(float(sum(m.volume for m in scene.geometry.values())), 2),
        "outputs": {"glb": glb, "stl": stl_out},
        "note": "几何 100% 来自 DXF 原始坐标；单位为图纸原始单位，毫米需按 $INSUNITS 核对",
    }
    with open(os.path.join(out_dir, "report.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    return report


# ================================================================ 算量


@_guard
def takeoff_from_bim(path: str, group_by: str = "type") -> dict:
    """算量：基于 IFC 构件清单做数量统计，按构件类型/楼层/名称汇总，给出可直接用的清单。

    参数 group_by 支持 "type"（构件类型，默认）/"storey"（所属楼层）/"name"（构件名称）。
    返回 {"file","group_by","item_count","items","note"}。依据：统计直接取自 IFC 模型构件。
    """
    ifcopenshell = _import("ifcopenshell", "BIM/IFC")
    path = _require_file(path, "IFC 模型")
    if group_by not in ("type", "storey", "name"):
        raise EngineError("group_by 只能是 type / storey / name，收到的是 %r" % group_by)
    import ifcopenshell.util.element as ue
    try:
        model = ifcopenshell.open(path)
    except Exception as exc:
        raise EngineError("IFC 打开失败，请确认文件有效：%s" % _friendly_error(exc))

    elems = model.by_type("IfcProduct")
    agg = {}
    for e in elems:
        if group_by == "type":
            key = e.is_a()
        elif group_by == "name":
            key = getattr(e, "Name", None) or "(未命名)"
        else:
            key = "(未归属楼层)"
            try:
                for rel in getattr(e, "Decomposes", []) or []:
                    parent = getattr(rel, "RelatingObject", None)
                    if parent is not None and parent.is_a("IfcBuildingStorey"):
                        key = parent.Name or "(未命名楼层)"
                        break
            except Exception:
                pass
            if key == "(未归属楼层)":
                try:
                    Contained = getattr(e, "ContainedInStructure", []) or []
                    if Contained:
                        st = Contained[0].RelatingStructure
                        key = (getattr(st, "Name", None) or "(未命名楼层)")
                except Exception:
                    pass
        agg[key] = agg.get(key, 0) + 1

    items = [{"key": k, "count": v} for k, v in sorted(agg.items(), key=lambda x: -x[1])]
    return {"file": path, "group_by": group_by, "item_count": len(items),
            "total_products": len(elems), "items": items,
            "note": "数量统计直接来自 IFC 模型构件（IfcProduct），非估算"}


# DDC 开源技能库的内置领域表：本机未装 ddc 技能索引时的降级检索依据（11 个领域）
_BUILTIN_DDC_DOMAINS = {
    "造价与算量": "cost qto takeoff boq 工程量 清单 计价 cwicr estimate 算量",
    "BIM 与模型": "bim ifc model 建模 构件 碰撞 clash 模型校验 validation",
    "CAD 与图纸": "cad drawing dxf dwg 图纸 出图 深化 drawing-analyzer",
    "进度与计划": "schedule gantt 进度 计划 关键路径 critical-path 延误 delay",
    "质量与安全": "quality safety 质量 安全 隐患 inspection defect ncr 检查",
    "资料与文档": "document archive 资料 归档 报审 submittal 竣工 closeout",
    "合同与商务": "contract claim 合同 索赔 变更 change-order payment 商务",
    "绿色与碳": "carbon co2 碳 能耗 energy leed 绿建 sustainability",
    "数据与可视化": "data visualization dashboard 数据 报表 看板 kpi",
    "物资与供应链": "material procure 物资 采购 设备 equipment supply",
    "项目综合": "project management 项目 管理 风险 risk report 报告",
}


@_guard
def search_ddc_skills(query: str, limit: int = 10) -> dict:
    """算量辅助：检索本机已安装的 DDC 开源技能（231 个/MIT），找不到时用内置领域表给建议。

    扫描 ~/.dsh/skills/ddc-* 的 SKILL.md 描述做关键词匹配；结果带来源，可据此加载对应技能。
    返回 {"query","source","returned","items","note"}。
    """
    limit = _require_int(limit, "返回条数", default=10, minimum=1)
    query = (query or "").strip().lower()
    skills_dir = os.path.join(os.path.expanduser("~"), ".dsh", "skills")
    items = []
    source = "内置领域表（示例）"
    if os.path.isdir(skills_dir):
        for name in sorted(os.listdir(skills_dir)):
            if not name.startswith("ddc-"):
                continue
            sk = os.path.join(skills_dir, name, "SKILL.md")
            if not os.path.isfile(sk):
                continue
            try:
                with open(sk, encoding="utf-8") as fh:
                    head = fh.read(1200)
            except Exception:
                continue
            desc = ""
            m = re.search(r"^description:\s*(.+)$", head, re.M)
            if m:
                desc = m.group(1).strip()
            text = (name + " " + desc).lower()
            if not query or query in text or any(t and t in text for t in query.split()):
                items.append({"id": name, "description": desc[:160],
                              "path": sk, "source": "本机已安装 DDC 技能"})
        if items:
            source = "本机已安装 DDC 技能（~/.dsh/skills/ddc-*）"

    if not items:
        for domain, kws in _BUILTIN_DDC_DOMAINS.items():
            text = (domain + " " + kws).lower()
            hit = bool(query and query in text)
            if not query or hit:
                items.append({"domain": domain, "keywords": kws,
                              "source": "内置 DDC 领域表（示例，可安装 ddc-* 技能获得完整做法）"})

    items = items[:limit]
    return {"query": query, "source": source, "returned": len(items), "items": items,
            "note": "检索依据：本机已装 DDC 技能的 SKILL.md 描述；未命中时用内置 11 领域表给建议"}
