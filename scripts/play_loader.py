#!/usr/bin/env python3
"""Load Observability Gambit recordings onto a Grafana Cloud stack (Grafana Play).

Reads the release archives of the 14 real-1, real-2 and real-3 settings and
sends them, time-shifted to now, to a stack's OTLP gateway as OTLP/JSON:

  traces   all spans of all 78,744 moves, with full content: prompts, model
           answers and the providers' reasoning summaries. Original trace and
           span IDs are kept.
  logs     one gen_ai.evaluation.result record per move (the Stockfish grade).
           real-3 records come from the archive; real-1 and real-2 have no logs
           archive, so their records are rebuilt from the trace data.
  metrics  the real-3 runs' gen_ai.* metrics, sent once, live-paced.

Commands:

  reload   traces and evaluation logs (run every 25 days: Play keeps traces 30
           days and logs 31 days)
  metrics  metrics, once (takes hours: Mimir only accepts samples less than
           2 hours old, so every export is sent when its shifted time comes)

Both take --dry-run: everything is prepared, counted and measured, nothing is
sent and no credentials are needed.

Credentials come only from the environment: GRAFANA_OTLP_ENDPOINT (for
example https://otlp-gateway-prod-us-central-0.grafana.net/otlp),
GRAFANA_INSTANCE_ID and GRAFANA_API_TOKEN. They are never printed or written.

--archives is a folder with one subfolder per release tag, as made by
  gh release download <tag> --repo nicolevanderhoeven/gambit-data -D <archives>/<tag>

Content and Grafana Cloud. Grafana Cloud drops gen_ai.input.messages and
gen_ai.output.messages from stored spans, so the content is copied to
gambit.prompt.input, gambit.prompt.output and gambit.prompt.system (the same
keys as collector/cloud.yaml in the game repo). The plain text of the reasoning
and of the answer is added as gambit.reasoning and gambit.answer. Tempo cuts
every attribute value at max_attribute_bytes (2,048 bytes by default, also on
Grafana Cloud) without a marker, so a longer gambit.* value is split into
parts: <key> holds part 1, <key>.part02, <key>.part03 ... the rest, and
<key>.parts the number of parts. Joining the parts in order gives the value back.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import tarfile
import threading
import time
import urllib.error
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterable, Iterator

# Release tag -> (batch, effort requested, model). Effort "" means the client
# sent none. Same settings as scripts/build_hf_dataset.py.
RUNS: dict[str, tuple[str, str, str]] = {
    "real-1-claude-haiku-4-5": ("real-1", "", "claude-haiku-4-5-20251001"),
    "real-1-gpt-5.4-mini": ("real-1", "none", "gpt-5.4-mini"),
    "real-1-claude-sonnet-5-5": ("real-1", "", "claude-sonnet-5-5"),
    "real-1-claude-haiku-5-5": ("real-1", "", "claude-haiku-5-5"),
    "real-1-qwen3-14b-awq": ("real-1", "", "qwen3-14b-awq"),
    "real-2-claude-haiku-5-5": ("real-2", "medium", "claude-haiku-5-5"),
    "real-2-gpt-5.4-mini": ("real-2", "low", "gpt-5.4-mini"),
    "real-3-claude-haiku-5-5-low": ("real-3", "low", "claude-haiku-5-5"),
    "real-3-claude-haiku-5-5-high": ("real-3", "high", "claude-haiku-5-5"),
    "real-3-claude-sonnet-5-5-medium": ("real-3", "medium", "claude-sonnet-5-5"),
    "real-3-claude-opus-5-5-medium": ("real-3", "medium", "claude-opus-5-5"),
    "real-3-gpt-6-luna-low": ("real-3", "low", "gpt-6-luna"),
    "real-3-gpt-6-luna-medium": ("real-3", "medium", "gpt-6-luna"),
    "real-3-gpt-6-luna-high": ("real-3", "high", "gpt-6-luna"),
}

# Span content copied for Grafana Cloud, as in the game repo's collector/cloud.yaml.
CONTENT_COPIES = {
    "gen_ai.input.messages": "gambit.prompt.input",
    "gen_ai.output.messages": "gambit.prompt.output",
    "gen_ai.system_instructions": "gambit.prompt.system",
}
TEMPO_MAX_ATTRIBUTE_BYTES = 2048
ROOT = {"traces": "resourceSpans", "logs": "resourceLogs", "metrics": "resourceMetrics"}
EVAL_EVENT = "gen_ai.evaluation.result"
DETAILS_EVENT = "gen_ai.client.inference.operation.details"
NS = 1_000_000_000
SIGNALS = ("traces", "logs")  # what reload sends


# --------------------------------------------------------------------------- archives

def archive_path(archives: Path, run: str, member: str) -> Path:
    """Traces are in <run>.tar.gz; logs and metrics in <run>-metrics-logs.tar.gz (real-3 only)."""
    name = f"{run}.tar.gz" if member.startswith("data/") else f"{run}-metrics-logs.tar.gz"
    return archives / run / name


def archive_lines(archives: Path, run: str, member: str) -> Iterator[str]:
    """Yield the lines of one member (matched by its path ending) of a run's archive."""
    path = archive_path(archives, run, member)
    if not path.exists():
        raise FileNotFoundError(f"{path} not found (gh release download {run} -D {archives / run})")
    with tarfile.open(path, "r:gz") as tar:
        for info in tar:
            if info.isfile() and info.name.lstrip("./").endswith(member):
                f = tar.extractfile(info)
                assert f is not None
                for raw in f:
                    if raw.strip():
                        yield raw.decode("utf-8")
                return
    raise FileNotFoundError(f"{path}: no {member}")


