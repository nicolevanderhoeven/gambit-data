"""Within-position sampling runner: the same chess position asked K times, one move decision per sample.

usage: runner.py <setting> <positions.jsonl> <out_dir> [--k 8] [--limit-positions N] [--workers 16] [--budget-usd 12]
       setting: haiku-medium (claude-haiku-5-5, Anthropic Messages API, effort medium)
                luna-medium  (gpt-6-luna, OpenAI Responses API, reasoning effort medium)

One decision is the OG agent's `Choose` (agent/agent.go), ported to Python:
- the same system prompt, user prompt (side, FEN, "Moves so far" from the source game) and the two tools
  (legal_moves, threats); at most 2 tool rounds per attempt, then the tools are withdrawn to force an answer;
- the move is read from the last "MOVE: <san>" line (else the last word), accepted as SAN or UCI; an illegal or
  unreadable move gets the OG retry message, up to 3 retries; after that a random legal move is played and flagged
  `fallback` (the analysis excludes those);
- both clients as in the OG harness: Anthropic adaptive thinking with summarized display and output_config.effort;
  OpenAI Responses with reasoning.effort and summary "auto", store false, encrypted reasoning passed back between
  tool rounds; provider-default temperature; one output cap (MAX_TOKENS) per call for both settings.
Differences from the OG harness, all on purpose: the calls stream, so the time to the first streamed event and to the
first answer-text token can be recorded; there is no OpenTelemetry export (the timings and token counts are written
directly); a transport error (429, 5xx, connection reset, or a stream silent for IDLE_READ_S) aborts the sample and puts it
back in the queue, so no kept sample carries a retry wait or a stall in its latency (errors.jsonl counts them).

Per sample it writes one line to <out_dir>/samples.jsonl (metrics, move, flags; no reasoning text) and one to
<out_dir>/raw.jsonl (the full exchange, including reasoning summaries; not committed). Resumable: samples already in
samples.jsonl are skipped. Spend is computed from the reported usage at list price and the run stops at the budget.
Keys come from the environment only (ANTHROPIC_API_KEY, OPENAI_API_KEY; see run.sh) and are never written.

Prompt text and tool definitions are copied from the Observability Gambit harness (Apache-2.0,
github.com/sonalgaud12/Observability-Gambit; fork pinned at github.com/nicolevanderhoeven/Observability-Gambit
commit cf43c5221f06ca1fe42f729cab0d64cab3f4e3bc, internal/agent/prompt.go and agent.go). See NOTICE.
"""
import argparse, json, os, random, re, sys, threading, time, traceback
from concurrent.futures import ThreadPoolExecutor
import chess
try:
    import httpx2 as httpx   # the transport of the current anthropic and openai SDKs
except ImportError:
    import httpx

MAX_TOKENS = 16384
MAX_RETRIES = 3
MAX_TOOL_ROUNDS = 2
CALL_TIMEOUT_S = 600   # not used for the stream: see TIMEOUT
IDLE_READ_S = 180      # a stream silent this long is a stall: the sample is queued again
REQUEUE_LIMIT = 6
TIMEOUT = httpx.Timeout(connect=30.0, read=IDLE_READ_S, write=60.0, pool=60.0)
PRICE = {  # USD per million tokens (list), input / output; reasoning bills as output
    'haiku-medium': (0.10, 0.50),
    'luna-medium': (0.10, 0.50),
}
SETTINGS = {
    'haiku-medium': {'provider': 'anthropic', 'model': 'claude-haiku-5-5', 'effort': 'medium'},
    'luna-medium': {'provider': 'openai', 'model': 'gpt-6-luna', 'effort': 'medium'},
}

# ---- from the OG harness, internal/agent/prompt.go (Apache-2.0) ----
SYSTEM_PROMPT = """You are a chess player. You will be shown the current position as a FEN string and the moves played so far.
Think briefly about threats against your pieces and your best candidate moves, then choose one legal move.
End your reply with exactly one line of the form:
MOVE: <move in standard algebraic notation, e.g. Nf3, exd5, O-O, e8=Q>"""
TOOLS = [
    {'name': 'legal_moves', 'description': 'List every legal move in the current position, in SAN.',
     'parameters': {'type': 'object', 'properties': {}}},
    {'name': 'threats', 'description': 'List the captures your opponent could make right now if it were their turn, i.e. which of your pieces are attacked.',
     'parameters': {'type': 'object', 'properties': {}}},
]
PIECE = {chess.PAWN: 'pawn', chess.KNIGHT: 'knight', chess.BISHOP: 'bishop', chess.ROOK: 'rook', chess.QUEEN: 'queen', chess.KING: 'king'}
MOVE_LINE = re.compile(r'(?i)move\s*[:=]\s*\**\s*([A-Za-z0-9=+#\-]+)')


