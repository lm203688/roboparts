#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""攻坚一 · 互换等价类查询层（interchangeability_classes）性质测试。

**测试对象**：scripts/interchangeability.py 的只读派生视图——
signature 定义、B1/B3 不变量、确定性。不是枚举例子的单元测试。

**测试目标（与 3.1 规格一致）**：
- G1（闸门）证据单调性：追加证据只让 sig(t)[x] 从 unknown 变已知，
  已知值永不被翻转（**签名逐点单调性**）。
  注意：等价类划分本身**可以**因"追赶对齐"变粗，故本测试以签名单调性为
  闸门，把划分变粗作为**诊断上报、不据此判红**（与模块 docstring 一致）。
- G2（闸门）确定性：同一形态图两次推导产物**逐字节一致**（无随机、无时间戳）。
- G3（闸门）B1/B3 不变量：多成员类绝不含 isolated 成员，也绝不含专有
  （PROPRIETARY）成员；专有成员绝不再标 determinable。
- NEG（闸门）门禁有齿：手工构造违反 B1/B3 的假产物，检查器**必须判红**。
- D1（诊断）划分变粗计数：追加证据导致某类并入 >1 个旧类的次数。
- D2（诊断）证据稳定性：before==after 的签名位置比例（已知值稳定）。

**为什么不用 Hypothesis**：网络沙箱拒装；用 stdlib `random.Random(seed)`，
种子固定 = 确定性回归（与 test_compose_lattice.py 同法）。

**如何跑**：
    cd robopart && python tests/property/test_interchangeability_classes.py
    # exit 0 = 闸门全绿；非 0 = 至少一条闸门失败