def has_member(archives: Path, run: str, member: str) -> bool:
    return archive_path(archives, run, member).exists()


# --------------------------------------------------------------------------- attribute helpers

def anyvalue(v):
    """Python value of an OTLP AnyValue (scalars only; arrays/maps returned raw)."""
    if not v:
        return None
    k, x = next(iter(v.items()))
    if k == "intValue":
        return int(x)
    return x


def kv(key: str, value) -> dict:
    if isinstance(value, bool):
        v = {"boolValue": value}
    elif isinstance(value, int):
        v = {"intValue": str(value)}
    elif isinstance(value, float):
        v = {"doubleValue": value}
    else:
        v = {"stringValue": value}
    return {"key": key, "value": v}


def attr_map(attrs: list[dict] | None) -> dict:
    return {a["key"]: anyvalue(a["value"]) for a in attrs or []}


def shift_ns(v, delta_ns: int):
    """Add delta_ns to a nanosecond timestamp string; unset or zero stays as is."""
    if v in (None, "", "0", 0):
        return v
    return str(int(v) + delta_ns)


def split_utf8(text: str, max_bytes: int) -> list[str]:
    """Split text into parts of at most max_bytes UTF-8 bytes, never inside a character."""
    if max_bytes < 4:
        raise ValueError("max_bytes must be at least 4")
    data = text.encode("utf-8")
    parts, i = [], 0
    while i < len(data):
        j = min(i + max_bytes, len(data))
        while j < len(data) and (data[j] & 0xC0) == 0x80:  # j is inside a character
            j -= 1
        parts.append(data[i:j].decode("utf-8"))
        i = j
    return parts or [""]


def split_attribute(key: str, text: str, max_bytes: int) -> list[dict]:
    """One attribute if it fits, else <key> (part 1), <key>.partNN and <key>.parts."""
    if max_bytes <= 0 or len(text.encode("utf-8")) <= max_bytes:
        return [kv(key, text)]
    parts = split_utf8(text, max_bytes)
    out = [kv(key, parts[0])]
    out += [kv(f"{key}.part{i:02d}", p) for i, p in enumerate(parts[1:], start=2)]
    out.append(kv(f"{key}.parts", len(parts)))
    return out


def message_text(messages_json: str, part_type: str) -> str:
    """Join the content of every part of one type ('reasoning', 'text') in gen_ai messages JSON."""
    try:
        msgs = json.loads(messages_json)
    except (TypeError, ValueError):
        return ""
    out = []
    for m in msgs if isinstance(msgs, list) else []:
        for p in (m or {}).get("parts") or []:
            if p and p.get("type") == part_type and p.get("content"):
                out.append(p["content"])
    return "\n\n".join(out)


# --------------------------------------------------------------------------- resource

def set_resource(resource: dict, run: str, instance_id: str) -> None:
    """Name the run as the HF dataset does (gambit.run = release tag) and give it its own instance."""
    batch, effort, model = RUNS[run]
    attrs = resource.setdefault("attributes", [])
    old = attr_map(attrs)
    fixed = {
        "gambit.run": run,
        "gambit.batch": batch,
        "gambit.model": model,
        "gambit.effort": effort or "unset",
        "service.instance.id": instance_id,
    }
    if old.get("gambit.run") and old["gambit.run"] != run:
        fixed["gambit.run.recorded"] = old["gambit.run"]
    attrs[:] = [a for a in attrs if a["key"] not in fixed] + [kv(k, v) for k, v in fixed.items()]


# --------------------------------------------------------------------------- traces

class Stats(Counter):
    def max(self, key: str, value: int) -> None:
        if value > self[key]:
            self[key] = value


