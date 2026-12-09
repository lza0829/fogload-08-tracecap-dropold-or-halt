"""丢最旧续抽：窗口缺头，只用窗口内事件拼残文。"""

from __future__ import annotations

from typing import Any, Dict

from engine.tracecap import DROP, apply_arm


def apply(bundle: Dict[str, Any]) -> Dict[str, Any]:
    out = apply_arm(bundle, "tracecap_drop_oldest")
    out.setdefault("tracecap_status", {})["mode"] = DROP
    return out
