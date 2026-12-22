"""robomind_adapter.py — RoboMIND2.0 → RoboParts embodied-episode 适配器 (v1)

用途：把 RoboMIND2.0 的 ``trajectory.hdf5``（任意平台）归一化为 RoboParts
可消费的 embodied-episode 清单。只做「探测 + 归一化 + 校验 + 清单」，不做训练。

诚实边界（写进代码，避免虚构）：
  - 本适配器只消费 RoboMIND2.0 的 HDF5（操作任务口径：language_instruction +
    多视角图像 + 各关节/底盘通道）。**不消费** 36 列动作 CSV
    （BONES-SEED / LAFAN1_Retargeting / MotionDecode 是另一模态，资产登记
    已明确不与本批混用）。
  - **不打包数据本体**：许可红线（RoboMIND2.0 上游通行口径 Apache-2.0，正式
    使用前需确认）。本模块只产出清单/索引，不复制、不上传、不落 git 数据本体。
  - RoboParts 当前**没有训练循环**（scripts/ 零 h5py/torch.Dataset 消费代码），
    因此本模块产出的是「归一化后可消费的清单 + 索引」，不是"开始训练"。
    未来训练循环接入时，以本模块的 schema 为输入契约。

依赖：h5py + numpy（均已验证可用）。纯 stdlib 之外零额外依赖。

用法：
    python scripts/lib/robomind_adapter.py --self-test            # 单文件自测
    python scripts/lib/robomind_adapter.py --root <dir> --out <json>   # 全平台索引
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from typing import Any

import h5py
import numpy as np

SCHEMA = "roboparts.embodied.episode/v1"
INDEX_SCHEMA = "roboparts.embodied.index/v1"

# RoboMIND2.0 汇总仓 data/ 下 12 个平台目录（实测 2026-11-28）
PLATFORMS = [
    "tienkung",
    "tienyi",
    "tienyi_mobile",
    "agilex",
    "agilex_mobile",
    "franka",
    "franka_sim",
    "tienkung_sim",
    "ur",
    "ur_dex",
    "ark",
    "ark_mobile",
]

# 通道名 -> 语义分类（_align 后缀为对齐后数据，_raw 为原始；manifest 只收 _align）
_CHANNEL_KIND: dict[str, str] = {
    "arm_left_position": "joint_positions",
    "arm_right_position": "joint_positions",
    "arm_single_position": "joint_positions",
    "end_effector_left_position": "end_effector_position",
    "end_effector_right_position": "end_effector_position",
    "end_effector_single_position": "end_effector_position",
    "end_effector_left_pose": "end_effector_pose",
    "end_effector_right_pose": "end_effector_pose",
    "end_effector_single_pose": "end_effector_pose",
    "head_position": "joint_positions",
    "waist_position": "joint_positions",
    "leg_left_position": "joint_positions",
    "leg_right_position": "joint_positions",
    "chassis_pose": "chassis_pose",
    "chassis_twist": "chassis_twist",
}


def _locate_default_root() -> str:
    """定位数据集根目录。环境变量优先，否则用项目内 intel/datasets/RoboMIND2.0。"""
    env = os.environ.get("ROBOMIND2_ROOT")
    if env:
        return env
    here = os.path.dirname(os.path.abspath(__file__))
    # here = <项目根>/scripts/lib  →  上溯两层得项目根
    proj = os.path.dirname(os.path.dirname(here))
    return os.path.join(proj, "intel", "datasets", "RoboMIND2.0")


def _channel_kind(name: str) -> str | None:
    # 去掉 _align/_raw 后缀后查表
    for suffix in ("_align", "_raw"):
        if name.endswith(suffix):
            base = name[: -len(suffix)]
            return _CHANNEL_KIND.get(base)
    return _CHANNEL_KIND.get(name)


def probe_hdf5(path: str) -> dict[str, Any]:
    """探测单个 trajectory.hdf5，返回归一化 episode 记录。"""
    with h5py.File(path, "r") as f:
        # metadata 属性（language_instruction 等在 attrs，实测确认）
        md = dict(f.get("metadata", {}).attrs) if "metadata" in f else {}
        channels: list[dict[str, Any]] = []
        empty_channels: list[dict[str, Any]] = []
        n_frames: int | None = None
        timestamps: np.ndarray | None = None

        # 遍历 master/puppet 下的 *_align / *_raw 通道
        for group_name in ("master", "puppet"):
            if group_name not in f:
                continue
            group = f[group_name]
            for name, sub in group.items():
                kind = _channel_kind(name)
                if kind is None or "data" not in sub:
                    continue
                dset = sub["data"]
                shape = tuple(dset.shape)
                n = shape[0] if len(shape) == 2 else (shape[0] if shape else 0)
                if n == 0:
                    empty_channels.append(
                        {"group": group_name, "name": name, "kind": kind, "shape": shape}
                    )
                    continue
                dof = shape[1] if len(shape) >= 2 else 1
                channels.append(
                    {
                        "group": group_name,
                        "name": name,
                        "kind": kind,
                        "shape": list(shape),
                        "dof": int(dof),
                        "n": int(n),
                        "dtype": str(dset.dtype),
                    }
                )
                if n_frames is None:
                    n_frames = n
                if "timestamp" in sub and timestamps is None:
                    ts = np.asarray(sub["timestamp"])
                    if ts.size:
                        timestamps = ts

        # 相机
        cameras: dict[str, list[str]] = {"color": [], "depth": []}
        if "camera_observations" in f:
            co = f["camera_observations"]
            if "color_images" in co:
                cameras["color"] = sorted(co["color_images"].keys())
            if "depth_images" in co:
                cameras["depth"] = sorted(co["depth_images"].keys())

        duration_s: float | None = None
        fps_est: float | None = None
        if timestamps is not None and timestamps.size > 1:
            span = float(timestamps[-1] - timestamps[0])
            if span > 0:
                duration_s = span
                fps_est = (len(timestamps) - 1) / span

        # 校验：n_frames 一致性（各通道应同长，除空通道）
        mismatched = [
            c for c in channels if n_frames is not None and c["n"] != n_frames
        ]

        return {
            "schema": SCHEMA,
            "source": {
                "repo": "X-Humanoid/RoboMIND2.0",
                "platform": os.path.basename(os.path.dirname(path)),
                "file": os.path.basename(path),
                "license": "apache-2.0-upstream-convention-pending-confirm",
            },
            "metadata": {
                "language_instruction": str(md.get("language_instruction", "")),
                "data_type": str(md.get("data_type", "")),
                "collector": str(md.get("collector", "")),
                "collection_time": str(md.get("collection_time", "")),
                "trajectory_length": int(md["trajectory_length"])
                if "trajectory_length" in md
                else (n_frames or 0),
            },
            "n_frames": int(n_frames) if n_frames else 0,
            "duration_s": duration_s,
            "fps_est": fps_est,
            "channels": channels,
            "empty_channels": empty_channels,
            "cameras": cameras,
            "validation": {
                "ok": not mismatched,
                "frame_mismatch": [c["name"] for c in mismatched],
            },
            "bytes": os.path.getsize(path),
        }


def build_index(root: str) -> dict[str, Any]:
    """扫描 root 下所有平台，构建全量索引。"""
    episodes: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    for platform in PLATFORMS:
        pdir = os.path.join(root, "data", platform)
        h5 = os.path.join(pdir, "trajectory.hdf5")
        if not os.path.isfile(h5):
            errors.append({"platform": platform, "error": "no trajectory.hdf5"})
            continue
        try:
            ep = probe_hdf5(h5)
            ep["source"]["platform"] = platform
            episodes.append(ep)
        except Exception as exc:  # noqa: BLE001 — 单平台失败不拖垮全量
            errors.append({"platform": platform, "error": f"{type(exc).__name__}: {exc}"})

    ok = sum(1 for e in episodes if e["validation"]["ok"])
    frames = sum(e["n_frames"] for e in episodes)
    return {
        "schema": INDEX_SCHEMA,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "root": os.path.abspath(root),
        "platforms_total": len(PLATFORMS),
        "platforms_found": len(episodes),
        "episodes_ok": ok,
        "episodes_error": len(errors),
        "total_frames": int(frames),
        "episodes": episodes,
        "errors": errors,
    }


def _self_test() -> int:
    """单文件自测：tienyi_mobile 是实测最可靠的一个平台。"""
    root = _locate_default_root()
    h5 = os.path.join(root, "data", "tienyi_mobile", "trajectory.hdf5")
    if not os.path.isfile(h5):
        print(f"[self-test] FAIL: {h5} 不存在")
        return 1
    ep = probe_hdf5(h5)
    print(f"[self-test] platform={ep['source']['platform']} frames={ep['n_frames']} "
          f"dur={ep['duration_s']} fps={ep['fps_est']:.2f} channels={len(ep['channels'])} "
          f"cameras={ep['cameras']}")
    assert ep["validation"]["ok"], "frame mismatch detected"
    assert ep["metadata"]["language_instruction"], "missing language_instruction"
    assert ep["n_frames"] == ep["metadata"]["trajectory_length"] == 394, "frame/length mismatch"
    kinds = {c["kind"] for c in ep["channels"]}
    print(f"[self-test] kinds={sorted(kinds)}")
    print(f"[self-test] instruction='{ep['metadata']['language_instruction'][:60]}...'")
    print("[self-test] OK")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", help="RoboMIND2.0 数据根目录（默认自动定位）")
    ap.add_argument("--out", help="索引输出路径（默认 stdout）")
    ap.add_argument("--self-test", action="store_true", help="单文件自测")
    args = ap.parse_args()

    if args.self_test:
        return _self_test()

    root = args.root or _locate_default_root()
    if not os.path.isdir(root):
        print(f"ERROR: root 不存在: {root}", file=sys.stderr)
        return 1
    index = build_index(root)
    out = json.dumps(index, ensure_ascii=False, indent=2)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(out)
        print(f"WROTE {args.out}  platforms={index['platforms_found']}/{index['platforms_total']} "
              f"ok={index['episodes_ok']} frames={index['total_frames']}", file=sys.stderr)
    else:
        print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
