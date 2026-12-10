"""Offline tests for scripts/play_loader.py. Run: python3 -m unittest discover -s tests"""

import io
import json
import os
import sys
import tarfile
import tempfile
import unittest
import urllib.error
from collections import Counter
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import play_loader as pl  # noqa: E402

RUN = "real-2-claude-haiku-5-5"
T0 = 1_795_000_000_000_000_000  # ns


def s(key, value):
    return pl.kv(key, value)


def output_messages(reasoning, answer):
    parts = []
    if reasoning:
        parts.append({"type": "reasoning", "content": reasoning})
    parts.append({"type": "text", "content": answer})
    return json.dumps([{"role": "assistant", "parts": parts}])


def move_trace(tid, ply=2, san="e5", fallback=False, reasoning="I weigh e5 and c5.", t=T0):
    """One move as the game records it: chess.move > invoke_agent > chat, plus chess.evaluate."""
    move_attrs = [s("chess.game.id", "g1"), s("chess.ply", ply), s("chess.move.san", san),
                  s("gen_ai.conversation.id", "conv-1")]
    if fallback:
        move_attrs.append(s("chess.fallback", True))
    spans = [
        {"traceId": tid, "spanId": tid[:14] + "01", "name": "chess.move",
         "startTimeUnixNano": str(t), "endTimeUnixNano": str(t + 9_000_000), "attributes": move_attrs},
        {"traceId": tid, "spanId": tid[:14] + "02", "parentSpanId": tid[:14] + "01", "name": "invoke_agent chess-agent",
         "startTimeUnixNano": str(t), "endTimeUnixNano": str(t + 8_000_000), "attributes": []},
        {"traceId": tid, "spanId": tid[:14] + "03", "parentSpanId": tid[:14] + "02", "name": "chat claude-haiku-5-5",
         "startTimeUnixNano": str(t + 1), "endTimeUnixNano": str(t + 7_000_000),
         "events": [{"name": "x", "timeUnixNano": str(t + 5)}],
         "attributes": [s("gen_ai.input.messages", '[{"role":"user","parts":[{"type":"text","content":"FEN"}]}]'),
                        s("gen_ai.output.messages", output_messages(reasoning, f"MOVE: {san}")),
                        s("gen_ai.system_instructions", '[{"type":"text","content":"You are a chess player."}]'),
                        s("gen_ai.response.id", "resp-" + tid[:4])]},
        {"traceId": tid, "spanId": tid[:14] + "04", "parentSpanId": tid[:14] + "01", "name": "chess.evaluate",
         "startTimeUnixNano": str(t + 8_000_000), "endTimeUnixNano": str(t + 8_500_000),
         "attributes": [s("chess.eval.best_move", "c5"), s("chess.eval.depth", 14), s("chess.eval.cp_loss", 31),
                        s("chess.eval.win_chance_drop", 0.0421), s("chess.move.class", "inaccuracy")]},
    ]
    return {"resourceSpans": [{"resource": {"attributes": [s("service.name", "chess-agent"),
                                                           s("gambit.run", "real-2")]},
                               "scopeSpans": [{"scope": {"name": "game"}, "spans": spans}]}]}


class TimeShift(unittest.TestCase):
    def test_shift_ns(self):
        self.assertEqual(pl.shift_ns("100", 5), "105")
        self.assertEqual(pl.shift_ns("100", -5), "95")
        for unset in (None, "", "0"):
            self.assertEqual(pl.shift_ns(unset, 5), unset)

    def test_trace_shift_is_one_constant_and_keeps_ids(self):
        doc = move_trace("a" * 32)
        before = [(sp["spanId"], sp.get("parentSpanId"), int(sp["startTimeUnixNano"]), int(sp["endTimeUnixNano"]))
                  for sp in doc["resourceSpans"][0]["scopeSpans"][0]["spans"]]
        delta = 1_234_567_891_011
        out = pl.prep_trace_doc(doc, RUN, RUN, delta, 2048, pl.Stats())
        spans = out[0]["scopeSpans"][0]["spans"]
        for (sid, parent, a, b), sp in zip(before, spans):
            self.assertEqual(sp["traceId"], "a" * 32)
            self.assertEqual(sp["spanId"], sid)
            self.assertEqual(sp.get("parentSpanId"), parent)
            self.assertEqual(int(sp["startTimeUnixNano"]), a + delta)
            self.assertEqual(int(sp["endTimeUnixNano"]), b + delta)
        self.assertEqual(spans[2]["events"][0]["timeUnixNano"], str(T0 + 5 + delta))

    def test_logs_shift_and_sorted_oldest_first(self):
        recs = [({"attributes": []}, {"timeUnixNano": str(T0 + 30), "observedTimeUnixNano": str(T0 + 31),
                                      "body": {"stringValue": "INVALID"}, "eventName": pl.EVAL_EVENT,
                                      "attributes": [s("gen_ai.evaluation.explanation", "late")]}),
                ({"attributes": []}, {"timeUnixNano": str(T0 + 10), "eventName": pl.EVAL_EVENT,
                                      "attributes": [s("gen_ai.evaluation.explanation", "early")]})]
        out = pl.prep_logs(recs, RUN, RUN, 1000)
        times = [int(o["scopeLogs"][0]["logRecords"][0]["timeUnixNano"]) for o in out]
        self.assertEqual(times, [T0 + 1010, T0 + 1030])
        late = out[1]["scopeLogs"][0]["logRecords"][0]
        self.assertEqual(late["observedTimeUnixNano"], str(T0 + 1031))
        self.assertEqual(late["body"], {"stringValue": "late"})
        self.assertNotIn("observedTimeUnixNano", out[0]["scopeLogs"][0]["logRecords"][0])


