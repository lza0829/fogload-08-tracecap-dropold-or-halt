"""顶穿对拍：同一份动态迹上，两种裁决的窗口集合与可交付正文并排。

只读观测，不改当前裁决；用于核验「迹页阶段表」与「还原页」对外结论一致。
"""

from __future__ import annotations

from engine.catalog import get_sample
from engine.dynamic_trace import run_dynamic
from engine.present import lines_of, table, view
from engine.tracecap import DROP, HALT, MODE_LABELS, compute, capacity, _segments, status_for_bundle


def compare_capping(sample_id: str, dynamic: dict | None = None) -> dict:
    meta = get_sample(sample_id)
    dyn = dynamic if dynamic is not None else run_dynamic(sample_id)
    segments = _segments(dyn)
    cap = capacity(dyn)
    raw_payload = dyn.get("payload_raw", dyn.get("payload") or "")
    raw_keys = list(dyn.get("keypoints_raw") or dyn.get("keypoints") or [])
    capped = len(segments) > cap

    rows = []
    statuses = {}
    for mode in (DROP, HALT):
        st = compute(mode, cap, segments, raw_payload, raw_keys, sample_id=sample_id)
        statuses[mode] = st
        rows.append(
            [
                MODE_LABELS[mode],
                "、".join(st["kept_stages"]) or "（空）",
                "残文" if st["delivered_payload"] else "空",
                "、".join(st["delivered_keypoints"]) or "（无）",
                "是" if st["capacity_failure"] else "否",
            ]
        )

    a, b = statuses[DROP], statuses[HALT]
    exclusive = (a["kept_stages"] != b["kept_stages"]) and (bool(a["delivered_payload"]) != bool(b["delivered_payload"]))

    summary = (
        f"{meta['name']} 顶穿对拍：容量 {cap}，阶段 {len(segments)} 个，"
        f"{'已顶穿' if capped else '未顶穿'}；"
        + ("两种裁决窗口与可交付正文互斥" if capped and exclusive else ("两种裁决一致，短样本不受影响" if not capped else "两种裁决未形成互斥"))
    )
    out = view(
        "顶穿对拍",
        summary,
        lines=lines_of(
            f"丢最旧：窗口 {'、'.join(a['kept_stages']) or '（空）'}；可交付正文{'有残文' if a['delivered_payload'] else '空'}",
            f"顶满停：窗口 {'、'.join(b['kept_stages']) or '（空）'}；可交付正文{'有' if b['delivered_payload'] else '空（容量失败）'}",
            "两页对外结论均由同一份窗口状态生成，不另立口径。",
            "未顶穿时两臂保持一致，短样本不受影响。",
        ),
        table_data=table(["裁决", "窗口内阶段", "可交付正文", "可交付关键点", "容量失败"], rows),
    )
    out.update(
        {
            "ok": capped and exclusive,
            "sample_id": sample_id,
            "capped": capped,
            "capacity": cap,
            "statuses": statuses,
        }
    )
    return out