def add_content_attributes(span: dict, max_attr_bytes: int, stats: Stats) -> None:
    """Copy content to gambit.prompt.*, add gambit.reasoning / gambit.answer, split long values."""
    attrs = span.get("attributes") or []
    have = attr_map(attrs)
    new: list[dict] = []
    for src, dst in CONTENT_COPIES.items():
        v = have.get(src)
        if isinstance(v, str) and v:
            new += split_attribute(dst, v, max_attr_bytes)
            stats.max("longest_content_value_bytes", len(v.encode("utf-8")))
    out_json = have.get("gen_ai.output.messages")
    if isinstance(out_json, str):
        for part_type, dst in (("reasoning", "gambit.reasoning"), ("text", "gambit.answer")):
            text = message_text(out_json, part_type)
            if text:
                new += split_attribute(dst, text, max_attr_bytes)
                stats.max(f"longest_{dst}_bytes", len(text.encode("utf-8")))
                stats[f"spans_with_{dst}"] += 1
    if not new:
        return
    for a in new:
        if a["key"].endswith(".parts"):
            stats["values_split"] += 1
            stats["extra_parts"] += int(a["value"]["intValue"]) - 1
    keys = {a["key"] for a in new}
    span["attributes"] = [a for a in attrs if a["key"] not in keys] + new


def count_long_other(span: dict, max_attr_bytes: int, stats: Stats) -> None:
    """Count attributes other than the gambit.* copies that Tempo would cut."""
    for a in span.get("attributes") or []:
        v = a["value"].get("stringValue")
        if v is not None and not a["key"].startswith("gambit.") and len(v.encode("utf-8")) > max_attr_bytes:
            stats[f"over_limit:{a['key']}"] += 1


def prep_trace_doc(doc: dict, run: str, instance_id: str, delta_ns: int, max_attr_bytes: int,
                   stats: Stats) -> list[dict]:
    """Transform one ExportTraceServiceRequest; returns its resourceSpans."""
    out = []
    for rs in doc.get("resourceSpans") or []:
        set_resource(rs.setdefault("resource", {}), run, instance_id)
        for ss in rs.get("scopeSpans") or []:
            for s in ss.get("spans") or []:
                s["startTimeUnixNano"] = shift_ns(s.get("startTimeUnixNano"), delta_ns)
                s["endTimeUnixNano"] = shift_ns(s.get("endTimeUnixNano"), delta_ns)
                for ev in s.get("events") or []:
                    ev["timeUnixNano"] = shift_ns(ev.get("timeUnixNano"), delta_ns)
                count_long_other(s, max_attr_bytes, stats)
                add_content_attributes(s, max_attr_bytes, stats)
                stats["spans"] += 1
        out.append(rs)
    return out


# --------------------------------------------------------------------------- evaluation logs

class TraceIndex:
    """What one pass over a run's traces must remember: time range, and per trace the
    few fields an evaluation log needs (for runs without a logs archive)."""

    def __init__(self) -> None:
        self.first_ns: int | None = None
        self.last_ns: int | None = None
        self.trace_ids: set[str] = set()
        self.resource: dict[str, dict] = {}
        self.evaluate: dict[str, tuple[str, dict]] = {}   # traceId -> (end time, attrs)
        self.move: dict[str, dict] = {}                   # traceId -> chess.move attrs
        self.invoke: dict[str, str] = {}                  # traceId -> invoke_agent spanId
        self.last_chat: dict[str, tuple[int, str | None]] = {}  # traceId -> (end, response id)

    def add_doc(self, doc: dict) -> None:
        for rs in doc.get("resourceSpans") or []:
            res = rs.get("resource") or {}
            for ss in rs.get("scopeSpans") or []:
                for s in ss.get("spans") or []:
                    tid = s["traceId"]
                    self.trace_ids.add(tid)
                    self.resource.setdefault(tid, res)
                    a, b = int(s["startTimeUnixNano"]), int(s["endTimeUnixNano"])
                    self.first_ns = a if self.first_ns is None else min(self.first_ns, a)
                    self.last_ns = b if self.last_ns is None else max(self.last_ns, b)
                    name = s.get("name", "")
                    if name == "chess.evaluate":
                        self.evaluate.setdefault(tid, (s["endTimeUnixNano"], attr_map(s.get("attributes"))))
                    elif name == "chess.move":
                        self.move.setdefault(tid, attr_map(s.get("attributes")))
                    elif name.startswith("invoke_agent"):
                        self.invoke.setdefault(tid, s["spanId"])
                    elif name.startswith("chat"):
                        prev = self.last_chat.get(tid)
                        if prev is None or b >= prev[0]:
                            self.last_chat[tid] = (b, attr_map(s.get("attributes")).get("gen_ai.response.id"))


def explanation(san, best, depth, cp_loss, wcd: float) -> str:
    return (f"Played {san}; Stockfish's best was {best} at depth {depth}. "
            f"Centipawn loss {cp_loss}, winning chances dropped by {wcd:.3f}.")


