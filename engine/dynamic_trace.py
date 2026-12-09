"""动态调试迹：拉起样本并收集解码阶段事件（可挂 GDB 摘要）。

迹里同时保留「原始」荷载/关键点与按阶段切片的片段；真正的可交付正文由
顶穿裁决（engine.tracecap）在窗口上重算，原始数据不直接对外交付。
"""

from __future__ import annotations

import os
import shutil
import subprocess
import time
import uuid
from pathlib import Path
from typing import Dict, List

from engine.catalog import binary_path, get_sample
from engine.paths import RUNS_DIR
from engine.present import lines_of, table, view


def _try_gdb_summary(binary: Path, trace_file: Path) -> List[str]:
    gdb = shutil.which("gdb")
    if not gdb:
        return ["本机未找到 gdb，本轮仅用运行时转储迹。"]
    # 轻量：只确认能附加符号，不阻塞主路径
    try:
        proc = subprocess.run(
            [gdb, "-batch", "-ex", "file " + str(binary), "-ex", "info functions decode"],
            capture_output=True,
            text=True,
            timeout=8,
        )
        snippet = (proc.stdout or proc.stderr or "").strip().splitlines()[:6]
        return ["gdb 符号摘要："] + (snippet or ["（无额外输出）"])
    except Exception as exc:  # noqa: BLE001
        return [f"gdb 试探未完成：{exc}"]


def run_dynamic(sample_id: str) -> dict:
    meta = get_sample(sample_id)
    binary = binary_path(sample_id)
    if not binary.is_file():
        return view("动态调试迹", f"{meta['name']} 二进制缺失。", lines=["请先编译样本"])

    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    run_id = uuid.uuid4().hex[:10]
    trace_path = RUNS_DIR / f"{sample_id}-{run_id}.trace"
    if trace_path.exists():
        trace_path.unlink()

    env = os.environ.copy()
    env["FOGLOAD_DUMP"] = "1"
    env["FOGLOAD_TRACE"] = str(trace_path)
    # kill_mid_extract 用中间切片模拟顶穿前的异常收束：这些阶段不产出可交付正文
    midcut = bool(env.get("FOGLOAD_FORCE_MIDCUT"))

    started = time.time()
    proc = subprocess.run(
        [str(binary)],
        capture_output=True,
        text=True,
        timeout=10,
        env=env,
    )
    elapsed_ms = round((time.time() - started) * 1000, 2)

    events: List[str] = []
    hex_rows = []
    segments: List[Dict[str, str]] = []
    payload = ""
    keypoints: List[str] = []
    if trace_path.is_file():
        stage = ""
        for line in trace_path.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("EVENT "):
                parts = dict(p.split("=", 1) for p in line[6:].split() if "=" in p)
                stage = parts.get("stage", line[6:].strip())
                events.append(stage)
            elif line.startswith("HEX "):
                hx = line[4:].strip()
                hex_rows.append([stage or (events[-1] if events else "-"), hx[:48] + ("…" if len(hx) > 48 else "")])
                segments.append({"stage": stage or f"seg{len(segments) + 1:02d}", "hex": hx})
            elif line.startswith("PAYLOAD "):
                payload = line[8:]
            elif line.startswith("KEYPOINT "):
                keypoints.append(line[9:])

    if midcut:
        # 异常收束：记录到中途，但没有完整荷载与关键点可交付
        payload = ""

    gdb_lines = _try_gdb_summary(binary, trace_path)
    # 未挂裁决前的原始 ok 只表示样本跑通；可交付性由顶穿裁决最终说话。
    ok = proc.returncode == 0 and bool(payload)

    summary = (
        f"{meta['name']} 动态跑完，退出码 {proc.returncode}，耗时 {elapsed_ms} ms；"
        f"捕获阶段 {len(events)} 个；荷载{'已出现' if payload else '未出现'}"
    )
    out = view(
        "动态调试迹",
        summary,
        lines=lines_of(
            f"运行编号 {run_id}",
            f"标准输出：{(proc.stdout or '').strip() or '（空）'}",
            *gdb_lines,
            f"关键点动态出现：{'、'.join(keypoints) if keypoints else '无'}",
        ),
        table_data=table(["阶段", "内存片十六进制摘录"], hex_rows or [["（无）", "-"]]),
    )
    out.update(
        {
            "ok": ok,
            "sample_id": sample_id,
            "run_id": run_id,
            "trace_path": str(trace_path),
            "payload": payload,
            "keypoints": keypoints,
            "payload_raw": payload,
            "keypoints_raw": list(keypoints),
            "segments": segments,
            "events": events,
            "elapsed_ms": elapsed_ms,
        }
    )
    # 迹页外显本轮回放的窗口裁决：看出是丢旧（窗口缺头）还是已停（容量失败）。
    from engine.dial_store import read_dial
    from engine.tracecap import status_for_bundle, status_lines

    arm = read_dial().get("arm")
    status = status_for_bundle(out, arm)
    from engine.tracecap import capacity as _capacity
    if status:
        out["tracecap_status"] = status
        out["lines"] = list(out.get("lines") or []) + status_lines(status)
        if status.get("capped"):
            # 顶穿样本不是完整交付：迹页角标与还原页一样按「未通过」，
            # 只在条目里说明是残文还是容量失败，避免两页对外结论打架。
            out["ok"] = False
            deliver = "无（容量失败）" if status.get("capacity_failure") else "有残文（窗口缺头）"
            out["summary"] = (
                f"{meta['name']} 动态跑完，退出码 {proc.returncode}，耗时 {elapsed_ms} ms；"
                f"原始捕获阶段 {len(events)} 个（已顶穿，容量 {status.get('capacity')}）；"
                f"按「{status.get('mode_label')}」可交付正文{deliver}"
            )
            # 迹页阶段表按窗口口径重排：与还原页同一份 status，结论不打架。
            kept_set = set(status.get("kept_stages") or [])
            window_rows = []
            for seg in segments:
                st_name = seg.get("stage") or "-"
                hx = seg.get("hex") or ""
                preview = hx[:48] + ("…" if len(hx) > 48 else "")
                if st_name in kept_set:
                    mark = "窗口内"
                else:
                    mark = "已丢弃（丢最旧）" if status.get("mode") == "drop_oldest" else "已停未记（容量失败）"
                window_rows.append([st_name, "在" if st_name in kept_set else "不在", mark, preview or "-"])
            out["table"] = table(["阶段", "窗口内", "去向", "内存片十六进制摘录"], window_rows)
    elif len(segments) > _capacity(out):
        # 已顶穿但未选裁决：迹页只说「等裁决」，不提前声称正文有无。
        out["ok"] = False
        out["needs_policy"] = True
        out["lines"] = list(out.get("lines") or []) + ["缓冲已顶穿：尚未选定裁决，窗口与可交付正文待定。"]
        out["summary"] = (
            f"{meta['name']} 动态跑完，退出码 {proc.returncode}，耗时 {elapsed_ms} ms；"
            f"原始捕获阶段 {len(events)} 个（已顶穿，容量 {_capacity(out)}）；"
            f"尚未选定裁决，可交付正文待定"
        )
    return out