class Content(unittest.TestCase):
    def test_split_utf8_parts_fit_and_join(self):
        text = "Kg8 é 🙂 " * 900
        for limit in (4, 5, 7, 2048):
            parts = pl.split_utf8(text, limit)
            self.assertEqual("".join(parts), text)
            self.assertTrue(all(len(p.encode()) <= limit for p in parts))

    def test_split_attribute_names(self):
        self.assertEqual(pl.split_attribute("k", "short", 2048), [pl.kv("k", "short")])
        attrs = pl.split_attribute("gambit.reasoning", "x" * 5000, 2048)
        keys = [a["key"] for a in attrs]
        self.assertEqual(keys, ["gambit.reasoning", "gambit.reasoning.part02", "gambit.reasoning.part03",
                                "gambit.reasoning.parts"])
        self.assertEqual(attrs[-1]["value"], {"intValue": "3"})
        self.assertEqual("".join(a["value"]["stringValue"] for a in attrs[:-1]), "x" * 5000)
        self.assertEqual(len(pl.split_attribute("k", "x" * 5000, 0)), 1)  # 0 = never split

    def test_content_copied_not_stripped(self):
        doc = move_trace("b" * 32, reasoning="R" * 3000)
        original = {a["key"]: a["value"] for a in doc["resourceSpans"][0]["scopeSpans"][0]["spans"][2]["attributes"]}
        stats = pl.Stats()
        chat = pl.prep_trace_doc(doc, RUN, RUN, 0, 2048, stats)[0]["scopeSpans"][0]["spans"][2]
        a = {x["key"]: x["value"] for x in chat["attributes"]}
        for src in pl.CONTENT_COPIES:  # originals kept as they were
            self.assertEqual(a[src], original[src])
        self.assertEqual(a["gambit.prompt.input"], original["gen_ai.input.messages"])
        self.assertEqual(a["gambit.prompt.system"], original["gen_ai.system_instructions"])
        out = original["gen_ai.output.messages"]["stringValue"]
        n = a["gambit.prompt.output.parts"]["intValue"]
        joined = a["gambit.prompt.output"]["stringValue"] + "".join(
            a[f"gambit.prompt.output.part{i:02d}"]["stringValue"] for i in range(2, int(n) + 1))
        self.assertEqual(joined, out)
        reasoning = a["gambit.reasoning"]["stringValue"] + a["gambit.reasoning.part02"]["stringValue"]
        self.assertEqual(reasoning, "R" * 3000)
        self.assertEqual(a["gambit.answer"], {"stringValue": "MOVE: e5"})
        self.assertEqual(stats["values_split"], 2)
        for key, value in a.items():
            if key.startswith("gambit.") and "stringValue" in value:
                self.assertLessEqual(len(value["stringValue"].encode()), 2048, key)

    def test_message_text_tolerates_bad_json(self):
        self.assertEqual(pl.message_text("not json", "reasoning"), "")
        self.assertEqual(pl.message_text('[{"parts":null},{"parts":[{"type":"text","content":"a"}]}]', "text"), "a")

    def test_resource_normalised(self):
        doc = move_trace("c" * 32)
        res = pl.prep_trace_doc(doc, RUN, RUN, 0, 2048, pl.Stats())[0]["resource"]
        a = pl.attr_map(res["attributes"])
        self.assertEqual(a["gambit.run"], RUN)
        self.assertEqual(a["gambit.run.recorded"], "real-2")
        self.assertEqual(a["gambit.batch"], "real-2")
        self.assertEqual(a["gambit.effort"], "medium")
        self.assertEqual(a["gambit.model"], "claude-haiku-5-5")
        self.assertEqual(a["service.instance.id"], RUN)
        self.assertEqual(a["service.name"], "chess-agent")
        keys = [x["key"] for x in res["attributes"]]
        self.assertEqual(len(keys), len(set(keys)))