def regen_eval_logs(index: TraceIndex, skipped: Counter) -> list[tuple[dict, dict]]:
    """Rebuild gen_ai.evaluation.result records from traces: [(resource, logRecord)].

    Same rules as the Play Dev test (5,096 of 5,096 real-3 records matched): label from
    chess.move.class, score from chess.eval.win_chance_drop, record time = chess.evaluate
    end, span = invoke_agent, response id from the last chat span unless the move fell back.
    """
    out = []
    need = ("chess.eval.best_move", "chess.eval.depth", "chess.eval.cp_loss",
            "chess.eval.win_chance_drop", "chess.move.class")
    for tid in sorted(index.trace_ids):
        if tid not in index.evaluate or tid not in index.move or tid not in index.invoke:
            skipped["incomplete trace"] += 1
            continue
        end, e = index.evaluate[tid]
        m = index.move[tid]
        if any(k not in e for k in need) or "chess.move.san" not in m:
            skipped["no eval attributes"] += 1
            continue
        wcd = float(e["chess.eval.win_chance_drop"])
        text = explanation(m["chess.move.san"], e["chess.eval.best_move"], e["chess.eval.depth"],
                           e["chess.eval.cp_loss"], wcd)
        fallback = str(m.get("chess.fallback")).lower() == "true"
        attrs = [kv("gen_ai.evaluation.name", "stockfish_move_quality"),
                 kv("gen_ai.evaluation.score.value", wcd),
                 kv("gen_ai.evaluation.score.label", e["chess.move.class"]),
                 kv("gen_ai.evaluation.explanation", text),
                 kv("chess.game.id", m["chess.game.id"]),
                 kv("chess.ply", int(m["chess.ply"]))]
        rid = (index.last_chat.get(tid) or (0, None))[1]
        if rid and not fallback:
            attrs.append(kv("gen_ai.response.id", rid))
        attrs.append(kv("gen_ai.conversation.id", m["gen_ai.conversation.id"]))
        if fallback:
            attrs.append(kv("chess.fallback", True))
        rec = {"timeUnixNano": end, "severityNumber": 9, "severityText": "INFO",
               "body": {"stringValue": text}, "attributes": attrs, "traceId": tid,
               "spanId": index.invoke[tid], "eventName": EVAL_EVENT}
        out.append((index.resource[tid], rec))
    return out


def archived_eval_logs(lines: Iterable[str], trace_ids: set[str], dropped: Counter) -> list[tuple[dict, dict]]:
    """Evaluation and exception records of a logs archive: [(resource, logRecord)].

    The inference.operation.details records are left out: they repeat the prompt and
    answer that the spans already carry in full, and would double the log volume.
    """
    out = []
    for line in lines:
        for rl in json.loads(line).get("resourceLogs") or []:
            res = rl.get("resource") or {}
            for sl in rl.get("scopeLogs") or []:
                for r in sl.get("logRecords") or []:
                    ev = r.get("eventName")
                    if ev == DETAILS_EVENT:
                        dropped["details (content is in the spans)"] += 1
                        continue
                    if r.get("traceId") not in trace_ids:
                        dropped["not in a loaded trace"] += 1
                        continue
                    out.append((res, r))
    return out


def readable_body(rec: dict) -> None:
    """The game left the body unset (the file exporter wrote INVALID); use the explanation."""
    body = (rec.get("body") or {}).get("stringValue")
    if body not in (None, "", "INVALID"):
        return
    a = attr_map(rec.get("attributes"))
    text = a.get("gen_ai.evaluation.explanation") or a.get("exception.message") or a.get("error.type") \
        or rec.get("eventName") or ""
    rec["body"] = {"stringValue": str(text)}


def prep_logs(records: list[tuple[dict, dict]], run: str, instance_id: str, delta_ns: int) -> list[dict]:
    """Shift, fix bodies and sort by time: one stream per run, sent oldest first, because
    Loki silently drops a line more than an hour behind its stream's newest line."""
    records = sorted(records, key=lambda x: int(x[1]["timeUnixNano"]))
    out = []
    for res, rec in records:
        res = json.loads(json.dumps(res))
        set_resource(res, run, instance_id)
        rec["timeUnixNano"] = shift_ns(rec["timeUnixNano"], delta_ns)
        if rec.get("observedTimeUnixNano"):
            rec["observedTimeUnixNano"] = shift_ns(rec["observedTimeUnixNano"], delta_ns)
        readable_body(rec)
        out.append({"resource": res, "scopeLogs": [{"scope": {"name": "gambit-data/play_loader"},
                                                    "logRecords": [rec]}]})
    return out


