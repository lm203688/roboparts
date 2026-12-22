#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
interchangeability.py — 互换等价类查询层（报告 3.1 攻坚一）

这是一个 **只读派生视图**，不是新证据：
  - 不改 compose_core.py；不引入新引擎维度；不动 R0-R5 规则表。
  - 等价类完全从现有 morphology_graph.type_compat 现算
    （CompatibilityIndex.pair_verdict），因此随证据自动更新、可复现。

形式化（与 3.1 规格一致）：
    sig_ax(t)  = ( pair_verdict_ax(t, x)  for x in T_ax )   # 含自身位置
    t1 ≡ t2 (轴 ax)  ⇔  sig_ax(t1) == sig_ax(t2)

即：两个端口型在轴 ax 上观察等价，当且仅当它们对轴上**每一个**其他型
（含自身位置）的裁决向量完全一致。这是"语境化可互换"的正确形式化：
对任意语境 x，裁决一致 ⇒ 互换永不改变装配结果。

三条诚实性边界（发布前必须同时落地，见 --verify）：
  B1  孤立类型陷阱守卫：只有"至少一条非 unknown 边"的型才进入合并类。
      全 unknown 签名的型（互相不知道对方、也不知道任何第三方）绝不因
      签名相同而合并——它们各自成单例类并标记 isolated=True。
  B2  观察等价 ≠ 物理互换守卫：产物 level 恒为 "candidate"（候选级），
      绝不自称 "certified"（认证互换）。
  B3  专有接口不可判定标注：PROPRIETARY:* 型始终 proprietary=True、
      determinable=False，并在查询结果中显式注明。

性质（证据单调性，定理 1 同法）：
  签名是逐点单调的：追加证据只会让 sig(t)[x] 从 unknown 变为已知值，
  已知值永不被翻转。等价类划分本身**可以**因"追赶对齐"而变粗——这与
  规格"永不合并"的字面不符，但属诚实：两型现在确实行为一致。
  故性质测试以**签名逐点单调性**为闸门，把划分变粗作为诊断上报、不据此
  判红。（见 tests/property/test_interchangeability_classes.py）

用法：
  python scripts/interchangeability.py            # 生成 api/interchangeability_classes.json
  python scripts/interchangeability.py --verify   # 一致性自检（B1/B2/B3、划分合法性）