class EvalLogs(unittest.TestCase):
    def index(self, *docs):
        idx = pl.TraceIndex()
        for d in docs:
            idx.add_doc(d)
        return idx

    def test_regenerated_record(self):
        tid = "d" * 32
        idx = self.index(move_trace(tid))
        recs = pl.regen_eval_logs(idx, Counter())
        self.assertEqual(len(recs), 1)
        res, rec = recs[0]
        a = pl.attr_map(rec["attributes"])
        self.assertEqual(rec["traceId"], tid)
        self.assertEqual(rec["spanId"], tid[:14] + "02")  # the invoke_agent span
        self.assertEqual(rec["timeUnixNano"], str(T0 + 8_500_000))  # chess.evaluate end
        self.assertEqual(a["gen_ai.evaluation.score.label"], "inaccuracy")
        self.assertEqual(a["gen_ai.evaluation.score.value"], 0.0421)
        self.assertEqual(a["gen_ai.evaluation.explanation"],
                         "Played e5; Stockfish's best was c5 at depth 14. "
                         "Centipawn loss 31, winning chances dropped by 0.042.")
        self.assertEqual(rec["body"]["stringValue"], a["gen_ai.evaluation.explanation"])
        self.assertEqual(a["gen_ai.response.id"], "resp-dddd")
        self.assertEqual(a["chess.ply"], 2)
        self.assertNotIn("chess.fallback", a)
        self.assertEqual(idx.first_ns, T0)
        self.assertEqual(idx.last_ns, T0 + 9_000_000)

    def test_fallback_move_has_flag_and_no_response_id(self):
        recs = pl.regen_eval_logs(self.index(move_trace("e" * 32, fallback=True)), Counter())
        a = pl.attr_map(recs[0][1]["attributes"])
        self.assertIs(a["chess.fallback"], True)
        self.assertNotIn("gen_ai.response.id", a)

    def test_incomplete_trace_skipped(self):
        doc = move_trace("f" * 32)
        spans = doc["resourceSpans"][0]["scopeSpans"][0]["spans"]
        spans[:] = [x for x in spans if x["name"] != "chess.evaluate"]
        skipped = Counter()
        self.assertEqual(pl.regen_eval_logs(self.index(doc), skipped), [])
        self.assertEqual(skipped["incomplete trace"], 1)

    def test_archived_logs_keep_evaluations_drop_details(self):
        line = json.dumps({"resourceLogs": [{"resource": {}, "scopeLogs": [{"logRecords": [
            {"traceId": "a" * 32, "eventName": pl.EVAL_EVENT, "timeUnixNano": "1"},
            {"traceId": "a" * 32, "eventName": pl.DETAILS_EVENT, "timeUnixNano": "2"},
            {"traceId": "a" * 32, "eventName": "gen_ai.client.inference.exception", "timeUnixNano": "3"},
            {"traceId": "z" * 32, "eventName": pl.EVAL_EVENT, "timeUnixNano": "4"}]}]}]})
        dropped = Counter()
        kept = pl.archived_eval_logs([line], {"a" * 32}, dropped)
        self.assertEqual([r["timeUnixNano"] for _, r in kept], ["1", "3"])
        self.assertEqual(sum(dropped.values()), 2)