# --------------------------------------------------------------------------- metrics

def data_points(metric: dict) -> list[dict]:
    for k, v in metric.items():
        if isinstance(v, dict) and "dataPoints" in v:
            return v["dataPoints"]
    return []


def export_time_ns(doc: dict) -> int | None:
    for rm in doc.get("resourceMetrics") or []:
        for sm in rm.get("scopeMetrics") or []:
            for m in sm.get("metrics") or []:
                for p in data_points(m):
                    return int(p["timeUnixNano"])
    return None


def compress_gaps(times: list[int], max_idle_ns: int, step_ns: int) -> list[int]:
    """Per-export extra offset that shortens idle gaps longer than max_idle_ns to step_ns
    (real-3 Opus has a 9-hour pause between its sample game and the main run)."""
    offsets, skip = [], 0
    for i, t in enumerate(times):
        if i and t - times[i - 1] > max_idle_ns:
            skip += (t - times[i - 1]) - step_ns
        offsets.append(-skip)
    return offsets


def prep_metric_doc(doc: dict, run: str, instance_id: str, delta_ns: int) -> int:
    n = 0
    for rm in doc.get("resourceMetrics") or []:
        set_resource(rm.setdefault("resource", {}), run, instance_id)
        for sm in rm.get("scopeMetrics") or []:
            for m in sm.get("metrics") or []:
                for p in data_points(m):
                    p["startTimeUnixNano"] = shift_ns(p.get("startTimeUnixNano"), delta_ns)
                    p["timeUnixNano"] = shift_ns(p["timeUnixNano"], delta_ns)
                    for e in p.get("exemplars") or []:
                        e["timeUnixNano"] = shift_ns(e.get("timeUnixNano"), delta_ns)
                    n += 1
    return n


# --------------------------------------------------------------------------- sending

REJECTED_KEYS = ("rejectedSpans", "rejectedLogRecords", "rejectedDataPoints")


def rejected(text: str) -> bool:
    """Whether an OTLP/JSON response body reports rejected items.

    Grafana Cloud answers every accepted request with {"partialSuccess":{}}: an empty
    partial success means nothing was rejected. Only a rejected count above 0 or an
    error message counts. A body that is not JSON is kept as a rejection, to be read.
    """
    if text in ("", "{}"):
        return False
    try:
        body = json.loads(text)
    except ValueError:
        return True
    ps = body.get("partialSuccess") if isinstance(body, dict) else None
    if not isinstance(ps, dict):
        return not (isinstance(body, dict) and set(body) <= {"partialSuccess"})
    try:
        count = sum(int(ps.get(k) or 0) for k in REJECTED_KEYS)
    except (TypeError, ValueError):
        return True
    return count > 0 or bool(ps.get("errorMessage"))


