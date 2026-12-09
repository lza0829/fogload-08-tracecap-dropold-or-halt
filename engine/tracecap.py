"""动态迹环形缓冲顶穿策略核心。

长样本把缓冲顶满之后，本样本可交付的阶段集合与正文/关键点子集，
全部由「窗口里还在的事件」决定，绝不拿窗口外的东西拼。

两种裁决：
- drop_oldest：丢掉最旧事件继续记；窗口缺头，只准用窗口内事件拼残文。
- halt_empty：顶满即停；本样本不再产生任何可交付正文，只保留容量失败态。

短样本（缓冲从未顶满）两种裁决都保持原样。
"""

from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

CAP_ENV = "FOGLOAD_TRACECAP_CAP"
# 默认容量 8：短样本（alpha 3 阶段 / beta 4 阶段）永不顶穿；长样本 gamma 的
# 12 个阶段会把环顶满，用于对拍两种顶穿裁决。
DEFAULT_CAPACITY = 8

DROP = "drop_oldest"
HALT = "halt_empty"

MODE_LABELS = {
    DROP: "丢最旧续抽",
    HALT: "顶满停抽",
}

def mode_for_arm(arm: Optional[str]) -> Optional[str]:
    if not arm:
        return None
    if arm.endswith(DROP):
        return DROP
    if arm.endswith(HALT):
        return HALT
    return None


def capacity(bundle: Optional[Dict[str, Any]] = None) -> int:
    """本轮回放环的容量；可由 bundle 显式指定，或 FOGLOAD_TRACECAP_CAP 覆盖。"""
    raw: Any = None
    if bundle is not None:
        raw = bundle.get("tracecap_capacity")
    if raw is None:
        raw = os.environ.get(CAP_ENV)
    try:
        cap = int(raw)
    except (TypeError, ValueError):
        cap = DEFAULT_CAPACITY
    return max(0, cap)


def segment_text(hexstr: Optional[str]) -> Optional[str]:
    """把动态迹里切片十六进制还原成可拼文字的片段；非可见 ASCII 不算片段。"""
    if not hexstr:
        return None
    try:
        blob = bytes.fromhex(hexstr.strip())
    except ValueError:
        return None
    if not blob:
        return None
    if all(0x20 <= b < 0x7F for b in blob):
        return blob.decode("ascii")
    return None