class Metrics(unittest.TestCase):
    def test_compress_gaps(self):
        s15 = 15 * pl.NS
        times = [0, s15, 2 * s15, 2 * s15 + 9 * 3600 * pl.NS, 3 * s15 + 9 * 3600 * pl.NS]
        offs = pl.compress_gaps(times, 600 * pl.NS, s15)
        paced = [t + o for t, o in zip(times, offs)]
        self.assertEqual(paced, [0, s15, 2 * s15, 3 * s15, 4 * s15])

    def test_metric_doc_shift_and_instance(self):
        doc = {"resourceMetrics": [{"resource": {"attributes": [s("gambit.run", "real-3-opus")]},
                                    "scopeMetrics": [{"metrics": [
                                        {"name": "m", "sum": {"dataPoints": [
                                            {"startTimeUnixNano": "10", "timeUnixNano": "20",
                                             "exemplars": [{"timeUnixNano": "15", "traceId": "t"}]}]}},
                                        {"name": "h", "histogram": {"dataPoints": [{"timeUnixNano": "30"}]}}]}]}]}
        self.assertEqual(pl.export_time_ns(doc), 20)
        n = pl.prep_metric_doc(doc, "real-3-claude-opus-5-5-medium", "real-3-claude-opus-5-5-medium-20270101", 5)
        self.assertEqual(n, 2)
        p = doc["resourceMetrics"][0]["scopeMetrics"][0]["metrics"][0]["sum"]["dataPoints"][0]
        self.assertEqual((p["startTimeUnixNano"], p["timeUnixNano"], p["exemplars"][0]["timeUnixNano"]),
                         ("15", "25", "20"))
        self.assertEqual(p["exemplars"][0]["traceId"], "t")
        a = pl.attr_map(doc["resourceMetrics"][0]["resource"]["attributes"])
        self.assertEqual(a["service.instance.id"], "real-3-claude-opus-5-5-medium-20270101")
        self.assertEqual(a["gambit.run"], "real-3-claude-opus-5-5-medium")


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def http_error(code, body=b"nope"):
    return urllib.error.HTTPError("u", code, "x", {}, io.BytesIO(body))


ENV = {"GRAFANA_OTLP_ENDPOINT": "https://example.invalid/otlp/", "GRAFANA_INSTANCE_ID": "1",
       "GRAFANA_API_TOKEN": "test-token-not-real"}