class Sender:
    """Batched OTLP/JSON POSTs with retries. Credentials from the environment only."""

    RETRY_HTTP = {408, 429, 500, 502, 503, 504}

    def __init__(self, kind: str, dry_run: bool, batch_bytes: int, max_bytes_per_s: float,
                 retries: int = 6, opener: Callable | None = None, sleep: Callable = time.sleep) -> None:
        self.kind, self.root, self.dry_run = kind, ROOT[kind], dry_run
        self.batch_bytes, self.max_bytes_per_s, self.retries = batch_bytes, max_bytes_per_s, retries
        self.opener = opener or urllib.request.urlopen
        self.sleep = sleep
        self.batch: list[dict] = []
        self.size = 0
        self.stats = Counter()
        self.errors: Counter = Counter()
        self.partial: list[str] = []
        self.t_start = time.monotonic()
        if not dry_run:
            missing = [v for v in ("GRAFANA_OTLP_ENDPOINT", "GRAFANA_INSTANCE_ID", "GRAFANA_API_TOKEN")
                       if not os.environ.get(v)]
            if missing:
                raise SystemExit(f"missing environment variables: {', '.join(missing)} (or use --dry-run)")
            self.url = os.environ["GRAFANA_OTLP_ENDPOINT"].rstrip("/") + f"/v1/{kind}"
            cred = f"{os.environ['GRAFANA_INSTANCE_ID']}:{os.environ['GRAFANA_API_TOKEN']}"
            self._auth = "Basic " + base64.b64encode(cred.encode()).decode()

    def add(self, item: dict) -> None:
        n = len(json.dumps(item, separators=(",", ":")))
        if self.batch and self.size + n > self.batch_bytes:
            self.flush()
        self.batch.append(item)
        self.size += n

    def flush(self) -> None:
        if not self.batch:
            return
        body = json.dumps({self.root: self.batch}, separators=(",", ":")).encode()
        self.stats["requests"] += 1
        self.stats["bytes"] += len(body)
        self.stats["max_request_bytes"] = max(self.stats["max_request_bytes"], len(body))
        self.batch, self.size = [], 0
        if not self.dry_run:
            self._post(body)

    def _post(self, body: bytes) -> None:
        if self.max_bytes_per_s > 0:  # never faster than the cap, on average
            wait = self.stats["bytes"] / self.max_bytes_per_s - (time.monotonic() - self.t_start)
            if wait > 0:
                self.sleep(wait)
        for attempt in range(self.retries + 1):
            req = urllib.request.Request(self.url, data=body, method="POST", headers={
                "Content-Type": "application/json", "Authorization": self._auth})
            try:
                with self.opener(req, timeout=120) as r:
                    resp = r.read()
                self.stats["requests_ok"] += 1
                text = resp.strip().decode("utf-8", "replace") if resp else ""
                if rejected(text):  # OTLP partial success: some items were rejected
                    self.stats["partial_success_bodies"] += 1
                    if len(self.partial) < 5:
                        self.partial.append(text[:300])
                return
            except urllib.error.HTTPError as e:
                detail = e.read()[:300].decode("utf-8", "replace")
                if e.code in self.RETRY_HTTP and attempt < self.retries:
                    self.stats["retries"] += 1
                    self.sleep(min(60, 2 ** attempt))
                    continue
                self.stats["requests_failed"] += 1
                self.errors[(e.code, detail)] += 1
                if e.code in (401, 403):
                    raise SystemExit(f"{self.kind}: HTTP {e.code} from the OTLP gateway ({detail}); "
                                     "check GRAFANA_INSTANCE_ID and GRAFANA_API_TOKEN (write scopes)")
                return
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                if attempt < self.retries:
                    self.stats["retries"] += 1
                    self.sleep(min(60, 2 ** attempt))
                    continue
                self.stats["requests_failed"] += 1
                self.errors[("network", str(getattr(e, "reason", e))[:300])] += 1

    def report(self) -> dict:
        self.flush()
        out = {"kind": self.kind, **{k: v for k, v in self.stats.items()}}
        if self.partial:
            out["partial_success_examples"] = self.partial
        if self.errors:
            out["errors"] = [{"http": k[0], "body": k[1], "count": v} for k, v in self.errors.items()]
        return out

    @property
    def failed(self) -> bool:
        return bool(self.stats["requests_failed"] or self.stats["partial_success_bodies"])


# --------------------------------------------------------------------------- commands

def mb(n: int) -> str:
    return f"{n / 1e6:,.1f} MB"


def reload_run(args, run: str, log: Callable[[str], None]) -> dict:
    t0 = time.time()
    # Pass 1: time range and the fields the evaluation logs need.
    index = TraceIndex()
    for line in archive_lines(args.archives, run, "data/traces/traces.jsonl"):
        index.add_doc(json.loads(line))
    if index.last_ns is None:
        raise SystemExit(f"{run}: no spans")
    skipped, dropped = Counter(), Counter()
    if has_member(args.archives, run, "logs.jsonl"):
        records = archived_eval_logs(archive_lines(args.archives, run, "logs.jsonl"), index.trace_ids, dropped)
        log_source = "archive"
    else:
        records = regen_eval_logs(index, skipped)
        log_source = "regenerated from traces"
    last_ns = max([index.last_ns] + [int(r["timeUnixNano"]) for _, r in records])
    # The run ends --end-lag-s before now: spans must be recent when loaded, or
    # Tempo's attribute search will not find them (Play Dev test, section 2).
    delta_ns = int((time.time() - args.end_lag_s) * NS) - last_ns
    shifts = getattr(args, "shifts", None)
    if shifts:
        if run not in shifts:
            raise SystemExit(f"{run}: no shift_s for it in --shift-from")
        delta_ns = shifts[run] * NS
    instance_id = run

    signals = getattr(args, "signals", SIGNALS)

    # Pass 2: send the spans.
    stats = Stats()
    trace_bytes: Counter = Counter()
    traces = Sender("traces", args.dry_run, args.batch_bytes, getattr(args, "max_trace_bytes_per_s", 0)) \
        if "traces" in signals else None
    if traces:
        for line in archive_lines(args.archives, run, "data/traces/traces.jsonl"):
            for rs in prep_trace_doc(json.loads(line), run, instance_id, delta_ns, args.max_attr_bytes, stats):
                for ss in rs.get("scopeSpans") or []:
                    for sp in ss.get("spans") or []:
                        trace_bytes[sp["traceId"]] += len(json.dumps(sp, separators=(",", ":")))
                traces.add(rs)
    tr = traces.report() if traces else {"kind": "traces", "skipped": True}

    logs = Sender("logs", args.dry_run, args.batch_bytes, args.max_bytes_per_s) if "logs" in signals else None
    if logs:
        for item in prep_logs(records, run, instance_id, delta_ns):
            logs.add(item)
    lr = logs.report() if logs else {"kind": "logs", "skipped": True}

    result = {
        "run": run, "traces": len(index.trace_ids), "spans": stats["spans"],
        "shift_s": round(delta_ns / NS), "span_hours": round((index.last_ns - index.first_ns) / 3.6e12, 2),
        "log_records": len(records), "log_source": log_source,
        "traces_send": tr, "logs_send": lr,
        "content": {k: v for k, v in stats.items() if k != "spans"},
        "seconds": round(time.time() - t0, 1),
    }
    if trace_bytes:
        result["largest_trace_span_bytes"] = max(trace_bytes.values())
    if skipped:
        result["log_records_skipped"] = dict(skipped)
    if dropped:
        result["log_records_left_out"] = dict(dropped)
    result["failed"] = bool((traces and traces.failed) or (logs and logs.failed))
    log(json.dumps(result))
    return result


