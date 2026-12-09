"""顶满停抽：顶穿即停，可交付正文必须为空，只允许容量失败态。"""

from __future__ import annotations

from typing import Any, Dict

from engine.tracecap import HALT, apply_arm


def apply(bundle: Dict[str, Any]) -> Dict[str, Any]:
    out = apply_arm(bundle, "tracecap_halt_empty")
    out.setdefault("tracecap_status", {})["mode"] = HALT
    return out