class Sending(unittest.TestCase):
    def test_dry_run_needs_no_credentials_and_batches(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            snd = pl.Sender("traces", True, 1000, 0)
            for i in range(10):
                snd.add({"i": i, "pad": "x" * 300})
            r = snd.report()
        self.assertEqual(r["requests"], 4)
        self.assertLessEqual(r["max_request_bytes"], 1000 + 50)

    def test_missing_credentials_fail_clearly(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(SystemExit) as e:
                pl.Sender("logs", False, 1000, 0)
        self.assertIn("GRAFANA_API_TOKEN", str(e.exception))

    def test_retries_429_then_succeeds(self):
        calls = []

        def opener(req, timeout):
            calls.append(req)
            if len(calls) < 3:
                raise http_error(429)
            return FakeResponse(b"{}")

        with mock.patch.dict(os.environ, ENV):
            snd = pl.Sender("traces", False, 10_000, 0, opener=opener, sleep=lambda s: None)
            snd.add({"a": 1})
            r = snd.report()
        self.assertEqual((r["requests_ok"], r["retries"], snd.failed), (1, 2, False))
        self.assertEqual(calls[0].full_url, "https://example.invalid/otlp/v1/traces")
        self.assertTrue(calls[0].get_header("Authorization").startswith("Basic "))

    def test_400_not_retried_and_reported(self):
        calls = []

        def opener(req, timeout):
            calls.append(1)
            raise http_error(400, b"timestamp too old")

        with mock.patch.dict(os.environ, ENV):
            snd = pl.Sender("logs", False, 10_000, 0, opener=opener, sleep=lambda s: None)
            snd.add({"a": 1})
            r = snd.report()
        self.assertEqual(len(calls), 1)
        self.assertTrue(snd.failed)
        self.assertEqual(r["errors"], [{"http": 400, "body": "timestamp too old", "count": 1}])

    def test_auth_error_stops(self):
        with mock.patch.dict(os.environ, ENV):
            snd = pl.Sender("traces", False, 10_000, 0, opener=mock.Mock(side_effect=http_error(401)),
                            sleep=lambda s: None)
            snd.add({"a": 1})
            with self.assertRaises(SystemExit) as e:
                snd.report()
        self.assertNotIn("test-token-not-real", str(e.exception))

    def test_partial_success_counts_as_failure(self):
        with mock.patch.dict(os.environ, ENV):
            snd = pl.Sender("traces", False, 10_000, 0,
                            opener=lambda req, timeout: FakeResponse(b'{"partialSuccess":{"rejectedSpans":"2"}}'),
                            sleep=lambda s: None)
            snd.add({"a": 1})
            r = snd.report()
        self.assertTrue(snd.failed)
        self.assertIn("rejectedSpans", r["partial_success_examples"][0])


    def test_empty_partial_success_is_not_a_failure(self):
        # Grafana Cloud's OTLP gateway answers every accepted request like this.
        with mock.patch.dict(os.environ, ENV):
            snd = pl.Sender("traces", False, 10_000, 0,
                            opener=lambda req, timeout: FakeResponse(b'{"partialSuccess":{}}'),
                            sleep=lambda s: None)
            snd.add({"a": 1})
            r = snd.report()
        self.assertFalse(snd.failed)
        self.assertNotIn("partial_success_examples", r)

    def test_rejected(self):
        for body in ("", "{}", '{"partialSuccess":{}}', '{"partialSuccess":{"rejectedSpans":"0"}}',
                     '{"partialSuccess":{"rejectedLogRecords":0,"errorMessage":""}}'):
            self.assertFalse(pl.rejected(body), body)
        for body in ('{"partialSuccess":{"rejectedSpans":"2"}}', '{"partialSuccess":{"rejectedDataPoints":1}}',
                     '{"partialSuccess":{"errorMessage":"too old"}}', "not json", '{"other":1}'):
            self.assertTrue(pl.rejected(body), body)


class EndToEndDryRun(unittest.TestCase):
    """reload --dry-run on a tiny fake archive: counts, shift to now, no network."""

    def test_reload_dry_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / RUN
            folder.mkdir()
            lines = [json.dumps(move_trace(c * 32, ply=i * 2, t=T0 + i * 60 * pl.NS)) for i, c in enumerate("abc")]
            data = ("\n".join(lines) + "\n").encode()
            with tarfile.open(folder / f"{RUN}.tar.gz", "w:gz") as tar:
                info = tarfile.TarInfo("data/traces/traces.jsonl")
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
            args = pl.argparse.Namespace(archives=Path(tmp), dry_run=True, end_lag_s=300, batch_bytes=1_500_000,
                                         max_attr_bytes=2048, max_bytes_per_s=0, max_trace_bytes_per_s=0,
                                         runs=RUN)
            out = []
            with mock.patch.dict(os.environ, {}, clear=True), mock.patch("time.time", return_value=T0 / pl.NS + 86400):
                r = pl.reload_run(args, RUN, out.append)
            self.assertEqual((r["traces"], r["spans"], r["log_records"]), (3, 12, 3))
            self.assertEqual(r["log_source"], "regenerated from traces")
            last = T0 + 2 * 60 * pl.NS + 9_000_000
            self.assertEqual(r["shift_s"], round((T0 + 86100 * pl.NS - last) / pl.NS))
            self.assertFalse(r["failed"])
            with redirect_stdout(io.StringIO()) as buf, mock.patch.dict(os.environ, {}, clear=True):
                code = pl.main(["reload", "--archives", tmp, "--runs", RUN, "--dry-run"])
            self.assertEqual(code, 0)
            self.assertIn("DRY RUN, nothing sent: 1 runs, 3 traces, 12 spans, 3 evaluation log records",
                          buf.getvalue())
            with redirect_stdout(io.StringIO()) as buf, mock.patch.dict(os.environ, {}, clear=True):
                code = pl.main(["reload", "--archives", tmp, "--runs", RUN, "--dry-run", "--signals", "traces"])
            self.assertEqual(code, 0)
            r = json.loads(buf.getvalue().splitlines()[0])
            self.assertEqual((r["traces_send"]["requests"], r["logs_send"]), (1, {"kind": "logs", "skipped": True}))
            prev = Path(tmp) / "reload.log"
            prev.write_text("header\n" + json.dumps({"run": RUN, "shift_s": 1234}) + "\n")
            with redirect_stdout(io.StringIO()) as buf, mock.patch.dict(os.environ, {}, clear=True):
                code = pl.main(["reload", "--archives", tmp, "--runs", RUN, "--dry-run", "--signals", "traces",
                                "--shift-from", str(prev)])
            self.assertEqual((code, json.loads(buf.getvalue().splitlines()[0])["shift_s"]), (0, 1234))
            with redirect_stdout(io.StringIO()), mock.patch("sys.stderr", io.StringIO()), self.assertRaises(SystemExit):
                pl.main(["reload", "--archives", tmp, "--runs", RUN, "--dry-run", "--signals", "metrics"])


if __name__ == "__main__":
    unittest.main()
