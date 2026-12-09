"""换臂重打满：顶穿样本换到另一边裁决后再打满一次，阶段集合与有无正文必须一起换。

并核对：迹页阶段表与还原页口径一致；批抽隔离（短样本不随裁决漂移）；
乱序阶段拼序只在窗口内按事件顺序拼，不改写判据。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)


def _run(arm: str) -> dict:
    from engine.dial_store import write_dial, topic
    from engine.dynamic_trace import run_dynamic
    from engine.payload_recover import recover
    from engine.keypoint import compare_keypoints
    from engine.catalog import get_sample

    labels = topic().get("labels") or {}
    write_dial(arm, labels.get(arm))
    # 每臂都重新拉起长样本，把缓冲再打满一次
    dyn = run_dynamic("gamma")
    st = dyn.get("tracecap_status") or {}
    rec = recover("gamma", dynamic=dyn)
    keys = compare_keypoints("gamma", dynamic=dyn)
    page = dyn.get("table") or {}
    return {
        "sample": get_sample("gamma")["name"],
        "capped": bool(st.get("capped")),
        "kept": tuple(st.get("kept_stages") or []),
        "payload": st.get("delivered_payload") or "",
        "capacity_failure": bool(st.get("capacity_failure")),
        "rec_ok": bool(rec.get("ok")),
        "key_ok": bool(keys.get("ok")),
        "trace_rows": [(r[0], r[1], r[2]) for r in (page.get("rows") or [])],
        "recover_arm": rec.get("active_arm"),
        "key_arm": keys.get("active_arm"),
    }


def main() -> int:
    from engine.policy_runtime import arm_module_ready

    arm_a, arm_b = "tracecap_drop_oldest", "tracecap_halt_empty"
    for arm in (arm_a, arm_b):
        if not arm_module_ready(arm):
            print("missing", arm)
            return 2

    a = _run(arm_a)
    b = _run(arm_b)
    # 再换回来一次，确认不是一次性的
    c = _run(arm_a)

    fails = []
    # 两次都顶穿
    if not (a["capped"] and b["capped"] and c["capped"]):
        fails.append("长样本未被打满")
    # 换臂后：阶段集合与有无正文必须一起换
    if a["kept"] == b["kept"]:
        fails.append("换臂后窗口阶段集合未变")
    if bool(a["payload"]) == bool(b["payload"]):
        fails.append("换臂后有无正文未变")
    if a["capacity_failure"] == b["capacity_failure"] and a["payload"] and b["payload"]:
        fails.append("换臂后容量失败态未区分")
    # 换回原臂应恢复原结论
    if a["kept"] != c["kept"] or bool(a["payload"]) != bool(c["payload"]):
        fails.append("换回原臂未恢复原结论")
    # 丢最旧：尾窗、残文；顶满停：空窗、空正文
    if not a["kept"] or not a["payload"] or a["capacity_failure"]:
        fails.append("丢最旧臂窗口/正文不符")
    if b["kept"] or b["payload"] or not b["capacity_failure"]:
        fails.append("顶满停臂窗口/正文不符")

    # 迹页阶段表：窗口内标记必须与 kept 集合一致，不能出现窗口外却标「窗口内」
    for tag, snap in (("drop_oldest", a), ("halt_empty", b)):
        kept = set(snap["kept"])
        for row in snap["trace_rows"]:
            stage, inside, mark = row[0], row[1], row[2]
            if inside == "在" and stage not in kept:
                fails.append(f"{tag} 迹页把窗口外阶段标成在窗内：{stage}")
            if inside == "不在" and stage in kept:
                fails.append(f"{tag} 迹页把窗口内阶段标成不在：{stage}")
            if inside == "不在" and mark not in ("已丢弃（丢最旧）", "已停未记（容量失败）"):
                fails.append(f"{tag} 迹页去向标记含糊：{stage}={mark}")
        # 两页同一裁决
        if snap["recover_arm"] != snap["key_arm"]:
            fails.append(f"{tag} 还原页与关键点页裁决不一致")

    # 迹页与还原页的外显「有无正文」必须同结论
    if a["payload"]:
        if not a["trace_rows"] or any(r[1] == "不在" and r[2] == "窗口内" for r in a["trace_rows"]):
            fails.append("丢最旧迹页与还原页口径打架")
    if b["payload"] == "":
        if any(r[1] == "在" for r in b["trace_rows"]):
            fails.append("顶满停迹页仍显示窗口内有阶段")

    # 批抽隔离：短样本在两臂下都不顶穿，且合取仍通过
    from engine.dial_store import write_dial, topic
    from engine.dynamic_trace import run_dynamic
    from engine.payload_recover import recover
    from engine.keypoint import compare_keypoints
    from harness.suite import run_suite

    for arm in (arm_a, arm_b):
        labels = topic().get("labels") or {}
        write_dial(arm, labels.get(arm))
        suite = run_suite()
        if not suite.get("ok"):
            fails.append(f"{arm} 短样本合取被打坏：{suite.get('report')}")
        for sid in ("alpha", "beta"):
            dyn = run_dynamic(sid)
            st = dyn.get("tracecap_status") or {}
            rec = recover(sid, dynamic=dyn)
            if st.get("capped"):
                fails.append(f"{arm} 短样本 {sid} 被误判顶穿")
            if not rec.get("ok"):
                fails.append(f"{arm} 短样本 {sid} 还原被打坏")

    # 乱序阶段拼序：窗口内片段必须按事件顺序拼接，不按字典序重排
    from engine.tracecap import capacity, compute, segment_text

    write_dial(arm_a, (topic().get("labels") or {}).get(arm_a))
    dyn = run_dynamic("gamma")
    segs = list(dyn.get("segments") or [])
    # 窗口取尾（len(segs)-2 容量 => 保留最后 2 个）：按事件序应是 segs[-2:] 的文本
    st = compute("drop_oldest", max(1, capacity(dyn) - 6), segs, dyn.get("payload_raw") or "", [], sample_id="gamma")
    tail_text = "".join(segment_text(s.get("hex") or "") or "" for s in segs[-capacity(dyn) + 6:])
    if st["delivered_payload"] != tail_text:
        fails.append("窗口内拼接未按事件顺序")

    print("arm_a", {k: a[k] for k in ("capped", "payload", "capacity_failure", "rec_ok", "key_ok")})
    print("arm_b", {k: b[k] for k in ("capped", "payload", "capacity_failure", "rec_ok", "key_ok")})
    print("arm_a2", {k: c[k] for k in ("capped", "payload", "capacity_failure")})
    if fails:
        print("FAIL:", "; ".join(fails))
        return 3
    print("PASS 换臂重打满 + 迹页/还原对拍 + 批抽隔离 + 拼序")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
