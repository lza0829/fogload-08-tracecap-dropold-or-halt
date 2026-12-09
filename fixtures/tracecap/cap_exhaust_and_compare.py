"""顶穿对拍：同一份长样本（gamma）刻意打满缓冲，切换两种顶穿裁决。

要求（同一顶穿样本上，两边互斥）：
- 丢最旧：窗口内阶段是尾窗（缺头），可交付正文为非空残文，关键点按窗口子集；
- 顶满停：窗口内阶段为空，可交付正文为空，容量失败态成立。

短样本 alpha/beta 在两臂下窗口集合与可交付性都必须原样不变；
迹页（动态调试迹）与还原页（荷载还原）对外结论必须同源、不打架。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)


def _snapshot(sample_id: str) -> dict:
    from engine.dynamic_trace import run_dynamic
    from engine.payload_recover import recover
    from engine.keypoint import compare_keypoints

    dyn = run_dynamic(sample_id)
    st = dyn.get("tracecap_status") or {}
    rec = recover(sample_id, dynamic=dyn)
    keys = compare_keypoints(sample_id, dynamic=dyn)
    return {
        "capped": bool(st.get("capped")),
        "kept": list(st.get("kept_stages") or []),
        "payload": st.get("delivered_payload") or "",
        "keys": list(st.get("delivered_keypoints") or []),
        "capacity_failure": bool(st.get("capacity_failure")),
        "trace_sum": dyn.get("summary", ""),
        "recover_ok": bool(rec.get("ok")),
        "recover_sum": rec.get("summary", ""),
        "recover_arm": rec.get("active_arm"),
        "key_ok": bool(keys.get("ok")),
        "key_arm": keys.get("active_arm"),
    }


def main() -> int:
    from engine.dial_store import write_dial, topic
    from engine.policy_runtime import arm_module_ready, surface_ready

    labels = (topic().get("labels") or {})
    for arm in ("tracecap_drop_oldest", "tracecap_halt_empty"):
        if not arm_module_ready(arm):
            print("missing", arm)
            return 2

    arm_a, arm_b = "tracecap_drop_oldest", "tracecap_halt_empty"
    write_dial(arm_a, labels.get(arm_a))
    a = _snapshot("gamma")
    short_a = {sid: _snapshot(sid) for sid in ("alpha", "beta")}

    write_dial(arm_b, labels.get(arm_b))
    b = _snapshot("gamma")
    short_b = {sid: _snapshot(sid) for sid in ("alpha", "beta")}

    fails = []

    # 1) 同一顶穿样本：两边都必须顶穿，但窗口集合与可交付性互斥
    if not (a["capped"] and b["capped"]):
        fails.append("gamma 未被打满")
    if a["kept"] == b["kept"]:
        fails.append("顶穿后窗口集合两边相同（不互斥）")
    if bool(a["payload"]) == bool(b["payload"]):
        fails.append("顶穿后可交付正文有无两边相同（不互斥）")
    # 丢最旧：尾窗缺头，正文非空
    if not a["kept"] or not a["payload"] or a["capacity_failure"]:
        fails.append("丢最旧臂未给出窗口残文")
    # 顶满停：窗口空，正文空，容量失败
    if b["kept"] or b["payload"] or not b["capacity_failure"]:
        fails.append("顶满停臂未给出空正文容量失败")

    # 2) 短样本不受影响：两臂下窗口/可交付性原样不变
    for sid in ("alpha", "beta"):
        sa, sb = short_a[sid], short_b[sid]
        if sa["capped"] or sb["capped"]:
            fails.append(f"{sid} 短样本被误判顶穿")
        if sa["payload"] != sb["payload"] or sa["kept"] != sb["kept"]:
            fails.append(f"{sid} 短样本随裁决变化")
        if not (sa["recover_ok"] and sb["recover_ok"] and sa["key_ok"] and sb["key_ok"]):
            fails.append(f"{sid} 短样本合取被打坏")

    # 3) 迹页 / 还原页同源，不打架
    for tag, snap, arm in (
        ("drop_oldest", a, arm_a),
        ("halt_empty", b, arm_b),
    ):
        if snap["recover_arm"] != snap["key_arm"]:
            fails.append(f"{tag} 还原页与关键点页裁决不一致")
        lbl = labels.get(arm) or ""
        # 迹页摘要必须能看出已顶穿，并带出当前裁决方向（丢旧 / 已停）
        if "已顶穿" not in snap["trace_sum"]:
            fails.append(f"{tag} 迹页看不出顶穿")
        # 迹页摘要未必逐字带标签，只看「丢旧」/「已停」关键字
        if tag == "drop_oldest" and "丢" not in snap["trace_sum"]:
            fails.append("drop_oldest 迹页看不出丢旧")
        if tag == "halt_empty" and "停" not in snap["trace_sum"]:
            fails.append("halt_empty 迹页看不出已停")

    # 4) 结论互斥断言：丢最旧有正文，顶满停无正文，且两页同一结论
    if not (a["payload"] and not b["payload"]):
        fails.append("可交付正文互斥失败")

    print("drop_oldest", {k: a[k] for k in ("capped", "payload", "keys", "capacity_failure", "recover_ok", "key_ok")})
    print("halt_empty ", {k: b[k] for k in ("capped", "payload", "keys", "capacity_failure", "recover_ok", "key_ok")})
    print("short_drop ", {s: (short_a[s]["payload"], short_a[s]["kept"]) for s in short_a})
    print("short_halt ", {s: (short_b[s]["payload"], short_b[s]["kept"]) for s in short_b})
    if fails:
        print("FAIL:", "; ".join(fails))
        return 3
    print("PASS 顶穿对拍")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