def user_prompt(pos):
    return (f"You are playing {pos['side']}. It is your move.\n"
            f"FEN: {pos['fen']}\n"
            f"Moves so far: {pos['movetext']}\n"
            "You may call the legal_moves or threats tools before answering.\n")


def san_list(b):
    return ', '.join(b.san(m) for m in b.legal_moves)


def threats(b):
    """The opponent's captures, found by flipping the side to move (prompt.go threats)."""
    f = b.fen().split()
    f[1] = 'b' if f[1] == 'w' else 'w'; f[3] = '-'
    try:
        fl = chess.Board(' '.join(f))
    except ValueError:
        return 'unavailable'
    out, seen = [], set()
    for m in fl.legal_moves:
        victim = fl.piece_at(m.to_square)
        if victim is None or victim.piece_type == chess.KING:
            continue
        key = (m.from_square, m.to_square)
        if key in seen:
            continue
        seen.add(key)
        att = fl.piece_at(m.from_square)
        out.append(f'{PIECE[att.piece_type]} on {chess.square_name(m.from_square)} can take your {PIECE[victim.piece_type]} on {chess.square_name(m.to_square)}')
    return '\n'.join(out) if out else 'No captures available to your opponent.'


def run_tool(name, b):
    if name == 'legal_moves':
        return san_list(b)
    if name == 'threats':
        return threats(b)
    return f'error: unknown tool {name}'


def extract_move(s):
    all_ = MOVE_LINE.findall(s or '')
    if all_:
        return all_[-1]
    f = (s or '').split()
    return f[-1].strip('.,;:*`\'"') if f else ''


def parse_move(b, s):
    s = s.strip().strip('.,;:*`\'"!?')
    if not s:
        return None
    s = s.replace('0-0-0', 'O-O-O').replace('0-0', 'O-O')
    for t in (s, s.rstrip('+#')):
        try:
            return b.parse_san(t)
        except ValueError:
            pass
    try:
        m = chess.Move.from_uci(s.lower())
        if m in b.legal_moves:
            return m
    except ValueError:
        pass
    return None
# ---- end of the harness port ----


class Transient(Exception):
    """A transport-level failure: the sample is discarded and queued again."""


class AnthropicClient:
    def __init__(self, model, effort):
        import anthropic
        self.an = anthropic
        self.c = anthropic.Anthropic(max_retries=0, timeout=TIMEOUT)
        self.model, self.effort = model, effort
        self.tools = [{'name': t['name'], 'description': t['description'], 'input_schema': t['parameters']} for t in TOOLS]

    def start(self, pos):
        return [{'role': 'user', 'content': user_prompt(pos)}]

    def call(self, msgs, offer_tools):
        kw = dict(model=self.model, max_tokens=MAX_TOKENS, system=SYSTEM_PROMPT, messages=msgs,
                  thinking={'type': 'adaptive', 'display': 'summarized'}, output_config={'effort': self.effort})
        if offer_tools:
            kw['tools'] = self.tools
        t0 = time.monotonic(); t_first = t_text = None
        try:
            with self.c.messages.stream(**kw) as st:
                for ev in st:
                    if ev.type == 'content_block_delta':
                        now = time.monotonic()
                        if t_first is None:
                            t_first = now
                        if t_text is None and ev.delta.type == 'text_delta' and ev.delta.text.strip():
                            t_text = now
                msg = st.get_final_message()
        except (self.an.RateLimitError, self.an.InternalServerError, self.an.APIConnectionError, httpx.TransportError) as e:
            raise Transient(f'{type(e).__name__}: {e}')   # includes a read stall (APITimeoutError / ReadTimeout)
        except self.an.APIStatusError as e:
            if getattr(e, 'status_code', 0) in (429, 500, 502, 503, 504, 529) or 'overloaded' in str(e).lower():
                raise Transient(f'{type(e).__name__}: {e}')
            raise
        t1 = time.monotonic()
        u = msg.usage.model_dump()
        details = u.get('output_tokens_details') or {}
        text = ''.join(b.text for b in msg.content if b.type == 'text')
        thinking = '\n'.join(b.thinking for b in msg.content if b.type == 'thinking')
        calls = [(b.id, b.name) for b in msg.content if b.type == 'tool_use']
        inp = (u.get('input_tokens') or 0) + (u.get('cache_read_input_tokens') or 0) + (u.get('cache_creation_input_tokens') or 0)
        return {
            'id': msg.id, 'finish': msg.stop_reason, 'text': text, 'reasoning_text': thinking, 'tool_calls': calls,
            'input_tokens': inp, 'output_tokens': u.get('output_tokens') or 0,
            'reasoning_tokens': details.get('thinking_tokens') if details.get('thinking_tokens') is not None else None,
            'latency_s': t1 - t0, 't_start': t0, 't_first': t_first, 't_text': t_text,
            'length_cut': msg.stop_reason == 'max_tokens', 'usage_raw': u,
            '_assistant': {'role': 'assistant', 'content': [b.model_dump(exclude_none=True) for b in msg.content]},
        }

    def tool_results(self, call, results):
        return [call['_assistant'], {'role': 'user', 'content': [{'type': 'tool_result', 'tool_use_id': i, 'content': r} for (i, _), r in zip(call['tool_calls'], results)]}]

    def retry_msgs(self, call, candidate, b):
        return [call['_assistant'], {'role': 'user', 'content': f'"{candidate}" is illegal or unreadable in this position. Legal moves: {san_list(b)}\nReply again, ending with a line `MOVE: <SAN>`.'}]