"""

from __future__ import annotations

import argparse
import io
import json
import os
import sys
from collections import defaultdict
from typing import Any, Dict, List, Tuple

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

from compose_core import AXES, PAIR_RANK, PAIR_VERDICTS, CompatIndex  # noqa: E402

SCHEMA = "interchangeability_classes/v1"
LEVEL = "candidate"  # B2：绝不自称认证互换
DISCLAIMER = (
    "候选级（candidate）：观察等价是“行为一致”的形式化，不等于物理可互换认证。"
    "本产物不构成任何“认证互换（certified interchangeability）”声明，"
    "实际装配前必须按 R0-R5 规则表完成逐对裁决。"
)

GRAPH_PATH = os.path.join(ROOT, "api", "morphology_graph.json")
OUT_PATH = os.path.join(ROOT, "api", "interchangeability_classes.json")


# ── 工具 ──────────────────────────────────────────────────────────────────
def _load_graph(path: str) -> Dict[str, Any]:
    with io.open(path, encoding="utf-8") as f:
        return json.load(f)


def _axis_types(graph: Dict[str, Any], axis: str) -> List[str]:
    """该轴全部端口型 id（按 id 排序，保证确定性）。"""
    return sorted(t["id"] for t in graph.get("port_types", []) if t.get("axis") == axis)


def is_proprietary(t: str) -> bool:
    """B3：专有接口（PROPRIETARY 命名空间）不可判定。"""
    return "PROPRIETARY" in t


def compute_signature(ci: CompatIndex, t: str, axis_types: List[str]) -> Tuple[str, ...]:
    """sig(t) = tuple(pair_verdict(t, x) for x in T_ax)（含自身位置）。"""
    return tuple(ci.pair_verdict(t, x)[0] for x in axis_types)


def has_non_unknown_edge(ci: CompatIndex, t: str, axis_types: List[str]) -> bool:
    """B1：存在 x != t 使 pair_verdict(t, x) != unknown（非自指、非 unknown）。"""
    return any(x != t and ci.pair_verdict(t, x)[0] != "unknown" for x in axis_types)


def derive_axis(ci: CompatIndex, axis: str, graph: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """对单轴推导等价类。返回 (classes, stats)。"""
    tset = _axis_types(graph, axis)
    sigs = {t: compute_signature(ci, t, tset) for t in tset}

    # 按签名分组（键为签名元组，排序保证确定性）
    groups: Dict[Tuple[str, ...], List[str]] = defaultdict(list)
    for t in tset:
        groups[sigs[t]].append(t)

    classes: List[Dict[str, Any]] = []
    stats: Dict[str, Any] = {
        "type_count": len(tset),
        "raw_group_count": len(groups),
        "grounded_class_count": 0,
        "multi_member_class_count": 0,
        "isolated_count": 0,
        "proprietary_count": sum(1 for t in tset if is_proprietary(t)),
        "class_count": 0,
    }

    for sig in sorted(groups):
        members = sorted(groups[sig])
        # B3：专有接口永不进入合并类（强制归入孤立侧）
        grounded = [t for t in members if has_non_unknown_edge(ci, t, tset) and not is_proprietary(t)]
        isolated = [t for t in members if not has_non_unknown_edge(ci, t, tset) or is_proprietary(t)]

        if len(grounded) >= 2:
            # B1 通过：多个非孤立型共享同一签名 → 候选互换类
            stats["grounded_class_count"] += 1
            stats["multi_member_class_count"] += 1
            classes.append({
                "members": grounded,
                "size": len(grounded),
                "signature": list(sig),
                "grounded": True,
                "isolated": False,
                "proprietary": any(is_proprietary(t) for t in grounded),
                "determinable": True,
            })
        else:
            # 0 或 1 个非孤立型：各自单例（不与他人合并）
            for t in grounded:
                classes.append({
                    "members": [t], "size": 1, "signature": list(sig),
                    "grounded": True, "isolated": False,
                    "proprietary": is_proprietary(t), "determinable": True,
                })

        # B1 陷阱守卫：孤立型一律单例并显式标记
        for t in isolated:
            stats["isolated_count"] += 1
            classes.append({
                "members": [t], "size": 1, "signature": list(sig),
                "grounded": False, "isolated": True,
                "proprietary": is_proprietary(t),
                "determinable": False,  # B3：不可判定
            })

    stats["class_count"] = len(classes)
    return classes, stats


# ── 主构建 ────────────────────────────────────────────────────────────────
def build(graph_path: str = GRAPH_PATH, out_path: str = OUT_PATH) -> Dict[str, Any]:
    graph = _load_graph(graph_path)
    ci = CompatIndex(graph.get("type_compat") or [])

    axes: Dict[str, Any] = {}
    total_classes = total_iso = total_multi = 0
    for axis in AXES:
        classes, stats = derive_axis(ci, axis, graph)
        axes[axis] = {
            "type_count": stats["type_count"],
            "signature_width": stats["type_count"],
            "classes": classes,
            "stats": stats,
        }
        total_classes += stats["class_count"]
        total_iso += stats["isolated_count"]
        total_multi += stats["multi_member_class_count"]

    doc: Dict[str, Any] = {
        "schema": SCHEMA,
        "level": LEVEL,                 # B2
        "disclaimer": DISCLAIMER,       # B2
        "axes": axes,
        "meta": {
            "derived_from": "morphology_graph.type_compat",
            "derived_from_count": len(graph.get("type_compat") or []),
            "port_types_total": len(graph.get("port_types") or []),
            "class_count_total": total_classes,
            "isolated_count_total": total_iso,
            "multi_member_class_count_total": total_multi,
            "deterministic": True,      # 无随机、无时间戳，字节级可复现
        },
    }
    with io.open(out_path, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return doc


# ── 一致性自检（B1/B2/B3、划分合法性） ───────────────────────────────────
def verify(graph_path: str = GRAPH_PATH) -> Tuple[bool, List[str]]:
    problems: List[str] = []
    graph = _load_graph(graph_path)
    ci = CompatIndex(graph.get("type_compat") or [])
    doc = build(graph_path, OUT_PATH)

    # B2
    if doc.get("level") != LEVEL:
        problems.append(f"B2: level 应为 '{LEVEL}'，实为 {doc.get('level')!r}")
    if not doc.get("disclaimer"):
        problems.append("B2: disclaimer 为空")

    # 各轴划分合法性 + B1/B3
    seen_any: Dict[str, List[str]] = defaultdict(list)
    for axis, spec in doc["axes"].items():
        tset = _axis_types(graph, axis)
        members_seen: List[str] = []
        for cls in spec["classes"]:
            ms = cls["members"]
            if not ms:
                problems.append(f"[{axis}] 空类")
                continue
            if cls["size"] != len(ms):
                problems.append(f"[{axis}] size 与实际成员数不符")
            if len(ms) >= 2:
                # 多成员类：全部必须 grounded 且非专有（B1、B3）
                if cls.get("isolated"):
                    problems.append(f"[{axis}] B1: 多成员类含 isolated 成员 {ms}")
                if cls.get("proprietary"):
                    problems.append(f"[{axis}] B3: 多成员类含专有成员 {ms}")
                if not cls.get("determinable"):
                    problems.append(f"[{axis}] B3: 多成员类不可判定 {ms}")
            for m in ms:
                if m in members_seen:
                    problems.append(f"[{axis}] 划分不合法：{m} 重复出现")
                members_seen.append(m)
                seen_any[axis].append(m)
            if cls.get("proprietary") and cls.get("determinable"):
                problems.append(f"[{axis}] B3: 专有成员却标 determinable {ms}")
            if cls.get("isolated") and not cls.get("grounded"):
                # 孤立型必须 deterministic=False（B1 配套）
                if cls.get("determinable"):
                    problems.append(f"[{axis}] B1: isolated 却 determinable {ms}")
        # 覆盖性：该轴每个型恰好出现一次
        missing = [t for t in tset if t not in members_seen]
        if missing:
            problems.append(f"[{axis}] 覆盖性：缺失 {missing}")
        if len(members_seen) != len(tset):
            problems.append(f"[{axis}] 覆盖性：出现 {len(members_seen)} != {len(tset)}")

    return (len(problems) == 0), problems


# ── CLI ───────────────────────────────────────────────────────────────────
def main() -> int:
    ap = argparse.ArgumentParser(description="互换等价类查询层（只读派生视图）")
    ap.add_argument("--verify", action="store_true", help="运行一致性自检（B1/B2/B3、划分合法性）")
    ap.add_argument("--graph", default=GRAPH_PATH, help="morphology_graph.json 路径")
    ap.add_argument("--out", default=OUT_PATH, help="输出路径")
    args = ap.parse_args()

    ok, problems = verify(args.graph)
    if args.verify:
        if ok:
            print("VERIFY OK: B1/B2/B3 与划分合法性全部通过")
        else:
            print("VERIFY FAIL:")
            for p in problems:
                print("  -", p)
        return 0 if ok else 1

    doc = build(args.graph, args.out)
    print(json.dumps({
        "schema": doc["schema"],
        "level": doc["level"],
        "port_types_total": doc["meta"]["port_types_total"],
        "class_count_total": doc["meta"]["class_count_total"],
        "isolated_count_total": doc["meta"]["isolated_count_total"],
        "multi_member_class_count_total": doc["meta"]["multi_member_class_count_total"],
        "verify_ok": ok,
        "out": args.out,
    }, ensure_ascii=False, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