def cmd_reload(args) -> int:
    runs = selected_runs(args)
    total = Counter()
    failed = []
    t0 = time.time()
    for run in runs:
        r = reload_run(args, run, print)
        for k in ("traces", "spans", "log_records"):
            total[k] += r[k]
        total["trace_bytes"] += r["traces_send"].get("bytes", 0)
        total["log_bytes"] += r["logs_send"].get("bytes", 0)
        total["trace_requests"] += r["traces_send"].get("requests", 0)
        total["log_requests"] += r["logs_send"].get("requests", 0)
        total["values_split"] += r["content"].get("values_split", 0)
        total["largest_trace"] = max(total["largest_trace"], r.get("largest_trace_span_bytes", 0))
        if r["failed"]:
            failed.append(run)
    mode = "DRY RUN, nothing sent" if args.dry_run else "sent"
    print(f"\n{mode}: {len(runs)} runs, {total['traces']:,} traces, {total['spans']:,} spans, "
          f"{total['log_records']:,} evaluation log records")
    print(f"  traces OTLP/JSON {mb(total['trace_bytes'])} in {total['trace_requests']:,} requests; "
          f"logs {mb(total['log_bytes'])} in {total['log_requests']:,} requests")
    print(f"  {total['values_split']:,} content values longer than {args.max_attr_bytes} bytes split into parts")
    print(f"  largest trace {total['largest_trace'] / 1e3:,.0f} KB of span JSON (Grafana Cloud limit 5 MB per trace)")
    if args.dry_run:
        t_rate, l_rate = args.max_trace_bytes_per_s or 0, args.max_bytes_per_s or 0
        if t_rate and l_rate:
            print(f"  sending at the caps ({mb(int(t_rate))}/s traces, {mb(int(l_rate))}/s logs) takes at least "
                  f"{(total['trace_bytes'] / t_rate + total['log_bytes'] / l_rate) / 60:,.0f} min")
    print(f"  {time.time() - t0:,.0f} s")
    if failed:
        print(f"FAILED for {', '.join(failed)}: see the errors above", file=sys.stderr)
        return 1
    return 0


def metrics_run(args, run: str, load_date: str, start_wall: float, log: Callable[[str], None]) -> dict:
    docs = [json.loads(line) for line in archive_lines(args.archives, run, "metrics.jsonl")]
    docs = [d for d in docs if export_time_ns(d) is not None]
    docs.sort(key=export_time_ns)
    times = [export_time_ns(d) for d in docs]
    offsets = compress_gaps(times, int(args.max_idle_s * NS), int(15 * NS))
    paced = [t + o for t, o in zip(times, offsets)]
    # The first export lands --head-start-s in the past (inside Mimir's 2-hour window),
    # so the first part of the run is sent at once and the rest as its time comes.
    delta_ns = int((start_wall - args.head_start_s) * NS) - paced[0]
    instance_id = f"{run}-{load_date}"
    sender = Sender("metrics", args.dry_run, args.batch_bytes, 0)
    points = 0
    for doc, extra in zip(docs, offsets):
        due = (int(export_time_ns(doc)) + extra + delta_ns) / NS
        if not args.dry_run:
            wait = due - time.time()
            if wait > 0:
                sender.flush()
                time.sleep(wait)
        points += prep_metric_doc(doc, run, instance_id, delta_ns + extra)
        for rm in doc["resourceMetrics"]:
            sender.add(rm)
        if not args.dry_run:
            sender.flush()
    r = sender.report()
    duration = (paced[-1] - paced[0]) / NS
    out = {"run": run, "instance": instance_id, "exports": len(docs), "points": points,
           "run_hours": round((times[-1] - times[0]) / 3.6e12, 2),
           "paced_hours": round(duration / 3600, 2),
           "wall_hours": round(max(0.0, duration - args.head_start_s) / 3600, 2),
           "send": r, "failed": sender.failed}
    log(json.dumps(out))
    return out