class OpenAIClient:
    def __init__(self, model, effort):
        import openai
        self.oa = openai
        self.c = openai.OpenAI(max_retries=0, timeout=TIMEOUT)
        self.model, self.effort = model, effort
        self.tools = [{'type': 'function', 'name': t['name'], 'description': t['description'], 'parameters': t['parameters'], 'strict': False} for t in TOOLS]

    def start(self, pos):
        return [{'role': 'user', 'content': user_prompt(pos)}]

    def call(self, msgs, offer_tools):
        kw = dict(model=self.model, instructions=SYSTEM_PROMPT, input=msgs, max_output_tokens=MAX_TOKENS,
                  reasoning={'effort': self.effort, 'summary': 'auto'}, store=False, include=['reasoning.encrypted_content'])
        if offer_tools:
            kw['tools'] = self.tools
        t0 = time.monotonic(); t_first = t_text = None
        try:
            with self.c.responses.stream(**kw) as st:
                for ev in st:
                    if ev.type.endswith('.delta'):
                        now = time.monotonic()
                        if t_first is None:
                            t_first = now
                        if t_text is None and ev.type == 'response.output_text.delta' and ev.delta.strip():
                            t_text = now
                r = st.get_final_response()
        except (self.oa.RateLimitError, self.oa.InternalServerError, self.oa.APIConnectionError, httpx.TransportError) as e:
            raise Transient(f'{type(e).__name__}: {e}')   # includes a read stall (APITimeoutError / ReadTimeout)
        except self.oa.APIStatusError as e:
            if getattr(e, 'status_code', 0) in (429, 500, 502, 503, 504):
                raise Transient(f'{type(e).__name__}: {e}')
            raise
        t1 = time.monotonic()
        if r.status not in ('completed', 'incomplete'):
            raise Transient(f'response status {r.status}')
        u = r.usage.model_dump()
        text, summ, calls, items = [], [], [], []
        for it in r.output:
            d = it.model_dump(exclude_none=True)
            if it.type == 'reasoning':
                summ += [s.text for s in (it.summary or [])]
                items.append({k: d[k] for k in ('type', 'id', 'summary', 'encrypted_content') if k in d})
            elif it.type == 'message':
                text += [c.text for c in it.content if c.type == 'output_text']
                items.append({'type': 'message', 'role': 'assistant', 'content': [{'type': 'output_text', 'text': c.text} for c in it.content if c.type == 'output_text']})
            elif it.type == 'function_call':
                calls.append((it.call_id, it.name))
                items.append({'type': 'function_call', 'call_id': it.call_id, 'name': it.name, 'arguments': it.arguments})
        inc = r.incomplete_details.reason if r.incomplete_details else None
        return {
            'id': r.id, 'finish': 'length' if inc == 'max_output_tokens' else (inc or r.status), 'text': ''.join(text),
            'reasoning_text': '\n'.join(summ), 'tool_calls': calls,
            'input_tokens': u.get('input_tokens') or 0, 'output_tokens': u.get('output_tokens') or 0,
            'reasoning_tokens': (u.get('output_tokens_details') or {}).get('reasoning_tokens'),
            'latency_s': t1 - t0, 't_start': t0, 't_first': t_first, 't_text': t_text,
            'length_cut': inc == 'max_output_tokens', 'usage_raw': u, '_items': items,
        }

    def tool_results(self, call, results):
        return call['_items'] + [{'type': 'function_call_output', 'call_id': i, 'output': r} for (i, _), r in zip(call['tool_calls'], results)]

    def retry_msgs(self, call, candidate, b):
        return call['_items'] + [{'role': 'user', 'content': f'"{candidate}" is illegal or unreadable in this position. Legal moves: {san_list(b)}\nReply again, ending with a line `MOVE: <SAN>`.'}]


