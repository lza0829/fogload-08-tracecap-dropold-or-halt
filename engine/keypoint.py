"""关键点对读：动态出现的标志串是否覆盖期望集合（按顶穿窗口取子集）。

窗口口径与荷载还原同源（engine.tracecap + 同一份动态迹），
顶穿样本上缺了开头阶段就不得假装关键点齐全。
"""

from __future__ import annotations

from engine.catalog import get_sample, load_expected
from engine.dial_store import read_dial
from engine.dynamic_trace import run_dynamic
from engine.payload_recover import _capped_undecided, window_status
from engine.present import lines_of, table, view
from engine.tracecap import status_lines


def compare_keypoints(sample_id: str, dynamic: dict | None = None) -> dict:
    meta = get_sample(sample_id)
    expected = load_expected(sample_id)
    want = list(expected.get("keypoints") or [])
    dyn = dynamic if dynamic is not None else run_dynamic(sample_id)
    status, applied = window_status(sample_id, dyn)
    arm = read_dial().get("arm")
    needs_policy = False

    if applied:
        got = list(status.get("delivered_keypoints") or [])
    elif _capped_undecided(dyn):
        needs_policy = True
        got = []
    else:
        got = list(dyn.get("keypoints") or [])

    missing = [k for k in want if k not in got]
    extra = [k for k in got if k not in want]
    # 顶穿样本永远不按「齐全」判过：残文/容量失败都不冒充关键点全。
    capped = bool(applied and status.get("capped")) or needs_policy
    ok = not missing and not capped and not needs_policy

    rows = []
    for k in want:
        rows.append([k, "命中" if k in got else "缺失"])
    for k in extra:
        rows.append([k, "多余"])

    summary = (
        f"{meta['name']} 关键点对读：期望 {len(want)}，命中 {len(want) - len(missing)}，"
        f"缺失 {len(missing)}，多余 {len(extra)}"
        + ("；缓冲已顶穿，尚未选定裁决" if needs_policy else ("；顶穿窗口不冒充齐全" if capped else ""))
    )
    out = view(
        "关键点对读",
        summary,
        lines=lines_of(
            *(
                status_lines(status)
                if applied
                else (["缓冲已顶穿：尚未选定裁决，关键点交付待定。"] if needs_policy else ["缓冲裁决：未选定，按未裁决原样显示。"])
            ),
            f"缺失：{'、'.join(missing) if missing else '无'}",
            f"多余：{'、'.join(extra) if extra else '无'}",
        ),
        table_data=table(["关键点", "结果"], rows or [["（无）", "-"]]),
    )
    out.update(
        {
            "ok": ok,
            "sample_id": sample_id,
            "missing": missing,
            "got": got,
            "policy_applied": applied,
            "needs_policy": needs_policy,
            "active_arm": arm if applied else None,
            "tracecap_status": status if applied else None,
        }
    )
    return out