def cmd_metrics(args) -> int:
    runs = [r for r in selected_runs(args) if has_member(args.archives, r, "metrics.jsonl")]
    if args.head_start_s >= 7200:
        raise SystemExit("--head-start-s must be under 7200: Mimir rejects samples older than 2 hours")
    start = time.time()
    load_date = datetime.fromtimestamp(start, timezone.utc).strftime("%Y%m%d")
    results: list[dict] = []
    lock = threading.Lock()

    def say(text: str) -> None:
        with lock:
            print(text, flush=True)

    def one(run: str) -> None:
        results.append(metrics_run(args, run, load_date, start, say))

    threads = [threading.Thread(target=one, args=(r,)) for r in runs]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    mode = "DRY RUN, nothing sent" if args.dry_run else "sent"
    print(f"\n{mode}: {len(results)} runs, {sum(r['points'] for r in results):,} points, "
          f"{mb(sum(r['send'].get('bytes', 0) for r in results))}; wall time "
          f"{max([r['wall_hours'] for r in results] or [0]):.1f} h (runs in parallel)")
    return 1 if any(r["failed"] for r in results) else 0


def read_shifts(path: Path) -> dict[str, int]:
    """Each run's shift_s from the per-run JSON lines an earlier reload printed."""
    shifts = {}
    for line in path.read_text().splitlines():
        if line.startswith("{"):
            r = json.loads(line)
            if "run" in r and "shift_s" in r:
                shifts[r["run"]] = int(r["shift_s"])
    if not shifts:
        raise SystemExit(f"{path}: no per-run shift_s lines (use the output of an earlier reload)")
    return shifts


def selected_runs(args) -> list[str]:
    runs = args.runs.split(",") if args.runs else list(RUNS)
    unknown = [r for r in runs if r not in RUNS]
    if unknown:
        raise SystemExit(f"unknown run(s): {', '.join(unknown)}; known: {', '.join(RUNS)}")
    return runs


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, helptext in (("reload", "traces and evaluation logs (every 25 days)"),
                           ("metrics", "real-3 metrics, once, live-paced")):
        p = sub.add_parser(name, help=helptext)
        p.add_argument("--archives", type=Path, required=True, help="one folder per release tag")
        p.add_argument("--runs", default="", help="comma-separated release tags (default: all 14)")
        p.add_argument("--dry-run", action="store_true", help="prepare and count, send nothing")
        p.add_argument("--batch-bytes", type=int, default=1_500_000, help="OTLP/JSON request size")
    r = sub.choices["reload"]
    r.add_argument("--signals", default="traces,logs",
                   help="what to send: traces, logs or both (default). Resending logs stores a second "
                        "copy of every line; resending traces is safe, Tempo keeps the first copy")
    r.add_argument("--shift-from", type=Path, default=None,
                   help="reuse each run's shift_s from the output of an earlier reload, so resent traces "
                        "land at the same times as the logs already on the stack")
    r.add_argument("--end-lag-s", type=float, default=300, help="each run ends this long before now")
    r.add_argument("--max-attr-bytes", type=int, default=TEMPO_MAX_ATTRIBUTE_BYTES,
                   help="split gambit.* values longer than this (Tempo max_attribute_bytes); 0 = never")
    r.add_argument("--max-bytes-per-s", type=float, default=3_000_000,
                   help="average send rate cap for logs (Loki ingests 5 MB/s per tenant); 0 = none")
    r.add_argument("--max-trace-bytes-per-s", type=float, default=100_000,
                   help="average send rate cap for traces. On Grafana Play, traces sent at about 0.9 MB/s "
                        "were accepted (HTTP 200) but only about 3%% were stored; at 0.1 MB/s all were. "
                        "0 = none")
    m = sub.choices["metrics"]
    m.add_argument("--head-start-s", type=float, default=6000,
                   help="first export this far in the past (under Mimir's 2-hour window)")
    m.add_argument("--max-idle-s", type=float, default=600, help="shorten idle gaps longer than this")
    args = ap.parse_args(argv)
    if args.cmd == "reload":
        args.signals = tuple(x.strip() for x in args.signals.split(",") if x.strip())
        if not args.signals or set(args.signals) - set(SIGNALS):
            ap.error(f"--signals: give traces, logs or traces,logs (not {','.join(args.signals) or 'nothing'})")
        args.shifts = read_shifts(args.shift_from) if args.shift_from else None
    return cmd_reload(args) if args.cmd == "reload" else cmd_metrics(args)


if __name__ == "__main__":
    sys.exit(main())