def _segments(bundle: Dict[str, Any]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for i, seg in enumerate(bundle.get("segments") or [], start=1):
        stage = str(seg.get("stage") or f"seg{i:02d}")
        rows.append(
            {
                "index": i,
                "stage": stage,
                "hex": seg.get("hex") or "",
                "text": segment_text(seg.get("hex") or ""),
            }
        )
    return rows


def _stages(rows: List[Dict[str, Any]]) -> List[str]:
    return [r["stage"] for r in rows]


def compute(
    mode: Optional[str],
    cap: int,
    segments: List[Dict[str, Any]],
    raw_payload: str,
    raw_keypoints: List[str],
    sample_id: str = "",
) -> Dict[str, Any]:
    """在给定窗口下算出阶段集合、可交付正文与关键点子集。"""
    # 允许传入原始 {stage, hex} 片段，统一补上可读文本，避免调用方各自预处理。
    segments = [
        {**r, "text": r.get("text", segment_text(r.get("hex") or ""))}
        for r in segments
    ]
    total = len(segments)
    capped = total > cap
    all_stages = _stages(segments)
    want_keys = list(raw_keypoints)

    if not capped or mode is None:
        kept = segments
        kept_stages = all_stages
        dropped_stages: List[str] = []
        delivered_payload = raw_payload
        delivered_keypoints = want_keys
        missing = [k for k in want_keys if k not in delivered_keypoints]
        capacity_failure = False
        head_missing = False
        # 未顶穿但样本本轮没有完整荷载（例如中途收束），也不得判可交付。
        policy_ok = bool(raw_payload)
        complete = bool(raw_payload) and not missing
        note = (
            "缓冲未顶穿：窗口完整，原样交付。"
            if raw_payload
            else "缓冲未顶穿，但本轮没有完整荷载：按不可交付处理。"
        )
    elif mode == DROP:
        kept = segments[total - cap :] if cap else []
        kept_stages = _stages(kept)
        dropped_stages = all_stages[: total - cap]
        # 只用窗口里还在事件的可读片段拼残文，绝不补窗口外内容。
        delivered_payload = "".join(r["text"] for r in kept if r["text"])
        delivered_keypoints = [k for k in want_keys if k in delivered_payload]
        missing = [k for k in want_keys if k not in delivered_keypoints]
        capacity_failure = not delivered_payload
        head_missing = cap < total
        policy_ok = bool(delivered_payload)
        complete = False
        note = (
            "缓冲已顶穿：丢最旧续抽，窗口缺头；"
            "残文只由窗口内事件拼出，关键点按窗口内可构成的子集交付，不冒充齐全。"
        )
    else:  # HALT
        # 顶满即停：本样本不再产出任何可交付阶段，可拼文集合为空，
        # 只留下容量失败态；窗口与丢最旧一侧互斥（空 vs 尾窗）。
        kept = []
        kept_stages = []
        dropped_stages = all_stages
        delivered_payload = ""
        delivered_keypoints = []
        missing = list(want_keys)
        capacity_failure = True
        head_missing = False
        policy_ok = False
        complete = False
        note = "缓冲已顶穿：顶满即停，窗口内无可拼文阶段，本样本不再产生任何可交付正文（容量失败）。"

    stage_rows = []
    kept_set = set(kept_stages)
    for r in segments:
        in_window = r["stage"] in kept_set
        if not in_window:
            disposition = "已丢弃（丢最旧）" if mode == DROP else "已停未记（容量失败）"
            shown_text = "-"  # 窗口外片段不外露，免得被误当成可拼内容
        else:
            disposition = "窗口内"
            shown_text = r["text"] or "-"
        stage_rows.append([r["stage"], "在" if in_window else "不在", disposition, shown_text])

    return {
        "sample_id": sample_id,
        "mode": mode,
        "mode_label": MODE_LABELS.get(mode or "", "未定"),
        "capped": capped,
        "capacity": cap,
        "total_segments": total,
        "kept_stages": kept_stages,
        "dropped_stages": dropped_stages,
        "delivered_payload": delivered_payload,
        "delivered_keypoints": delivered_keypoints,
        "missing_keypoints": missing,
        "capacity_failure": capacity_failure,
        "head_missing": head_missing,
        "complete": complete,
        "policy_ok": policy_ok,
        "note": note,
        "stage_rows": stage_rows,
    }


def apply_arm(bundle: Dict[str, Any], arm: str) -> Dict[str, Any]:
    """把某个裁决落到一份动态迹 bundle 上；原文/原始关键点始终可从 raw 字段重算。"""
    status = status_for_bundle(bundle, arm)
    if not status:
        out = dict(bundle)
        out.setdefault("ok", False)
        return out
    out = dict(bundle)
    out["payload"] = status["delivered_payload"]
    out["keypoints"] = list(status["delivered_keypoints"])
    out["tracecap_status"] = status
    out["active_arm"] = arm
    out["policy_applied"] = True
    out["ok"] = status["policy_ok"]
    return out


def status_for_bundle(bundle: Dict[str, Any] | None, arm: str | None) -> Optional[Dict[str, Any]]:
    """给定动态迹 bundle 与当前裁决，算出窗口状态（同一份算法给各页共用）。

    若 bundle 已经带着同一裁决算出的 status（例如还原页/关键点页的输出再被
    合取套件套一次），直接复用，避免在无阶段数据上重算而把结论翻掉。
    """
    if not bundle or not arm:
        return None
    existing = bundle.get("tracecap_status")
    if existing and bundle.get("active_arm") == arm:
        return existing
    mode = mode_for_arm(arm)
    if not mode:
        return None
    status = compute(
        mode,
        capacity(bundle),
        _segments(bundle),
        bundle.get("payload_raw", bundle.get("payload") or ""),
        list(bundle.get("keypoints_raw") or bundle.get("keypoints") or []),
        sample_id=bundle.get("sample_id") or "",
    )
    status["arm"] = arm
    return status


def status_lines(status: Optional[Dict[str, Any]]) -> List[str]:
    """迹页 / 还原页共用的外显口径，两边由此同一份 status 生成，避免结论打架。"""
    if not status:
        return ["缓冲裁决：未选定。"]
    if status.get("capped") and status.get("mode") == HALT:
        window_line = "窗口内阶段：（空，顶满即停）"
        outside_line = "窗口外阶段：全部（已停未记）"
    else:
        window_line = f"窗口内阶段：{'、'.join(status.get('kept_stages') or []) or '（空）'}"
        outside_line = f"窗口外阶段：{'、'.join(status.get('dropped_stages') or []) or '（无）'}"
    return [
        f"缓冲裁决：{status.get('mode_label')}；容量 {status.get('capacity')}，"
        f"阶段 {status.get('total_segments')} 个，{'已顶穿' if status.get('capped') else '未顶穿'}。",
        status.get("note") or "",
        window_line,
        outside_line,
        f"可交付正文：{'有（残文，窗口缺头）' if status.get('delivered_payload') and status.get('capped') else ('有' if status.get('delivered_payload') else '无（容量失败）')}",
        f"可交付关键点：{'、'.join(status.get('delivered_keypoints') or []) or '（无）'}"
        + (f"；缺：{'、'.join(status.get('missing_keypoints') or [])}" if status.get("missing_keypoints") else ""),
    ]
