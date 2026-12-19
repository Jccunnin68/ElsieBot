"""Thread-safe live monitor for Elsie's thinking pipeline and LLM calls."""

from collections import deque
from contextlib import contextmanager
from datetime import datetime, timezone
import threading
import time
import uuid
from typing import Any, Dict, List, Optional

STALL_THRESHOLD_MS = 20_000
MAX_RECENT_REQUESTS = 15


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _truncate(text: str, limit: int = 120) -> str:
    cleaned = " ".join((text or "").split())
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 1] + "…"


def infer_engine_key(base_url: str) -> str:
    url = (base_url or "").lower()
    for key in ("voice", "attention", "emotion", "logic", "knowledge", "wisdom"):
        if f"gemma-{key}" in url or f":{key}" in url:
            return key
    port_map = {
        ":11434": "voice",
        ":11435": "attention",
        ":11436": "emotion",
        ":11437": "logic",
        ":11438": "knowledge",
        ":11439": "wisdom",
    }
    for port, key in port_map.items():
        if port in url:
            return key
    return "llm"


class ThinkingMonitor:
    """Tracks in-flight /process requests, active pipeline stages, and Ollama calls."""

    def __init__(self, stall_threshold_ms: int = STALL_THRESHOLD_MS):
        self._lock = threading.Lock()
        self._local = threading.local()
        self._stall_threshold_ms = stall_threshold_ms
        self._active: Dict[str, Dict[str, Any]] = {}
        self._recent: deque = deque(maxlen=MAX_RECENT_REQUESTS)
        self._busy_engines: Dict[str, Dict[str, Any]] = {}

    def _current_request_id(self) -> Optional[str]:
        return getattr(self._local, "request_id", None)

    @contextmanager
    def track_request(self, message: str, channel_context: Optional[Dict[str, Any]] = None):
        ctx = channel_context or {}
        req_id = uuid.uuid4().hex[:10]
        now_mono = time.monotonic()
        now_iso = _utc_now_iso()

        entry: Dict[str, Any] = {
            "request_id": req_id,
            "channel_id": ctx.get("channel_id") or ctx.get("session_id") or "unknown",
            "channel_name": ctx.get("channel_name") or ctx.get("name") or "unknown",
            "username": ctx.get("username") or "unknown",
            "message_preview": _truncate(message),
            "started_at": now_iso,
            "started_mono": now_mono,
            "current_stage": "initializing",
            "stage_started_mono": now_mono,
            "active_engine": None,
            "steps": [],
            "status": "running",
            "error": None,
        }

        with self._lock:
            self._active[req_id] = entry

        prev_id = self._current_request_id()
        self._local.request_id = req_id
        try:
            yield req_id
            status = "ok"
            error_msg = None
        except Exception as exc:
            status = "error"
            error_msg = str(exc)
            raise
        finally:
            self._local.request_id = prev_id
            finished_mono = time.monotonic()
            finished_iso = _utc_now_iso()
            with self._lock:
                rec = self._active.pop(req_id, None)
                if rec is not None:
                    total_ms = int((finished_mono - rec["started_mono"]) * 1000)
                    summary = {
                        "request_id": rec["request_id"],
                        "channel_id": rec["channel_id"],
                        "channel_name": rec["channel_name"],
                        "username": rec["username"],
                        "message_preview": rec["message_preview"],
                        "started_at": rec["started_at"],
                        "finished_at": finished_iso,
                        "total_ms": total_ms,
                        "status": status,
                        "error": error_msg,
                        "steps": [self._serialize_step(s, finished_mono) for s in rec["steps"]],
                    }
                    self._recent.appendleft(summary)

    @contextmanager
    def stage(self, label: str, detail: Optional[str] = None):
        req_id = self._current_request_id()
        if not req_id:
            yield
            return

        now_mono = time.monotonic()
        step: Dict[str, Any] = {
            "label": label,
            "kind": "stage",
            "status": "running",
            "started_at": _utc_now_iso(),
            "started_mono": now_mono,
            "duration_ms": None,
            "detail": detail,
        }

        prev_stage = None
        prev_stage_mono = None
        with self._lock:
            rec = self._active.get(req_id)
            if rec is not None:
                prev_stage = rec["current_stage"]
                prev_stage_mono = rec["stage_started_mono"]
                rec["current_stage"] = label
                rec["stage_started_mono"] = now_mono
                rec["steps"].append(step)

        try:
            yield step
            step_status = "ok"
        except Exception as exc:
            step_status = "error"
            step["detail"] = _truncate(str(exc), 160)
            raise
        finally:
            end_mono = time.monotonic()
            with self._lock:
                step["status"] = step_status
                step["duration_ms"] = int((end_mono - now_mono) * 1000)
                rec = self._active.get(req_id)
                if rec is not None and rec["current_stage"] == label:
                    rec["current_stage"] = prev_stage or "finalizing"
                    rec["stage_started_mono"] = prev_stage_mono or end_mono

    @contextmanager
    def track_llm_call(self, engine_key: str, model: str, base_url: str, prompt_chars: int):
        req_id = self._current_request_id()
        now_mono = time.monotonic()
        now_iso = _utc_now_iso()
        label = f"llm:{engine_key}"
        step: Dict[str, Any] = {
            "label": label,
            "kind": "llm",
            "engine": engine_key,
            "model": model,
            "status": "running",
            "started_at": now_iso,
            "started_mono": now_mono,
            "duration_ms": None,
            "detail": f"{model} · {prompt_chars:,} chars",
        }

        prev_stage = None
        prev_stage_mono = None
        with self._lock:
            self._busy_engines[engine_key] = {
                "request_id": req_id,
                "model": model,
                "url": base_url,
                "prompt_chars": prompt_chars,
                "started_at": now_iso,
                "started_mono": now_mono,
            }
            if req_id and req_id in self._active:
                rec = self._active[req_id]
                prev_stage = rec["current_stage"]
                prev_stage_mono = rec["stage_started_mono"]
                rec["current_stage"] = label
                rec["stage_started_mono"] = now_mono
                rec["active_engine"] = {
                    "key": engine_key,
                    "model": model,
                    "url": base_url,
                    "prompt_chars": prompt_chars,
                    "started_mono": now_mono,
                }
                rec["steps"].append(step)

        try:
            yield
            step_status = "ok"
        except Exception as exc:
            step_status = "error"
            step["detail"] = _truncate(f"{model} · {exc}", 160)
            raise
        finally:
            end_mono = time.monotonic()
            with self._lock:
                busy = self._busy_engines.get(engine_key)
                if busy and busy.get("started_mono") == now_mono:
                    self._busy_engines.pop(engine_key, None)
                step["status"] = step_status
                step["duration_ms"] = int((end_mono - now_mono) * 1000)
                if req_id and req_id in self._active:
                    rec = self._active[req_id]
                    if rec.get("active_engine") and rec["active_engine"].get("started_mono") == now_mono:
                        rec["active_engine"] = None
                    if rec["current_stage"] == label:
                        rec["current_stage"] = prev_stage or "finalizing"
                        rec["stage_started_mono"] = prev_stage_mono or end_mono

    def clear_recent(self) -> None:
        with self._lock:
            self._recent.clear()

    def _serialize_step(self, step: Dict[str, Any], now_mono: float) -> Dict[str, Any]:
        duration_ms = (
            step["duration_ms"]
            if step["duration_ms"] is not None
            else int((now_mono - step["started_mono"]) * 1000)
        )
        out: Dict[str, Any] = {
            "label": step["label"],
            "kind": step["kind"],
            "status": step["status"],
            "started_at": step["started_at"],
            "duration_ms": duration_ms,
        }
        if step.get("engine"):
            out["engine"] = step["engine"]
        if step.get("model"):
            out["model"] = step["model"]
        if step.get("detail"):
            out["detail"] = step["detail"]
        return out

    def get_snapshot(self) -> Dict[str, Any]:
        now_mono = time.monotonic()
        with self._lock:
            active_requests: List[Dict[str, Any]] = []
            for rec in self._active.values():
                elapsed_ms = int((now_mono - rec["started_mono"]) * 1000)
                stage_elapsed_ms = int((now_mono - rec["stage_started_mono"]) * 1000)
                ae = rec.get("active_engine")
                active_engine = None
                if ae:
                    active_engine = {
                        "key": ae["key"],
                        "model": ae["model"],
                        "url": ae["url"],
                        "prompt_chars": ae["prompt_chars"],
                        "elapsed_ms": int((now_mono - ae["started_mono"]) * 1000),
                    }
                stalled = (
                    stage_elapsed_ms >= self._stall_threshold_ms
                    or elapsed_ms >= self._stall_threshold_ms * 2
                )
                active_requests.append(
                    {
                        "request_id": rec["request_id"],
                        "channel_id": rec["channel_id"],
                        "channel_name": rec["channel_name"],
                        "username": rec["username"],
                        "message_preview": rec["message_preview"],
                        "started_at": rec["started_at"],
                        "elapsed_ms": elapsed_ms,
                        "current_stage": rec["current_stage"],
                        "stage_elapsed_ms": stage_elapsed_ms,
                        "active_engine": active_engine,
                        "stalled": stalled,
                        "steps": [self._serialize_step(s, now_mono) for s in rec["steps"]],
                    }
                )

            busy_engines = {
                key: {
                    "request_id": info["request_id"],
                    "model": info["model"],
                    "url": info["url"],
                    "prompt_chars": info["prompt_chars"],
                    "elapsed_ms": int((now_mono - info["started_mono"]) * 1000),
                }
                for key, info in self._busy_engines.items()
            }

            return {
                "server_time": _utc_now_iso(),
                "in_flight_count": len(active_requests),
                "stall_threshold_ms": self._stall_threshold_ms,
                "active_requests": active_requests,
                "busy_engines": busy_engines,
                "recent_requests": list(self._recent),
            }


thinking_monitor = ThinkingMonitor()
