"""荷载还原：按顶穿裁决的窗口拼出可交付正文，并与期望对读。

窗口口径由 engine.tracecap 统一给出；页面上显示「丢最旧」还是「已停」，
与动态迹页共用同一份 status，避免两页对外结论打架。
"""

from __future__ import annotations

from engine.catalog import get_sample, load_expected
from engine.dial_store import read_dial
from engine.dynamic_trace import run_dynamic
from engine.present import lines_of, table, view
from engine.tracecap import capacity, status_for_bundle, status_lines


def window_status(sample_id: str, dynamic: dict | None = None) -> tuple[dict | None, bool]:
    """算出本样本当前裁决下的窗口状态；未选裁决时返回 (None, False)。"""
    dyn = dynamic or {}
    arm = read_dial().get("arm")
    status = status_for_bundle(dyn, arm)
    return status, bool(status)


def _capped_undecided(dyn: dict) -> bool:
    """未选裁决时也先看一眼缓冲是否已顶穿：顶穿样本不能在未裁决时交出正文。"""
    return len(dyn.get("segments") or []) > capacity(dyn)


def recover(sample_id: str, dynamic: dict | None = None) -> dict:
    meta = get_sample(sample_id)
    expected = load_expected(sample_id)
    dyn = dynamic if dynamic is not None else run_dynamic(sample_id)
    want = (expected.get("payload_text") or "").strip()
    status, applied = window_status(sample_id, dyn)
    needs_policy = False

    if applied:
        got = (status.get("delivered_payload") or "").strip()
        keypoints = list(status.get("delivered_keypoints") or [])
        capacity_failure = bool(status.get("capacity_failure"))
        # 顶穿样本：窗口内拼出的残文或空正文都不等于完整期望，故不判「一致」
        match = not status.get("capped") and bool(got) and got == want
    elif _capped_undecided(dyn):
        # 缓冲已顶穿但还没选裁决：既不能丢旧也不能停抽，正文不可交付。
        needs_policy = True
        got = ""
        keypoints = []
        capacity_failure = False
        match = False
    else:
        got = (dyn.get("payload") or "").strip()
        keypoints = list(dyn.get("keypoints") or [])
        capacity_failure = False
        match = bool(got) and got == want

    if needs_policy:
        deliver = "无（缓冲已顶穿，尚未选定裁决）"
    elif applied and status.get("capped") and status.get("mode") == "drop_oldest":
        deliver = "有残文（窗口缺头，不等同完整正文）"
    elif applied and capacity_failure:
        deliver = "无（容量失败，顶满即停）"
    elif got:
        deliver = "有"
    else:
        deliver = "无"

    help_lines = (
        status_lines(status)
        if applied
        else (["缓冲已顶穿：尚未选定裁决，暂不交付正文。"] if needs_policy else ["缓冲裁决：未选定，按未裁决原样显示。"])
    )
    summary = (
        f"{meta['name']} 荷载还原{'一致' if match else '不一致'}；"
        f"可交付正文{deliver}；得到长度 {len(got)}，期望长度 {len(want)}"
    )
    out = view(
        "荷载还原",
        summary,
        lines=lines_of(
            *help_lines,
            f"还原正文：{got or '（空）'}",
            f"期望正文：{want or '（空）'}",
            f"来源：动态调试迹{'（已按窗口裁剪）' if applied else '中的 PAYLOAD 行'}",
        ),
        table_data=table(
            ["项", "内容"],
            [
                ["样本", meta["name"]],
                ["是否一致", "是" if match else "否"],
                ["可交付正文", deliver],
                ["容量失败态", "是" if capacity_failure else "否"],
                ["等待裁决", "是" if needs_policy else "否"],
                ["动态阶段数", str(len(dyn.get("events") or []) if applied else len(dyn.get("segments") or dyn.get("events") or []))],
                ["窗口内阶段数", str(len((status or {}).get("kept_stages") or [])) if applied else "-"],
            ],
        ),
    )
    out.update(
        {
            "ok": match,
            "sample_id": sample_id,
            "got": got,
            "want": want,
            "keypoints": keypoints,
            "dynamic": dyn,
            "policy_applied": applied,
            "needs_policy": needs_policy,
            "active_arm": (status or {}).get("arm") if applied else None,
            "tracecap_status": status if applied else None,
            "capacity_failure": capacity_failure,
        }
    )
    return out