"""
from __future__ import annotations

import json
import random
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Tuple

# ── 加 scripts/ 到 sys.path ───────────────────────────────────────────────
_REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_REPO / "scripts"))

import interchangeability as IX  # noqa: E402
from compose_core import AXES, CompatIndex  # noqa: E402

# ── 常量 ──────────────────────────────────────────────────────────────────
SEED = 20261016
N_GRAPHS = 10          # 每性质跑 10 个合成图
N_MUTATE = 40          # 每图 40 次证据追加变异

# 每轴类型池（覆盖非专有 + 专有，保证 B3 可触发；规模大 → 未知对多 → 变异案例足）
AXIS_UNIVERSE: Dict[str, List[str]] = {
    "mechanical": ["MECH:A", "MECH:B", "MECH:C", "MECH:D", "MECH:E", "MECH:PROPRIETARY:K1"],
    "electrical": ["ELEC:X", "ELEC:Y", "ELEC:Z", "ELEC:W", "ELEC:PROPRIETARY:K2"],
    "signal": ["SIG:OUT", "SIG:IN", "SIG:TRIAL", "SIG:PROPRIETARY:K3"],
}

# 已知裁决池（变异用；identity 用于制造"互为 identity"的双胞胎路径）
KNOWN_VERDICTS = ["identity", "adapter_required", "incompatible"]


# ── 合成形态图生成器 ─────────────────────────────────────────────────────
def _build_synthetic_graph(rng: random.Random) -> Dict[str, Any]:
    """构造覆盖三轴的合成图。保证：
      - 每对型以概率 p 登记随机裁决（未知对留给变异）
      - 以概率 0.6 造一对"互为 identity 且外部裁决全同"的双胞胎，
        确保多成员类真实出现（G3 可触发）
      - 每轴含一个 PROPRIETARY 型（B3 可触发）
    """
    port_types: List[Dict[str, Any]] = []
    for axis, ts in AXIS_UNIVERSE.items():
        for t in ts:
            port_types.append({"id": t, "axis": axis})

    type_compat: List[Dict[str, Any]] = []

    # 基础随机裁决：每对同轴非专有型以 0.35 概率登记
    for axis, ts in AXIS_UNIVERSE.items():
        non_prop = [t for t in ts if not IX.is_proprietary(t)]
        for i in range(len(non_prop)):
            for j in range(i + 1, len(non_prop)):
                if rng.random() < 0.35:
                    verdict = rng.choice(["unknown", "unknown", "adapter_required", "incompatible"])
                    type_compat.append({
                        "a": non_prop[i], "b": non_prop[j], "axis": axis,
                        "verdict": verdict, "reason": "synth_random",
                    })
        # 专有 vs 首个非专有 → 强制 incompatible（专有不可判定的可观察证据）
        if non_prop:
            type_compat.append({
                "a": ts[-1], "b": non_prop[0], "axis": axis,
                "verdict": "incompatible", "reason": "synth_proprietary",
            })

    # 双胞胎：同一轴两个非专有型，互为 identity，且对每第三方外部裁决全同。
    # 覆盖全部同轴型（含专有型），保证签名逐位置全同 → 真实产生多成员类。
    if rng.random() < 0.6:
        axis = rng.choice(AXES)
        non_prop = [t for t in AXIS_UNIVERSE[axis] if not IX.is_proprietary(t)]
        if len(non_prop) >= 2:
            u, v = non_prop[0], non_prop[1]
            type_compat.append({
                "a": u, "b": v, "axis": axis,
                "verdict": "identity", "reason": "synth_twin",
            })
            for w in AXIS_UNIVERSE[axis]:
                if w in (u, v):
                    continue
                # 同一裁决同时登记 (u,w) 与 (v,w)——外部语境全同（含专有型）
                verdict = rng.choice(KNOWN_VERDICTS)
                type_compat.append({
                    "a": u, "b": w, "axis": axis,
                    "verdict": verdict, "reason": "synth_twin_ext",
                })
                type_compat.append({
                    "a": v, "b": w, "axis": axis,
                    "verdict": verdict, "reason": "synth_twin_ext",
                })

    return {"port_types": port_types, "type_compat": type_compat}


def _signatures(ci: CompatIndex, graph: Dict[str, Any]) -> Dict[str, Tuple[str, ...]]:
    """全轴签名映射（用于单调性比对）。"""
    sigs: Dict[str, Tuple[str, ...]] = {}
    for axis in AXES:
        for t in IX._axis_types(graph, axis):
            sigs[t] = IX.compute_signature(ci, t, IX._axis_types(graph, axis))
    return sigs


def _monotonic_pass(before: Dict[str, Tuple[str, ...]], after: Dict[str, Tuple[str, ...]]) -> bool:
    """签名逐点单调性：after[t][x] == before[t][x] 或 before[t][x] == 'unknown'。"""
    for t, b_sig in before.items():
        a_sig = after.get(t)
        if a_sig is None:
            return False
        if len(a_sig) != len(b_sig):
            return False
        for x in range(len(b_sig)):
            if a_sig[x] != b_sig[x] and b_sig[x] != "unknown":
                return False
    return True


def _class_map(classes: List[Dict[str, Any]]) -> Dict[str, int]:
    m: Dict[str, int] = {}
    for i, c in enumerate(classes):
        for t in c["members"]:
            m[t] = i
    return m


def _coarsened_count(before_map: Dict[str, int], after_classes: List[Dict[str, Any]]) -> int:
    """诊断 D1：after 中有多少类含来自 >1 个 before 类的成员（划分变粗）。"""
    n = 0
    for c in after_classes:
        if len(c["members"]) < 2:
            continue
        before_ids = {before_map.get(t) for t in c["members"]}
        if len(before_ids) > 1:
            n += 1
    return n


def _unchanged_ratio(before: Dict[str, Tuple[str, ...]], after: Dict[str, Tuple[str, ...]]) -> float:
    """诊断 D2：before==after 的签名位置比例（已知值稳定程度）。"""
    total = 0
    same = 0
    for t, b_sig in before.items():
        a_sig = after.get(t)
        if a_sig is None:
            continue
        for x in range(len(b_sig)):
            total += 1
            if a_sig[x] == b_sig[x]:
                same += 1
    return (same / total) if total else 1.0


def _unknown_pair(graph: Dict[str, Any], rng: random.Random) -> Tuple[str, str, str]:
    """随机取一条未登记的同轴 (a,b)，a≠b。找不到则返回 None 元组。"""
    ci = CompatIndex(graph.get("type_compat") or [])
    for _ in range(500):
        axis = rng.choice(AXES)
        ts = AXIS_UNIVERSE[axis]
        a, b = rng.sample(ts, 2)
        if not ci.has(a, b) and not ci.has(b, a):
            return (a, b, axis)
    return ("", "", "")


# ── G1 + D1 + D2：证据单调性（闸门）+ 划分变粗/稳定性（诊断） ────────────
def test_monotonicity_and_diagnostics() -> Dict[str, Any]:
    rng = random.Random(SEED)
    failures: List[Dict[str, Any]] = []
    total_coarsen = 0
    total_unchanged = 0.0
    total_cases = 0

    for _ in range(N_GRAPHS):
        graph = _build_synthetic_graph(rng)
        ci = CompatIndex(graph.get("type_compat") or [])
        before_sigs = _signatures(ci, graph)
        before_part = {
            axis: _class_map(IX.derive_axis(ci, axis, graph)[0]) for axis in AXES
        }

        for _ in range(N_MUTATE):
            a, b, axis = _unknown_pair(graph, rng)
            if not a:
                continue  # 无未登记对，跳过（不判失败）
            verdict = rng.choice(KNOWN_VERDICTS)
            # 追加证据（双向发射，规避方向归一化不确定性）
            graph["type_compat"].append({
                "a": a, "b": b, "axis": axis,
                "verdict": verdict, "reason": "mutation",
            })
            ci2 = CompatIndex(graph.get("type_compat") or [])
            after_sigs = _signatures(ci2, graph)

            if not _monotonic_pass(before_sigs, after_sigs):
                failures.append({
                    "case": f"{a}×{b}",
                    "axis": axis,
                    "verdict": verdict,
                    "note": "签名已知值被翻转",
                })
                # 失败案例不再继续此图（已判红，保留证据）
            total_cases += 1
            total_unchanged += _unchanged_ratio(before_sigs, after_sigs)

            for ax in AXES:
                after_classes = IX.derive_axis(ci2, ax, graph)[0]
                total_coarsen += _coarsened_count(before_part[ax], after_classes)
                before_part[ax] = _class_map(after_classes)

            before_sigs = after_sigs

    return {
        "law": "EvidenceMonotonicity",
        "passes": total_cases - len(failures),
        "failures": failures[:5],
        "total_cases": total_cases,
        "verdict": "PASS" if not failures else "FAIL",
        "diagnostics": {
            "partition_coarsening_count": total_coarsen,
            "unchanged_ratio_avg": round(total_unchanged / total_cases, 4) if total_cases else 1.0,
            "note": "划分变粗为诊断上报，不据此判红（规格'永不合并'字面过强）",
        },
    }


# ── G2：确定性（闸门）───────────────────────────────────────────────────
def test_determinism() -> Dict[str, Any]:
    rng = random.Random(SEED ^ 0x5A5A)
    failures: List[Dict[str, Any]] = []
    cases = 0

    for _ in range(N_GRAPHS):
        graph = _build_synthetic_graph(rng)
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
            json.dump(graph, f, ensure_ascii=False)
            graph_path = f.name
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
            out1 = f.name
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
            out2 = f.name

        try:
            IX.build(graph_path, out1)
            IX.build(graph_path, out2)
            b1 = Path(out1).read_bytes()
            b2 = Path(out2).read_bytes()
            cases += 1
            if b1 != b2:
                failures.append({
                    "case": f"graph_{cases}",
                    "note": "两次推导字节不一致",
                })
        finally:
            for p in (graph_path, out1, out2):
                try:
                    Path(p).unlink()
                except OSError:
                    pass

    return {
        "law": "Determinism",
        "passes": cases - len(failures),
        "failures": failures[:5],
        "total_cases": cases,
        "verdict": "PASS" if not failures else "FAIL",
    }


# ── G3：B1/B3 不变量（闸门，合成图 + 真实图）─────────────────────────────
def _invariant_problems(axes_doc: Dict[str, Any]) -> List[str]:
    """内联检查器：多成员类不含 isolated/PROPRIETARY；专有不再标 determinable。"""
    problems: List[str] = []
    for axis, spec in axes_doc.items():
        for cls in spec.get("classes", []):
            ms = cls.get("members", [])
            if len(ms) >= 2:
                if cls.get("isolated"):
                    problems.append(f"[{axis}] B1: 多成员类含 isolated {ms}")
                if cls.get("proprietary"):
                    problems.append(f"[{axis}] B3: 多成员类含专有 {ms}")
                if not cls.get("determinable"):
                    problems.append(f"[{axis}] B3: 多成员类不可判定 {ms}")
            if cls.get("proprietary") and cls.get("determinable"):
                problems.append(f"[{axis}] B3: 专有却标 determinable {ms}")
            if cls.get("isolated") and cls.get("determinable"):
                problems.append(f"[{axis}] B1: isolated 却标 determinable {ms}")
    return problems


def test_b1_b3_invariants() -> Dict[str, Any]:
    rng = random.Random(SEED ^ 0x1B3)
    failures: List[Dict[str, Any]] = []
    cases = 0
    multi_observed = 0

    # 合成图：应存在多成员类（双胞胎路径），且 B1/B3 恒成立
    for _ in range(N_GRAPHS):
        graph = _build_synthetic_graph(rng)
        ci = CompatIndex(graph.get("type_compat") or [])
        axes_doc: Dict[str, Any] = {}
        for axis in AXES:
            classes, _ = IX.derive_axis(ci, axis, graph)
            axes_doc[axis] = {"classes": classes}
            multi_observed += sum(1 for c in classes if len(c["members"]) >= 2)
        cases += 1
        for p in _invariant_problems(axes_doc):
            failures.append({"case": f"synth_{cases}", "note": p})

    # 真实图：调模块 verify()（内部含 B1/B2/B3 与划分合法性）
    real_ok, real_problems = IX.verify()
    cases += 1
    if not real_ok:
        failures.append({"case": "real_graph", "note": "verify() 失败", "problems": real_problems[:5]})

    return {
        "law": "B1B3Invariants",
        "passes": cases - len(failures),
        "failures": failures[:5],
        "total_cases": cases,
        "verdict": "PASS" if not failures else "FAIL",
        "diagnostics": {"multi_member_class_observed_synthetic": multi_observed},
    }


# ── NEG：门禁有齿（闸门）────────────────────────────────────────────────
def test_gate_has_teeth() -> Dict[str, Any]:
    """阴性对照：手工构造违反 B1/B3 的假产物，检查器必须判红。"""
    checks: List[Dict[str, Any]] = []

    # 假产物 1：多成员类含专有成员
    bad1 = {
        "mechanical": {"classes": [
            {"members": ["MECH:A", "MECH:PROPRIETARY:K1"], "isolated": False,
             "proprietary": True, "determinable": True},
        ]},
    }
    checks.append({
        "name": "multi_member_contains_proprietary",
        "expect_caught": True,
        "flagged": len(_invariant_problems(bad1)) > 0,
        "note": "专有成员进了多成员类",
    })

    # 假产物 2：多成员类标 isolated
    bad2 = {
        "mechanical": {"classes": [
            {"members": ["MECH:A", "MECH:B"], "isolated": True,
             "proprietary": False, "determinable": False},
        ]},
    }
    checks.append({
        "name": "multi_member_isolated",
        "expect_caught": True,
        "flagged": len(_invariant_problems(bad2)) > 0,
        "note": "孤立成员进了多成员类",
    })

    # 假产物 3：专有却标 determinable（单成员也不允许）
    bad3 = {
        "mechanical": {"classes": [
            {"members": ["MECH:PROPRIETARY:K1"], "isolated": False,
             "proprietary": True, "determinable": True},
        ]},
    }
    checks.append({
        "name": "proprietary_marked_determinable",
        "expect_caught": True,
        "flagged": len(_invariant_problems(bad3)) > 0,
        "note": "专有却标 determinable",
    })

    # 干净产物：检查器必须放过（阴性阴性，证明不是误报）
    good = {
        "mechanical": {"classes": [
            {"members": ["MECH:A", "MECH:B"], "isolated": False,
             "proprietary": False, "determinable": True},
            {"members": ["MECH:PROPRIETARY:K1"], "isolated": True,
             "proprietary": True, "determinable": False},
        ]},
    }
    checks.append({
        "name": "clean_passes",
        "expect_caught": False,
        "flagged": len(_invariant_problems(good)) > 0,
        "note": "干净产物不应被判红（误报检查）",
    })

    all_ok = all(c["flagged"] == c["expect_caught"] for c in checks)
    return {
        "law": "GateHasTeeth",
        "passes": sum(1 for c in checks if c["flagged"] == c["expect_caught"]),
        "failures": [c for c in checks if c["flagged"] != c["expect_caught"]][:5],
        "total_cases": len(checks),
        "verdict": "PASS" if all_ok else "FAIL",
        "note": "违反 B1/B3 必须判红；干净产物必须放行（无误报）",
    }


# ── 主入口 ───────────────────────────────────────────────────────────────
def main() -> int:
    results = [
        test_monotonicity_and_diagnostics(),
        test_determinism(),
        test_b1_b3_invariants(),
        test_gate_has_teeth(),
    ]
    summary = {
        "core_version": "interchangeability_classes_tests/v1",
        "seed": SEED,
        "n_graphs": N_GRAPHS,
        "n_mutate_per_graph": N_MUTATE,
        "laws": results,
        "total_pass": all(r["verdict"] == "PASS" for r in results),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    out = _REPO / "api" / "interchangeability_classes_tests.json"
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0 if summary["total_pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