def decide(client, pos, rng):
    """One move decision, as OG agent.Choose. Raises Transient on a transport failure."""
    b = chess.Board(pos['fen'])
    msgs = client.start(pos)
    calls = []; illegal = 0; tool_calls = 0; t0 = time.monotonic(); move = None; timed_out = False; api_errors = []
    for attempt in range(MAX_RETRIES + 1):
        try:
            for rnd in range(10):
                call = client.call(msgs, offer_tools=rnd < MAX_TOOL_ROUNDS)
                call['attempt'], call['round'] = attempt, rnd
                calls.append(call)
                if not call['tool_calls']:
                    break
                tool_calls += len(call['tool_calls'])
                msgs = msgs + client.tool_results(call, [run_tool(n, b) for _, n in call['tool_calls']])
        except Transient:
            raise
        except Exception as e:  # a non-transient API error (e.g. a 400): counts as a failed attempt, as in OG
            api_errors.append(f'{type(e).__name__}: {str(e)[:300]}')
            timed_out = timed_out or 'Timeout' in type(e).__name__
            continue
        candidate = extract_move(call['text'])
        mv = parse_move(b, candidate)
        if mv is not None:
            move = mv; break
        illegal += 1
        msgs = msgs + client.retry_msgs(call, candidate, b)
    t1 = time.monotonic()
    fallback = move is None
    if fallback:
        move = rng.choice(list(b.legal_moves))
    first = calls[0] if calls else {}
    last = calls[-1] if calls else {}
    ms = lambda t: round((t - t0) * 1000, 1) if t is not None else None
    rt = [c['reasoning_tokens'] for c in calls]
    return {
        'uci': move.uci(), 'san': b.san(move), 'fallback': fallback, 'illegal_attempts': illegal, 'timed_out': timed_out,
        'llm_errors': len(api_errors), 'api_errors': api_errors,
        'chat_calls': len(calls), 'tool_calls': tool_calls,
        'latency_ms': round((t1 - t0) * 1000, 1),
        # from the start of the decision: first streamed delta of any kind (thinking included) of the first call, and
        # the first answer-text delta of the call that gave the final answer (all thinking and tool rounds before it)
        'ttfe_ms': ms(first.get('t_first')), 'ttft_answer_ms': ms(last.get('t_text')),
        'first_call_latency_ms': round(first['latency_s'] * 1000, 1) if first else None,
        'input_tokens': sum(c['input_tokens'] for c in calls), 'output_tokens': sum(c['output_tokens'] for c in calls),
        'reasoning_tokens': None if any(r is None for r in rt) or not rt else sum(rt),
        'finish_length': any(c['length_cut'] for c in calls),
        'finish_reason': calls[-1]['finish'] if calls else None,
        'answer_chars': len(calls[-1]['text']) if calls else 0,
    }, calls


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('setting', choices=sorted(SETTINGS)); ap.add_argument('positions'); ap.add_argument('out_dir')
    ap.add_argument('--k', type=int, default=8); ap.add_argument('--limit-positions', type=int, default=0)
    ap.add_argument('--workers', type=int, default=16); ap.add_argument('--budget-usd', type=float, default=12.0)
    ap.add_argument('--seed', type=int, default=20261212); ap.add_argument('--tag', default='main')
    a = ap.parse_args()
    cfg = SETTINGS[a.setting]
    client = AnthropicClient(cfg['model'], cfg['effort']) if cfg['provider'] == 'anthropic' else OpenAIClient(cfg['model'], cfg['effort'])
    pin, pout = PRICE[a.setting]
    pos = [json.loads(l) for l in open(a.positions)]
    if a.limit_positions:
        pos = pos[:a.limit_positions]
    os.makedirs(a.out_dir, exist_ok=True)
    sp, rp, ep = (os.path.join(a.out_dir, f) for f in ('samples.jsonl', 'raw.jsonl', 'errors.jsonl'))
    done, spent = set(), 0.0
    if os.path.exists(sp):
        for l in open(sp):
            r = json.loads(l); done.add((r['position_id'], r['sample'])); spent += r['cost_usd']
    if os.path.exists(ep):
        for l in open(ep):
            spent += json.loads(l).get('cost_usd', 0.0)
    tasks = [(p, k) for p in pos for k in range(a.k) if (p['position_id'], k) not in done]
    random.Random(a.seed).shuffle(tasks)   # spread each position's samples over the run
    print(f'{a.setting}: {len(pos)} positions x {a.k} = {len(pos) * a.k}; {len(done)} done; {len(tasks)} to do; spent so far ${spent:.4f}; budget ${a.budget_usd}', flush=True)
    lock = threading.Lock(); state = {'spent': spent, 'n': 0, 'stop': False, 'requeued': 0}
    fs, fr, fe = open(sp, 'a'), open(rp, 'a'), open(ep, 'a')
    t_start = time.time()

    def work(task):
        p, k = task
        for tries in range(REQUEUE_LIMIT):
            if state['stop']:
                return
            rng = random.Random(f"{a.seed}-{a.setting}-{p['position_id']}-{k}")
            started = time.time()
            try:
                rec, calls = decide(client, p, rng)
            except Transient as e:
                with lock:
                    state['requeued'] += 1
                    fe.write(json.dumps({'position_id': p['position_id'], 'sample': k, 'try': tries, 'error': str(e)[:500], 'at': time.time(), 'cost_usd': 0.0}) + '\n'); fe.flush()
                time.sleep(min(60, 5 * 2 ** tries) * (0.5 + random.random()))
                continue
            except Exception as e:
                with lock:
                    fe.write(json.dumps({'position_id': p['position_id'], 'sample': k, 'try': tries, 'error': 'FATAL ' + traceback.format_exc()[-800:], 'at': time.time(), 'cost_usd': 0.0}) + '\n'); fe.flush()
                return
            cost = (rec['input_tokens'] * pin + rec['output_tokens'] * pout) / 1e6
            out = {'setting': a.setting, 'model': cfg['model'], 'effort': cfg['effort'], 'max_tokens': MAX_TOKENS, 'tag': a.tag,
                   'position_id': p['position_id'], 'sample': k, 'started_at': round(started, 3), **{x: y for x, y in rec.items() if x != 'api_errors'},
                   'cost_usd': round(cost, 7)}
            raw = {'position_id': p['position_id'], 'sample': k, 'setting': a.setting, 'api_errors': rec['api_errors'],
                   'calls': [{x: y for x, y in c.items() if not x.startswith('_')} for c in calls]}
            with lock:
                fs.write(json.dumps(out) + '\n'); fs.flush()
                fr.write(json.dumps(raw) + '\n'); fr.flush()
                state['spent'] += cost; state['n'] += 1
                if state['spent'] >= a.budget_usd and not state['stop']:
                    state['stop'] = True
                    print(f'BUDGET REACHED: ${state["spent"]:.4f} >= ${a.budget_usd}; stopping', flush=True)
                if state['n'] % 100 == 0:
                    el = time.time() - t_start
                    print(f'{a.setting}: {state["n"]}/{len(tasks)} in {el / 60:.1f} min, spent ${state["spent"]:.4f}, requeued {state["requeued"]}', flush=True)
            return
        with lock:
            fe.write(json.dumps({'position_id': p['position_id'], 'sample': k, 'error': 'GAVE UP after requeues', 'at': time.time(), 'cost_usd': 0.0}) + '\n'); fe.flush()

    with ThreadPoolExecutor(a.workers) as ex:
        list(ex.map(work, tasks))
    for f in (fs, fr, fe):
        f.close()
    print(f'{a.setting}: finished {state["n"]} samples in {(time.time() - t_start) / 60:.1f} min; spent ${state["spent"]:.4f}; requeued {state["requeued"]}; stopped_by_budget={state["stop"]}', flush=True)
    sys.exit(3 if state['stop'] else 0)


if __name__ == '__main__':
    main()
