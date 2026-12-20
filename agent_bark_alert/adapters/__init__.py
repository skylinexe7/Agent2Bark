"""Agent adapters."""
from __future__ import annotations

from typing import Any, Mapping

from ..state import StateStore
from .codex import CodexAdapter
from .dsh import DshAdapter
from .trae import TraeAdapter
from .workbuddy import WorkBuddyAdapter

ADAPTERS = {
    "codex": CodexAdapter,
    "trae": TraeAdapter,
    "dsh": DshAdapter,
    "workbuddy": WorkBuddyAdapter,
}


def build_adapters(config: Mapping[str, Any], state: StateStore) -> dict[str, Any]:
    rules = config.get("rules") or {}
    adapters = {}
    global_zstd = str(config.get("zstd_path") or "").strip()
    max_file_bytes = int(config.get("max_file_bytes", 50 * 1024 * 1024))
    for name, cls in ADAPTERS.items():
        agent_config = (config.get("agents") or {}).get(name) or {}
        adapter = cls(name, agent_config, state, rules.get(name) or {})
        adapter.max_file_bytes = max_file_bytes
        if global_zstd:
            adapter._zstd = global_zstd
        adapters[name] = adapter
    return adapters
