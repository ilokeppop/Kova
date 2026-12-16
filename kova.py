#!/usr/bin/env python3
"""
Kova - a tiny programming language, built from scratch.
Made By Nibir Baruah

Run:   python kova.py program.kova      run a file
       python kova.py --check file      only list problems, don't run
       python kova.py --repl            interactive mode
       python kova.py --version | --help | --about
       python kova.py                   run the built-in demo

Features: variables, constants, math (+ - * / // % ^), text, f-text
interpolation, lists, dictionaries with dot access, if/elif/else, while,
for, repeat, break/continue, functions, first-class functions and
lambdas (fn(x) -> x * 2), map/filter/reduce, try/catch/throw, import,
file reading/writing, 80+ built-ins, and friendly errors with
"did you mean?" hints plus a "Problems" list that reports ALL syntax
mistakes at once.

Bots: build Discord and Telegram bots with no extra packages
(on bot "!ping" as m ... end, then bot_run(bot)). See README.md.
"""
import re, sys, math, random, os, time, difflib, json, threading, queue, socket, ssl
import base64, hashlib, struct, datetime
import html as html_lib
import urllib.request, urllib.error, urllib.parse

VERSION = "1.3.0"
AUTHOR = "Nibir Baruah"
WATERMARK = "Made By Nibir Baruah"
SOURCES = {}  # source lines of imported files, used in error reports

# ---------------------------------------------------------------- signals / errors
class KovaError(Exception):
    def __init__(self, line, msg, kind="Runtime"):
        super().__init__(msg)
        self.line, self.msg, self.kind = line, msg, kind
        self.file = None   # None = the main program
        self.open = False  # True = "block not finished yet" (used by the REPL)

class ReturnSignal(Exception):
    def __init__(self, value): self.value = value
class BreakSignal(Exception): pass
class ContinueSignal(Exception): pass

# ---------------------------------------------------------------- lexer
KEYWORDS = {"let", "print", "input", "if", "then", "elif", "else", "end",
            "while", "do", "for", "in", "break", "continue", "func", "return",
            "try", "catch", "throw", "import", "const", "repeat", "fn", "on", "every", "and", "or", "not"}
TOKEN = re.compile(
    r"(\d+\.?\d*)|(f\"[^\"]*\")|(\"[^\"]*\"|'[^']*')|([A-Za-z_]\w*)|"
    r"(==|!=|<=|>=|->|//|\+=|-=|\*=|/=|[-+*/%^()<>=,.\[\]{}:])")
ASSIGN_OPS = ("=", "+=", "-=", "*=", "/=")
CMP_OPS = ("==", "!=", "<", ">", "<=", ">=")

def strip_comment(text):
    quote = None
    for i, ch in enumerate(text):
        if quote:
            if ch == quote: quote = None
        elif ch in "\"'": quote = ch
        elif ch == '#': return text[:i]
    return text

def tokenize(text, ln):
    text = strip_comment(text).rstrip()
    toks, pos = [], 0
    while pos < len(text):
        if text[pos].isspace(): pos += 1; continue
        m = TOKEN.match(text, pos)
        if not m:
            if text[pos] in "\"'":
                raise KovaError(ln, "Text is missing its closing quote", "Syntax")
            raise KovaError(ln, f"Unexpected character '{text[pos]}'", "Syntax")
        num, fstr, string, ident, op = m.groups()
        if num is not None: toks.append(("num", float(num) if "." in num else int(num)))
        elif string is not None:
            toks.append(("str", string[1:-1].replace("\\n", "\n").replace("\\t", "\t")))
        elif fstr is not None: toks.append(("fstr", fstr[2:-1]))
        elif ident is not None: toks.append(("id", ident))
        else: toks.append(("op", op))
        pos = m.end()
    return toks

# ---------------------------------------------------------------- parser
class ExprParser:
    def __init__(s, toks, ln): s.t, s.ln, s.i = toks, ln, 0
    def peek(s): return s.t[s.i] if s.i < len(s.t) else (None, None)
    def next(s): tok = s.peek(); s.i += 1; return tok
    def at(s, kind, val=None):
        k, v = s.peek(); return k == kind and (val is None or v == val)
    def done(s): return s.i >= len(s.t)
    def eat(s, kind, val=None, what=None):
        if s.at(kind, val): return s.next()
        k, v = s.peek()
        got = "end of line" if k is None else f"'{v}'"
        raise KovaError(s.ln, f"Expected {what or val or kind} but found {got}", "Syntax")

    def expr(s): return s.or_()
    def or_(s):
        l = s.and_()
        while s.at("id", "or"): s.next(); l = ("bin", s.ln, "or", l, s.and_())
        return l
    def and_(s):
        l = s.not_()
        while s.at("id", "and"): s.next(); l = ("bin", s.ln, "and", l, s.not_())
        return l
    def not_(s):
        if s.at("id", "not"): s.next(); return ("un", s.ln, "not", s.not_())
        return s.cmp()
    def cmp(s):
        l = s.add()
        while (s.peek()[0] == "op" and s.peek()[1] in CMP_OPS) or s.at("id", "in"):
            op = s.next()[1]; l = ("bin", s.ln, op, l, s.add())
        return l
    def add(s):
        l = s.mul()
        while s.peek()[0] == "op" and s.peek()[1] in ("+", "-"):
            op = s.next()[1]; l = ("bin", s.ln, op, l, s.mul())
        return l
    def mul(s):
        l = s.unary()
        while s.peek()[0] == "op" and s.peek()[1] in ("*", "/", "//", "%"):
            op = s.next()[1]; l = ("bin", s.ln, op, l, s.unary())
        return l
    def unary(s):
        if s.at("op", "-"): s.next(); return ("un", s.ln, "-", s.unary())
        return s.power()
    def power(s):
        base = s.postfix()
        if s.at("op", "^"):
            s.next(); return ("bin", s.ln, "^", base, s.unary())
        return base
    def postfix(s):
        node = s.atom()
        while True:
            if s.at("op", "["):
                s.next(); idx = s.expr(); s.eat("op", "]", "']'")
                node = ("index", s.ln, node, idx)
            elif s.at("op", "."):
                s.next(); name = s.eat("id", what="a name after '.'")[1]
                node = ("index", s.ln, node, ("lit", s.ln, name))
            elif s.at("op", "(") and node[0] in ("index", "call", "callv"):
                s.next(); args = []
                if not s.at("op", ")"):
                    args.append(s.expr())
                    while s.at("op", ","):
                        s.next()
                        if s.at("op", ")"): break
                        args.append(s.expr())
                s.eat("op", ")", "')'")
                node = ("callv", s.ln, node, args)
            else:
                return node
    def fstring(s, text):
        text = text.replace("\\n", "\n").replace("\\t", "\t")
        parts, pos = [], 0
        for m in re.finditer(r"\{([^{}]*)\}", text):
            if m.start() > pos: parts.append(text[pos:m.start()])
            inner = m.group(1).strip()
            if not inner: raise KovaError(s.ln, "Empty { } inside f-text", "Syntax")
            ep = ExprParser(tokenize(inner, s.ln), s.ln)
            node = ep.expr()
            if not ep.done():
                raise KovaError(s.ln, f"Unexpected '{ep.peek()[1]}' inside {{{inner}}} in f-text", "Syntax")
            parts.append(node); pos = m.end()
        if pos < len(text): parts.append(text[pos:])
        return ("fstr", s.ln, parts)
    def atom(s):
        k, v = s.peek()
        if k in ("num", "str"): s.next(); return ("lit", s.ln, v)
        if k == "fstr": s.next(); return s.fstring(v)
        if k == "op" and v == "(":
            s.next(); e = s.expr(); s.eat("op", ")", "')'"); return e
        if k == "op" and v == "[":
            s.next(); items = []
            if not s.at("op", "]"):
                items.append(s.expr())
                while s.at("op", ","):
                    s.next()
                    if s.at("op", "]"): break
                    items.append(s.expr())
            s.eat("op", "]", "']'")
            return ("list", s.ln, items)
        if k == "op" and v == "{":
            s.next(); pairs = []
            if not s.at("op", "}"):
                while True:
                    key = s.expr(); s.eat("op", ":", "':'")
                    pairs.append((key, s.expr()))
                    if s.at("op", ","):
                        s.next()
                        if s.at("op", "}"): break
                        continue
                    break
            s.eat("op", "}", "'}'")
            return ("dict", s.ln, pairs)
        if k == "id":
            if v in ("true", "false"): s.next(); return ("lit", s.ln, v == "true")
            if v == "null": s.next(); return ("lit", s.ln, None)
            if v == "fn":
                s.next(); s.eat("op", "(", "'('"); params = []
                if not s.at("op", ")"):
                    params.append(s.eat("id", what="a parameter name")[1])
                    while s.at("op", ","): s.next(); params.append(s.eat("id", what="a parameter name")[1])
                s.eat("op", ")", "')'"); s.eat("op", "->", "'->'")
                return ("lambda", s.ln, params, s.expr())
            if v in KEYWORDS:
                raise KovaError(s.ln, f"'{v}' is a keyword and can't be used as a value", "Syntax")
            s.next()
            if s.at("op", "("):
                s.next(); args = []
                if not s.at("op", ")"):
                    args.append(s.expr())
                    while s.at("op", ","):
                        s.next()
                        if s.at("op", ")"): break
                        args.append(s.expr())
                s.eat("op", ")", "')'")
                return ("call", s.ln, v, args)
            return ("var", s.ln, v)
        got = "end of line" if k is None else f"'{v}'"
        raise KovaError(s.ln, f"Expected a value but found {got}", "Syntax")

class Parser:
    def __init__(s, source):
        s.problems, s.lines = [], []
        s.loops = 0; s.in_func = 0
        acc, depth, first = [], 0, 0   # brackets may span several lines
        for n, text in enumerate(source.split("\n"), 1):
            try: toks = tokenize(text, n)
            except KovaError as e: s.problems.append(e); continue
            if not toks and not acc: continue
            if not acc: first = n
            acc += toks
            for kind, v in toks:
                if kind == "op" and v in ("(", "[", "{"): depth += 1
                elif kind == "op" and v in (")", "]", "}"): depth = max(0, depth - 1)
            if depth == 0: s.lines.append((first, acc)); acc = []
        if acc:
            err = KovaError(first, "This bracket is never closed - add the matching ) ] or }", "Syntax")
            err.open = True
            s.problems.append(err)
        s.i = 0

    def parse(s): return s.block(())

    def block(s, stops, opener=None):
        stmts = []
        while s.i < len(s.lines):
            ln, toks = s.lines[s.i]
            if toks[0][0] == "id" and toks[0][1] in stops: return stmts
            start = s.i
            try: stmts.append(s.statement())
            except KovaError as e:
                s.problems.append(e)
                if s.i == start: s.i += 1
        if stops:
            err = KovaError(opener[1], f"'{opener[0]}' block is never closed (missing 'end')", "Syntax")
            err.open = True
            s.problems.append(err)
        return stmts

    def finish(s, p):
        if not p.done():
            raise KovaError(p.ln, f"Unexpected '{p.peek()[1]}' - didn't expect anything after this", "Syntax")

    def name(s, p, what="a variable name"):
        n = p.eat("id", what=what)[1]
        if n in KEYWORDS or n in ("true", "false", "null"):
            raise KovaError(p.ln, f"'{n}' is reserved, pick another name", "Syntax")
        return n

    def loop_body(s, ln, word):
        s.loops += 1
        try: body = s.block(("end",), (word, ln))
        finally: s.loops -= 1
        s.i += 1
        return body

    def statement(s):
        ln, toks = s.lines[s.i]
        p = ExprParser(toks, ln)
        k, word = toks[0]
        if k == "id" and word == "let":
            s.i += 1; p.next()
            name = s.name(p); p.eat("op", "=", "'='")
            e = p.expr(); s.finish(p); return ("let", ln, name, e)
        if k == "id" and word == "print":
            s.i += 1; p.next()
            if p.done(): return ("print", ln, [])
            args = [p.expr()]
            while p.at("op", ","): p.next(); args.append(p.expr())
            s.finish(p); return ("print", ln, args)
        if k == "id" and word == "input":
            s.i += 1; p.next(); name = s.name(p)
            prompt = ("lit", ln, "") if p.done() else p.expr()
            s.finish(p); return ("input", ln, name, prompt)
        if k == "id" and word == "throw":
            s.i += 1; p.next(); e = p.expr(); s.finish(p); return ("throw", ln, e)
        if k == "id" and word in ("break", "continue"):
            s.i += 1; p.next(); s.finish(p)
            if s.loops == 0:
                raise KovaError(ln, f"'{word}' can only be used inside a loop", "Syntax")
            return (word, ln)
        if k == "id" and word == "return":
            s.i += 1; p.next()
            if not s.in_func:
                raise KovaError(ln, "'return' can only be used inside a function", "Syntax")
            e = None if p.done() else p.expr()
            s.finish(p); return ("return", ln, e)
        if k == "id" and word == "on":
            s.i += 1; p.next()
            botx = p.expr(); ev = p.expr()
            p.eat("id", "as", "'as'"); param = s.name(p, "a name for the message"); s.finish(p)
            saved = (s.loops, s.in_func); s.loops, s.in_func = 0, 1
            try: body = s.block(("end",), ("on", ln))
            finally: s.loops, s.in_func = saved
            s.i += 1
            return ("on", ln, botx, ev, param, body)
        if k == "id" and word == "every":
            s.i += 1; p.next(); botx = p.expr(); secs = p.expr(); s.finish(p)
            saved = (s.loops, s.in_func); s.loops, s.in_func = 0, 1
            try: body = s.block(("end",), ("every", ln))
            finally: s.loops, s.in_func = saved
            s.i += 1
            return ("every", ln, botx, secs, body)
        if k == "id" and word == "const":
            s.i += 1; p.next()
            name = s.name(p); p.eat("op", "=", "'='")
            e = p.expr(); s.finish(p); return ("const", ln, name, e)
        if k == "id" and word == "repeat":
            s.i += 1; p.next(); count = p.expr(); p.eat("id", "do", "'do'"); s.finish(p)
            return ("repeat", ln, count, s.loop_body(ln, "repeat"))
        if k == "id" and word == "import":
            s.i += 1; p.next(); e = p.expr(); s.finish(p)
            return ("import", ln, e)
        if k == "id" and word == "if": return s.if_stmt()
        if k == "id" and word == "while":
            s.i += 1; p.next(); cond = p.expr(); p.eat("id", "do", "'do'"); s.finish(p)
            return ("while", ln, cond, s.loop_body(ln, "while"))
        if k == "id" and word == "for":
            s.i += 1; p.next(); name = s.name(p)
            p.eat("id", "in", "'in'"); it = p.expr(); p.eat("id", "do", "'do'"); s.finish(p)
            return ("for", ln, name, it, s.loop_body(ln, "for"))
        if k == "id" and word == "try":
            s.i += 1; p.next(); s.finish(p)
            body = s.block(("catch",), ("try", ln))
            if s.i >= len(s.lines): return ("try", ln, body, "e", [])
            cl, ct = s.lines[s.i]; cp = ExprParser(ct, cl); cp.next()
            s.i += 1
            name = s.name(cp, "a name for the error"); s.finish(cp)
            cbody = s.block(("end",), ("catch", cl)); s.i += 1
            return ("try", ln, body, name, cbody)
        if k == "id" and word == "func":
            s.i += 1; p.next()
            name = s.name(p, "a function name")
            p.eat("op", "(", "'('"); params = []
            if not p.at("op", ")"):
                params.append(s.name(p, "a parameter name"))
                while p.at("op", ","): p.next(); params.append(s.name(p, "a parameter name"))
            p.eat("op", ")", "')'"); s.finish(p)
            saved = (s.loops, s.in_func); s.loops, s.in_func = 0, 1
            try: body = s.block(("end",), ("func", ln))
            finally: s.loops, s.in_func = saved
            s.i += 1
            return ("func", ln, name, params, body)
        if k == "id" and word in ("end", "else", "elif", "then", "do", "catch"):
            s.i += 1
            raise KovaError(ln, f"Unexpected '{word}' - there is no open block for it", "Syntax")
        if k == "id" and word not in KEYWORDS:
            s.i += 1
            e = p.expr()
            if p.peek()[0] == "op" and p.peek()[1] in ASSIGN_OPS:
                op = p.next()[1]
                if e[0] not in ("var", "index"):
                    raise KovaError(ln, "You can only assign to a variable or a list item", "Syntax")
                rhs = p.expr(); s.finish(p)
                return ("assign", ln, e, op, rhs)
            s.finish(p)
            if e[0] not in ("call", "callv"):
                raise KovaError(ln, "This line does nothing - did you mean 'let', '=' or 'print'?", "Syntax")
            return ("expr", ln, e)
        s.i += 1
        raise KovaError(ln, f"Unknown statement starting with '{word}'", "Syntax")

    def if_stmt(s):
        ln, toks = s.lines[s.i]
        p = ExprParser(toks, ln); p.next()
        cond = p.expr(); p.eat("id", "then", "'then'")
        if not p.done():  # one-line form:  if x > 1 then print "hi" end
            rest = toks[p.i:]
            if rest[-1] != ("id", "end"):
                raise KovaError(ln, "A one-line 'if' must finish with 'end'", "Syntax")
            if len(rest) == 1:
                raise KovaError(ln, "Nothing to do between 'then' and 'end'", "Syntax")
            s.lines[s.i] = (ln, rest[:-1])
            return ("if", ln, cond, [s.statement()], [])
        s.i += 1
        body = s.block(("elif", "else", "end"), ("if", ln))
        other = []
        if s.i < len(s.lines):
            w = s.lines[s.i][1][0][1]
            if w == "elif":
                return ("if", ln, cond, body, [s.if_stmt()])
            if w == "else":
                s.i += 1
                other = s.block(("end",), ("else", s.lines[s.i - 1][0]))
            s.i += 1  # skip end
        return ("if", ln, cond, body, other)

# ---------------------------------------------------------------- interpreter
class Env:
    def __init__(s, parent=None): s.vars, s.parent, s.consts = {}, parent, set()
    def find(s, name):
        e = s
        while e:
            if name in e.vars: return e
            e = e.parent
        return None

def show(v, top=True):
    if v is None: return "null"
    if isinstance(v, KovaFunc): return f"<function {v.name}>"
    if isinstance(v, Bot): return f"<{v.kind} bot>"
    if isinstance(v, bool): return "true" if v else "false"
    if isinstance(v, float) and math.isfinite(v) and v == int(v): return str(int(v))
    if isinstance(v, list): return "[" + ", ".join(show(x, False) for x in v) + "]"
    if isinstance(v, dict):
        return "{" + ", ".join(show(k, False) + ": " + show(x, False) for k, x in v.items()) + "}"
    if isinstance(v, str) and not top: return '"' + v + '"'
    return str(v)

def is_num(v): return isinstance(v, (int, float)) and not isinstance(v, bool)

# ---------------------------------------------------------------- networking + bots
def http_request(method, url, headers=None, body=None, timeout=30):
    """Small HTTP client used by http_get/http_post and by the bots."""
    if not isinstance(url, str) or not url.startswith(("http://", "https://")):
        raise ValueError("the URL must start with http:// or https://")
    headers = dict(headers or {})
    data = None
    if body is not None:
        if isinstance(body, (dict, list)):
            data = json.dumps(body, default=show, ensure_ascii=False).encode("utf-8")
            headers.setdefault("Content-Type", "application/json")
        else:
            data = show(body).encode("utf-8")
    headers.setdefault("User-Agent", f"Kova/{VERSION}")
    req = urllib.request.Request(url, data=data, method=method.upper(),
                                 headers={str(k): str(v) for k, v in headers.items()})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status, raw, hdrs = resp.status, resp.read(10_000_000), dict(resp.headers)
    except urllib.error.HTTPError as e:
        status, raw, hdrs = e.code, e.read(10_000_000), dict(e.headers)
    except (OSError, ssl.SSLError) as e:   # URLError, timeouts, refused connections...
        raise ValueError(f"network problem: {getattr(e, 'reason', e)}")
    text = raw.decode("utf-8", errors="replace")
    try: parsed = json.loads(text)
    except ValueError: parsed = None
    return {"status": status, "ok": 200 <= status < 300, "body": text, "json": parsed,
            "headers": {k.lower(): v for k, v in hdrs.items()}}

def split_text(text, limit):
    """Split long messages the way chat apps need (Discord 2000, Telegram 4096)."""
    text = show(text)
    if not text.strip(): return ["(empty message)"]
    chunks = []
    while len(text) > limit:
        cut = text.rfind("\n", 0, limit)
        if cut < limit // 2: cut = text.rfind(" ", 0, limit)
        if cut < limit // 2: cut = limit
        chunks.append(text[:cut]); text = text[cut:].lstrip("\n ")
    chunks.append(text)
    return chunks

CMD_RE = re.compile(r"^[!/]([A-Za-z0-9_]+)(?:@\w+)?(?:\s+(.*))?$", re.S)
def parse_command(text):
    m = CMD_RE.match(text.strip())
    if not m: return None, [], ""
    rest = (m.group(2) or "").strip()
    return m.group(1).lower(), rest.split(), rest

def embed_parts(emb):
    if isinstance(emb, str): emb = {"description": emb}
    if not isinstance(emb, dict):
        raise ValueError('an embed must be a dictionary like {"title": "Hi", "description": "text"}')
    color = emb.get("color")
    if isinstance(color, str): color = int(color.lstrip("#"), 16)
    fields = []
    for f in emb.get("fields") or []:
        if isinstance(f, dict):
            fields.append((show(f.get("name", "")), show(f.get("value", "")), bool(f.get("inline", True))))
        else:
            fields.append((show(f[0]), show(f[1]), True))
    g = lambda k: (show(emb[k]) if emb.get(k) is not None else None)
    return {"title": g("title"), "description": g("description"), "color": color, "fields": fields,
            "footer": g("footer"), "image": g("image"), "url": g("url")}

# ---- a tiny WebSocket client (needed for the Discord gateway; no packages required)
class WSClosed(Exception):
    def __init__(s, code=None, reason=""):
        super().__init__(f"closed by server, code {code}" if code else (reason or "connection lost"))
        s.code = code

class WebSocket:
    GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
    def __init__(s, url, timeout=15):
        u = urllib.parse.urlparse(url)
        tls = u.scheme == "wss"
        port = u.port or (443 if tls else 80)
        path = (u.path or "/") + ("?" + u.query if u.query else "")
        raw = socket.create_connection((u.hostname, port), timeout=timeout)
        s.sock = ssl.create_default_context().wrap_socket(raw, server_hostname=u.hostname) if tls else raw
        s.lock = threading.Lock()
        s.buf, s.frag, s.frag_op = b"", b"", None
        key = base64.b64encode(os.urandom(16)).decode()
        s.sock.sendall((f"GET {path} HTTP/1.1\r\nHost: {u.netloc}\r\nUpgrade: websocket\r\n"
                        f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n"
                        f"Sec-WebSocket-Version: 13\r\n\r\n").encode())
        data = b""
        while b"\r\n\r\n" not in data:
            chunk = s.sock.recv(4096)
            if not chunk: raise ConnectionError("server closed the connection during the websocket handshake")
            data += chunk
            if len(data) > 65536: raise ConnectionError("websocket handshake was too long")
        head, _, s.buf = data.partition(b"\r\n\r\n")
        lines = head.decode("latin-1").split("\r\n")
        if " 101 " not in lines[0] + " ": raise ConnectionError(f"websocket upgrade failed: {lines[0]}")
        hdrs = {l.split(":", 1)[0].strip().lower(): l.split(":", 1)[1].strip() for l in lines[1:] if ":" in l}
        want = base64.b64encode(hashlib.sha1((key + s.GUID).encode()).digest()).decode()
        if hdrs.get("sec-websocket-accept") != want: raise ConnectionError("websocket handshake check failed")

    def _read(s, n, first=False):
        stalls = 0
        while len(s.buf) < n:
            try: chunk = s.sock.recv(65536)
            except (socket.timeout, TimeoutError):
                if first and not s.buf: raise
                stalls += 1
                if stalls > 120: raise WSClosed(None, "connection stalled")
                continue
            if not chunk: raise WSClosed(None, "connection lost")
            s.buf += chunk
        out, s.buf = s.buf[:n], s.buf[n:]
        return out

    def _send(s, opcode, payload=b""):
        head = bytearray([0x80 | opcode]); n = len(payload)
        if n < 126: head.append(0x80 | n)
        elif n < 65536: head.append(0x80 | 126); head += struct.pack(">H", n)
        else: head.append(0x80 | 127); head += struct.pack(">Q", n)
        mask = os.urandom(4); head += mask
        body = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        with s.lock: s.sock.sendall(bytes(head) + body)

    def send(s, text): s._send(0x1, text.encode("utf-8"))

    def recv(s, timeout=1.0):
        """Next text message, or None if nothing arrived within `timeout` seconds."""
        s.sock.settimeout(timeout)
        while True:
            try: b1, b2 = s._read(2, first=True)
            except (socket.timeout, TimeoutError): return None
            fin, op, ln = b1 & 0x80, b1 & 0x0F, b2 & 0x7F
            if ln == 126: ln = struct.unpack(">H", s._read(2))[0]
            elif ln == 127: ln = struct.unpack(">Q", s._read(8))[0]
            mask = s._read(4) if b2 & 0x80 else None
            data = s._read(ln) if ln else b""
            if mask: data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
            if op == 0x8:
                code = struct.unpack(">H", data[:2])[0] if len(data) >= 2 else None
                try: s._send(0x8, data[:2])
                except OSError: pass
                raise WSClosed(code, data[2:].decode("utf-8", "replace"))
            if op == 0x9: s._send(0xA, data); continue
            if op == 0xA: continue
            if op in (0x1, 0x2): s.frag, s.frag_op = data, op
            elif op == 0x0: s.frag += data
            if fin and op in (0x0, 0x1, 0x2):
                out, kind = s.frag, s.frag_op
                s.frag, s.frag_op = b"", None
                return out.decode("utf-8") if kind == 0x1 else out

    def close(s):
        try: s._send(0x8, struct.pack(">H", 1000))
        except Exception: pass
        try: s.sock.close()
        except Exception: pass

# ---- bots
class Bot:
    kind, env_name = "bot", "TOKEN"
    def __init__(s, token):
        if not token or not isinstance(token, str):
            raise ValueError(f"{s.kind}() needs a bot token - pass it in, or set the {s.env_name} environment variable")
        s.token = token.strip()
        s.handlers, s.timers, s.me = {}, [], {}
        s.events, s.stop = queue.Queue(), threading.Event()
    def log(s, text): print(f"[{s.kind}] {text}", flush=True)
    def close(s): s.stop.set()
    def _msg_fields(s, text):
        cmd, args, arg_text = parse_command(text)
        return {"text": text, "command": cmd, "args": args, "arg_text": arg_text, "bot": s}

class TelegramBot(Bot):
    kind, env_name = "telegram", "TELEGRAM_BOT_TOKEN"
    def __init__(s, token):
        super().__init__(token)
        s.api = os.environ.get("KOVA_TELEGRAM_API", "https://api.telegram.org").rstrip("/")

    def call(s, method, params=None, timeout=35):
        for _ in range(3):
            r = http_request("POST", f"{s.api}/bot{s.token}/{method}", body=params or {}, timeout=timeout)
            data = r["json"]
            if r["status"] == 429 and isinstance(data, dict):
                time.sleep(min(float(data.get("parameters", {}).get("retry_after", 1)), 30)); continue
            if isinstance(data, dict) and data.get("ok"): return data["result"]
            desc = data.get("description") if isinstance(data, dict) else f"HTTP {r['status']}"
            raise ValueError(f"Telegram said: {desc}")
        raise ValueError("Telegram is rate-limiting this bot - slow down")

    def start(s):
        try: me = s.call("getMe")
        except ValueError as e:
            if "Unauthorized" in str(e): raise ValueError("Telegram rejected the bot token - check TELEGRAM_BOT_TOKEN")
            raise
        s.me = {"id": me["id"], "name": me.get("username", "")}
        s.events.put(("ready", {"platform": "telegram", "id": s.me["id"], "name": s.me["name"], "bot": s}))
        threading.Thread(target=s._poll, daemon=True).start()

    def _poll(s):
        offset = None
        while not s.stop.is_set():
            try:
                params = {"timeout": 25, "allowed_updates": ["message"]}
                if offset is not None: params["offset"] = offset
                for u in s.call("getUpdates", params, timeout=40):
                    offset = u["update_id"] + 1
                    m = u.get("message")
                    if m and m.get("text"): s.events.put(("message", s._message(m)))
            except Exception as e:
                text = str(e)
                if "Unauthorized" in text or "Conflict" in text:
                    why = "another copy of this bot is already running" if "Conflict" in text else "the token was rejected"
                    s.events.put(("fatal", f"Telegram stopped the bot: {why}")); return
                s.log(f"connection problem: {text} (retrying in 5s)"); s.stop.wait(5)

    def _message(s, m):
        frm, chat = m.get("from", {}), m["chat"]
        name = frm.get("username") or frm.get("first_name") or "?"
        d = {"platform": "telegram", "id": m["message_id"], "chat": chat["id"],
             "author": frm.get("first_name") or name, "username": frm.get("username"),
             "author_id": frm.get("id"), "mention": ("@" + frm["username"]) if frm.get("username") else name,
             "is_bot": bool(frm.get("is_bot")), "is_dm": chat.get("type") == "private"}
        d.update(s._msg_fields(m.get("text", "")))
        d["mentioned"] = bool(s.me.get("name")) and ("@" + s.me["name"]).lower() in d["text"].lower()
        return d

    def send(s, chat, text, reply_to=None):
        last = None
        for i, chunk in enumerate(split_text(text, 4096)):
            p = {"chat_id": chat, "text": chunk}
            if reply_to is not None and i == 0:
                p["reply_to_message_id"] = reply_to; p["allow_sending_without_reply"] = True
            last = s.call("sendMessage", p)["message_id"]
        return last

    def send_embed(s, chat, emb, reply_to=None):
        e = embed_parts(emb); esc = html_lib.escape
        lines = []
        if e["title"]: lines.append(f"<b>{esc(e['title'])}</b>")
        if e["description"]: lines.append(esc(e["description"]))
        for name, value, _ in e["fields"]: lines.append(f"<b>{esc(name)}</b>: {esc(value)}")
        if e["footer"]: lines.append(f"<i>{esc(e['footer'])}</i>")
        text = "\n".join(lines) or "(empty message)"
        p = {"chat_id": chat, "parse_mode": "HTML"}
        if reply_to is not None: p["reply_to_message_id"] = reply_to; p["allow_sending_without_reply"] = True
        if e["image"]:
            p.update({"photo": e["image"], "caption": text[:1024]})
            return s.call("sendPhoto", p)["message_id"]
        p["text"] = text[:4096]
        return s.call("sendMessage", p)["message_id"]

    def typing(s, chat): s.call("sendChatAction", {"chat_id": chat, "action": "typing"})
    def react(s, chat, msg_id, emoji):
        s.call("setMessageReaction", {"chat_id": chat, "message_id": msg_id,
                                      "reaction": [{"type": "emoji", "emoji": emoji}]})
    def delete(s, chat, msg_id): s.call("deleteMessage", {"chat_id": chat, "message_id": msg_id})

DISCORD_FATAL = {
    4004: "Discord rejected the bot token - check DISCORD_TOKEN",
    4010: "Discord rejected the shard settings", 4011: "this bot is too big for one connection (sharding required)",
    4012: "Discord rejected the API version", 4013: "Discord rejected the intents value",
    4014: ("Discord refused the intents. Open the Discord Developer Portal -> your app -> Bot, "
           "switch on MESSAGE CONTENT INTENT, save, then run again"),
}

class DiscordBot(Bot):
    kind, env_name = "discord", "DISCORD_TOKEN"
    def __init__(s, token, intents=None):
        super().__init__(token)
        # guilds + guild messages + direct messages + message content
        s.intents = int(intents) if intents is not None else (1 | 512 | 4096 | 32768)
        s.api = os.environ.get("KOVA_DISCORD_API", "https://discord.com/api/v10").rstrip("/")
        s.gateway_url = os.environ.get("KOVA_DISCORD_GATEWAY", "wss://gateway.discord.gg").rstrip("/")

    def rest(s, method, path, body=None):
        headers = {"Authorization": f"Bot {s.token}",
                   "User-Agent": f"DiscordBot (https://github.com/kova-lang, {VERSION})"}
        for _ in range(3):
            r = http_request(method, s.api + path, headers, body)
            j = r["json"] if isinstance(r["json"], dict) else {}
            if r["status"] == 429:
                time.sleep(min(float(j.get("retry_after", 1)), 30)); continue
            if r["status"] == 401: raise ValueError("Discord rejected the bot token - check DISCORD_TOKEN")
            if r["status"] >= 400:
                raise ValueError(f"Discord error {r['status']}: {j.get('message') or r['body'][:100]}")
            return r["json"]
        raise ValueError("Discord is rate-limiting this bot - slow down")

    def start(s):
        me = s.rest("GET", "/users/@me")
        s.me = {"id": me["id"], "name": me.get("username", "")}
        threading.Thread(target=s._gateway, daemon=True).start()

    def _message(s, d):
        a = d.get("author", {})
        out = {"platform": "discord", "id": d["id"], "chat": d["channel_id"], "guild": d.get("guild_id"),
               "author": a.get("global_name") or a.get("username", "?"), "username": a.get("username"),
               "author_id": a.get("id"), "mention": f"<@{a.get('id')}>",
               "is_bot": bool(a.get("bot")), "is_dm": "guild_id" not in d,
               "mentioned": s.me.get("id") in [m.get("id") for m in d.get("mentions", [])]}
        out.update(s._msg_fields(d.get("content", "")))
        return out

    def _gateway(s):
        session = seq = resume_url = None
        backoff = 1
        while not s.stop.is_set():
            ws = None
            try:
                base = resume_url if (session and resume_url) else s.gateway_url
                ws = WebSocket(base + "/?v=10&encoding=json")
                hello = json.loads(ws.recv(timeout=15) or "{}")
                if hello.get("op") != 10: raise ConnectionError("unexpected first message from Discord")
                interval = hello["d"]["heartbeat_interval"] / 1000.0
                if session:
                    ws.send(json.dumps({"op": 6, "d": {"token": s.token, "session_id": session, "seq": seq}}))
                else:
                    ws.send(json.dumps({"op": 2, "d": {"token": s.token, "intents": s.intents,
                            "properties": {"os": sys.platform, "browser": "kova", "device": "kova"}}}))
                next_beat, acked = time.time() + interval * random.random(), True
                while not s.stop.is_set():
                    now = time.time()
                    if now >= next_beat:
                        if not acked: raise ConnectionError("Discord stopped answering heartbeats")
                        ws.send(json.dumps({"op": 1, "d": seq})); acked, next_beat = False, now + interval
                    raw = ws.recv(timeout=0.5)
                    if raw is None: continue
                    msg = json.loads(raw); op = msg.get("op")
                    if msg.get("s") is not None: seq = msg["s"]
                    if op == 0:
                        t, d = msg.get("t"), msg.get("d") or {}
                        if t == "READY":
                            session, resume_url, backoff = d["session_id"], d.get("resume_gateway_url"), 1
                            u = d.get("user", {})
                            s.me = {"id": u.get("id", s.me.get("id")), "name": u.get("username", s.me.get("name"))}
                            s.events.put(("ready", {"platform": "discord", "id": s.me["id"],
                                                    "name": s.me["name"], "bot": s}))
                        elif t == "RESUMED": backoff = 1; s.log("reconnected")
                        elif t == "MESSAGE_CREATE": s.events.put(("message", s._message(d)))
                    elif op == 1: ws.send(json.dumps({"op": 1, "d": seq}))
                    elif op == 7: raise ConnectionError("Discord asked the bot to reconnect")
                    elif op == 9:
                        if not msg.get("d"): session = seq = resume_url = None
                        s.stop.wait(random.uniform(1, 3)); raise ConnectionError("session was invalidated")
                    elif op == 11: acked = True
            except WSClosed as e:
                if e.code in DISCORD_FATAL:
                    s.events.put(("fatal", DISCORD_FATAL[e.code])); return
                s.log(f"connection lost ({e}); reconnecting")
            except Exception as e:
                s.log(f"connection problem: {e}; reconnecting")
            finally:
                if ws: ws.close()
            s.stop.wait(min(backoff, 30)); backoff = min(backoff * 2, 30)

    def send(s, chat, text, reply_to=None):
        last = None
        for i, chunk in enumerate(split_text(text, 2000)):
            body = {"content": chunk, "allowed_mentions": {"parse": ["users", "roles"]}}
            if reply_to is not None and i == 0:
                body["message_reference"] = {"message_id": str(reply_to), "fail_if_not_exists": False}
            last = s.rest("POST", f"/channels/{chat}/messages", body)["id"]
        return last

    def send_embed(s, chat, emb, reply_to=None):
        e = embed_parts(emb); out = {}
        if e["title"]: out["title"] = e["title"][:256]
        if e["description"]: out["description"] = e["description"][:4096]
        if e["color"] is not None: out["color"] = int(e["color"])
        if e["url"]: out["url"] = e["url"]
        if e["fields"]: out["fields"] = [{"name": n[:256], "value": v[:1024], "inline": i} for n, v, i in e["fields"][:25]]
        if e["footer"]: out["footer"] = {"text": e["footer"][:2048]}
        if e["image"]: out["image"] = {"url": e["image"]}
        body = {"embeds": [out], "allowed_mentions": {"parse": ["users", "roles"]}}
        if reply_to is not None:
            body["message_reference"] = {"message_id": str(reply_to), "fail_if_not_exists": False}
        return s.rest("POST", f"/channels/{chat}/messages", body)["id"]

    def typing(s, chat): s.rest("POST", f"/channels/{chat}/typing")
    def react(s, chat, msg_id, emoji):
        s.rest("PUT", f"/channels/{chat}/messages/{msg_id}/reactions/{urllib.parse.quote(emoji)}/@me")
    def delete(s, chat, msg_id): s.rest("DELETE", f"/channels/{chat}/messages/{msg_id}")


class KovaFunc:
    """A function value: named (func ...) or anonymous (fn(x) -> ...)."""
    def __init__(s, name, params, body, env, file, is_expr=False):
        s.name, s.params, s.body, s.env, s.file, s.is_expr = name, params, body, env, file, is_expr

class Interpreter:
    MAX_STEPS, MAX_DEPTH, MAX_SIZE = 2_000_000, 200, 1_000_000
    def __init__(s, src_lines, base_dir=".", main_path=None):
        s.funcs, s.steps, s.depth, s.src = {}, 0, 0, src_lines
        s.func_files, s.cur_file = {}, ""   # "" = the main program
        s.base_dir = base_dir
        s.imported = {os.path.abspath(main_path)} if main_path else set()
        s.global_env = Env()
        s.global_env.vars.update({"PI": math.pi, "E": math.e})
        s.global_env.consts.update({"PI", "E"})
        s.cur_ln = 0
        def mm(f):
            return lambda *a: f(a[0]) if len(a) == 1 and isinstance(a[0], list) else f(a)
        s.builtins = {
            "len": len, "str": show, "upper": str.upper, "lower": str.lower,
            "trim": str.strip, "abs": abs, "round": round, "sqrt": math.sqrt,
            "floor": math.floor, "ceil": math.ceil, "pow": pow,
            "min": mm(min), "max": mm(max), "sum": sum, "num": s._num,
            "range": s._range, "push": lambda l, x: l.append(x),
            "pop": lambda l: l.pop(), "reverse": lambda l: l[::-1],
            "sort": sorted, "join": lambda l, sep="": sep.join(show(x) for x in l),
            "split": lambda t, sep=None: t.split(sep),
            "replace": lambda t, a, b: t.replace(a, b),
            "contains": lambda c, x: x in c,
            "random": lambda a, b: random.randint(int(a), int(b)),
            "type": s._type, "ask": s._ask,
            "keys": lambda d: list(d.keys()), "values": lambda d: list(d.values()),
            "items": lambda d: [[k, v] for k, v in d.items()],
            "has": lambda d, k: k in d, "remove": s._remove,
            "time": time.time, "sleep": time.sleep, "exit": s._exit,
            "read_file": s._read, "write_file": s._write, "append_file": s._append,
            "file_exists": os.path.exists,
            "slice": lambda x, a, b=None: x[int(a):(None if b is None else int(b))],
            "index_of": s._index_of, "int": lambda x: int(s._num(x)),
            "chr": lambda n: chr(int(n)), "ord": ord, "copy": s._copy,
            "assert": s._assert, "about": lambda: WATERMARK,
            "sin": math.sin, "cos": math.cos, "tan": math.tan,
            "log": math.log, "exp": math.exp,
            "clamp": lambda x, lo, hi: max(lo, min(hi, x)),
            "starts_with": lambda t, p: t.startswith(p),
            "ends_with": lambda t, p: t.endswith(p),
            "count": lambda c, x: c.count(x), "title": str.title,
            "pad_left": lambda t, n, c=" ": show(t).rjust(int(n), c),
            "pad_right": lambda t, n, c=" ": show(t).ljust(int(n), c),
            "insert": s._insert, "unique": s._unique,
            "enumerate": lambda l: [[i, x] for i, x in enumerate(l)],
            "zip": lambda a, b: [[x, y] for x, y in zip(a, b)],
            "any": lambda l: any(l), "all": lambda l: all(l),
            "map": s._map, "filter": s._filter, "reduce": s._reduce,
            "sort_by": s._sort_by,
            # --- web + data helpers
            "env": s._env, "load_env": s._load_env,
            "json_parse": s._json_parse,
            "json_stringify": lambda v, pretty=False: json.dumps(v, default=show, ensure_ascii=False, indent=2 if pretty else None),
            "http_get": lambda url, headers=None: http_request("GET", url, headers),
            "http_post": lambda url, body=None, headers=None: http_request("POST", url, headers, body),
            "http": lambda method, url, body=None, headers=None: http_request(method, url, headers, body),
            "url_encode": lambda t: urllib.parse.quote(show(t), safe=""),
            "load_json": s._load_json, "save_json": s._save_json,
            "now": lambda: datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
            "choice": lambda l: random.choice(list(l)),
            "shuffle": lambda l: random.sample(list(l), len(l)),
            "re_match": s._re_match, "re_find_all": s._re_find_all, "re_replace": s._re_replace,
            "discord_webhook": lambda url, text: http_request("POST", url, None, {"content": show(text)})["status"],
            # --- bots
            "telegram": lambda token=None: TelegramBot(token or os.environ.get("TELEGRAM_BOT_TOKEN") or os.environ.get("TELEGRAM_TOKEN")),
            "discord": lambda token=None, intents=None: DiscordBot(token or os.environ.get("DISCORD_TOKEN") or os.environ.get("DISCORD_BOT_TOKEN"), intents),
            "bot_on": s._bot_on, "bot_every": s._bot_every, "bot_run": s._bot_run,
            "bot_stop": lambda b: s._bot(b).stop.set(),
            "bot_info": lambda b: dict({"platform": s._bot(b).kind}, **b.me),
            "send": lambda b, chat, text: s._bot(b).send(chat, text),
            "send_embed": lambda b, chat, emb: s._bot(b).send_embed(chat, emb),
            "reply": lambda m, text: s._msg_bot(m).send(m["chat"], text, m["id"]),
            "reply_embed": lambda m, emb: s._msg_bot(m).send_embed(m["chat"], emb, m["id"]),
            "typing": lambda m: s._msg_bot(m).typing(m["chat"]),
            "react": lambda m, emoji: s._msg_bot(m).react(m["chat"], m["id"], emoji),
            "delete_message": lambda m: s._msg_bot(m).delete(m["chat"], m["id"]),
        }
    def _num(s, x):
        try:
            f = float(x); return int(f) if f == int(f) else f
        except (ValueError, TypeError, OverflowError):
            raise ValueError(f"can't turn {show(x, False)} into a number")
    def _type(s, x):
        if x is None: return "null"
        if isinstance(x, bool): return "bool"
        if is_num(x): return "number"
        if isinstance(x, str): return "text"
        if isinstance(x, KovaFunc): return "function"
        if isinstance(x, Bot): return "bot"
        if isinstance(x, dict): return "dict"
        return "list"
    def _range(s, *a):
        a = [int(x) for x in a]
        r = range(*a)
        if len(r) > s.MAX_SIZE: raise ValueError("range is too big")
        return list(r)
    def _ask(s, prompt=""):
        try: val = input(show(prompt))
        except EOFError: raise ValueError("no more input is available")
        try: return s._num(val)
        except ValueError: return val

    def _remove(s, d, k):
        if k not in d: raise ValueError(f"key {show(k, False)} not found")
        return d.pop(k)
    def _index_of(s, c, x):
        if isinstance(c, str): return c.find(x)
        return c.index(x) if x in c else -1
    def _exit(s, code=0): raise SystemExit(int(code))
    def _assert(s, cond, msg="Assertion failed"):
        if not cond: raise ValueError(msg)
    def _copy(s, x): return x.copy()
    def _read(s, path):
        with open(path, encoding="utf-8") as f: return f.read()
    def _write(s, path, text):
        with open(path, "w", encoding="utf-8") as f: f.write(show(text))
    def _append(s, path, text):
        with open(path, "a", encoding="utf-8") as f: f.write(show(text))

    def _insert(s, l, i, x): l.insert(int(i), x)
    def _unique(s, l):
        out = []
        for x in l:
            if x not in out: out.append(x)
        return out
    # ---- web helpers
    def _env(s, name, default=None): return os.environ.get(show(name), default)
    def _load_env(s, path=".env"):
        count = 0
        for cand in (path, os.path.join(s.base_dir, path)):
            if not os.path.isfile(cand): continue
            with open(cand, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line: continue
                    k, v = line.split("=", 1); k, v = k.strip(), v.strip()
                    if k.startswith("export "): k = k[7:].strip()
                    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'": v = v[1:-1]
                    if k and k not in os.environ: os.environ[k] = v; count += 1
            break
        return count
    def _json_parse(s, text):
        try: return json.loads(text)
        except ValueError as e: raise ValueError(f"that isn't valid JSON ({e})")
    def _load_json(s, path, default=None):
        try:
            with open(path, encoding="utf-8") as f: return json.load(f)
        except FileNotFoundError: return default
        except ValueError: raise ValueError(f"{path} doesn't contain valid JSON")
    def _save_json(s, path, value):
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f: json.dump(value, f, default=show, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    def _re_match(s, pattern, text):
        try: m = re.search(pattern, show(text))
        except re.error as e: raise ValueError(f"bad pattern: {e}")
        return None if not m else [m.group(0)] + list(m.groups())
    def _re_find_all(s, pattern, text):
        try: return [m.group(0) for m in re.finditer(pattern, show(text))]
        except re.error as e: raise ValueError(f"bad pattern: {e}")
    def _re_replace(s, pattern, repl, text):
        try: return re.sub(pattern, repl, show(text))
        except re.error as e: raise ValueError(f"bad pattern: {e}")

    # ---- bots
    def _bot(s, b):
        if not isinstance(b, Bot): raise ValueError("expected a bot made with telegram() or discord()")
        return b
    def _msg_bot(s, m):
        if not isinstance(m, dict) or not isinstance(m.get("bot"), Bot):
            raise ValueError("expected a message (the value your handler receives)")
        return m["bot"]
    def _bot_on(s, bot, event, fn):
        s._bot(bot); s._fn(fn)
        ev = show(event).strip()
        ev = "command:" + ev[1:].lower() if ev[:1] in ("!", "/") and len(ev) > 1 else ev.lower()
        if ev not in ("ready", "message", "command") and not (ev.startswith("command:") and len(ev) > 8):
            raise ValueError(f"unknown event '{show(event)}' - use \"ready\", \"message\", \"command\" or a command like \"!ping\"")
        bot.handlers.setdefault(ev, []).append(fn)
    def _bot_every(s, bot, seconds, fn):
        s._bot(bot); s._fn(fn)
        if not is_num(seconds) or seconds < 0.5: raise ValueError("every needs a number of seconds (0.5 or more)")
        bot.timers.append([float(seconds), time.time() + float(seconds), fn])
    def _fire(s, fn, args):
        s.steps = 0   # every handler gets a fresh step budget so bots can run for days
        try: s.invoke(fn, args, s.cur_ln)
        except KovaError as e:
            print("[bot] a handler had an error (the bot keeps running):\n" + report(e, s.src), flush=True)
        except RecursionError:
            print("[bot] a handler called itself too many times (the bot keeps running)", flush=True)
    def _handle_event(s, bot, kind, data):
        if kind == "ready":
            for fn in list(bot.handlers.get("ready", [])): s._fire(fn, [data])
            return
        if kind != "message" or data["is_bot"]: return
        for fn in list(bot.handlers.get("message", [])): s._fire(fn, [data])
        if data["command"]:
            for key in ("command", "command:" + data["command"]):
                for fn in list(bot.handlers.get(key, [])): s._fire(fn, [data])
    def _bot_run(s, bot):
        s._bot(bot)
        bot.stop.clear()
        bot.start()
        bot.log("running - press Ctrl+C to stop")
        try:
            while not bot.stop.is_set():
                now = time.time()
                for t in bot.timers:
                    if now >= t[1]:
                        t[1] = now + t[0]; s._fire(t[2], [])
                try: kind, data = bot.events.get(timeout=0.25)
                except queue.Empty: continue
                if kind == "fatal": raise ValueError(data)
                s._handle_event(bot, kind, data)
        except KeyboardInterrupt:
            pass
        finally:
            bot.stop.set()
        bot.log("stopped")

    def _fn(s, f):
        if not isinstance(f, KovaFunc):
            raise ValueError("expected a function, like fn(x) -> x * 2")
        return f
    def _map(s, f, l):
        s._fn(f); return [s.invoke(f, [x], s.cur_ln) for x in l]
    def _filter(s, f, l):
        s._fn(f); return [x for x in l if s.invoke(f, [x], s.cur_ln)]
    def _reduce(s, f, l, *init):
        s._fn(f)
        items = list(l)
        if init: acc = init[0]
        elif items: acc = items.pop(0)
        else: raise ValueError("can't reduce an empty list without a starting value")
        for x in items: acc = s.invoke(f, [acc, x], s.cur_ln)
        return acc
    def _sort_by(s, l, f):
        s._fn(f); return sorted(l, key=lambda x: s.invoke(f, [x], s.cur_ln))

    def suggest(s, name, env):
        pool = set(s.funcs) | set(s.builtins)
        e = env
        while e: pool |= set(e.vars); e = e.parent
        pool.discard(name)
        m = difflib.get_close_matches(name, pool, n=1, cutoff=0.6)
        return f" - did you mean '{m[0]}'?" if m else ""

    def make_func(s, name):
        f = s.funcs[name]
        return KovaFunc(name, f[3], f[4], s.global_env, s.func_files.get(name, ""))

    def invoke(s, f, args, ln):
        if len(args) != len(f.params):
            raise KovaError(ln, f"'{f.name}' needs {len(f.params)} argument(s) but got {len(args)}")
        if s.depth >= s.MAX_DEPTH:
            raise KovaError(ln, "Too many nested calls - is a function calling itself forever?")
        fenv = Env(f.env); fenv.vars.update(zip(f.params, args))
        s.depth += 1
        try:
            if f.is_expr: return s.ev(f.body, fenv)
            s.block(f.body, fenv)
        except ReturnSignal as r: return r.value
        except KovaError as e:
            if e.file is None: e.file = f.file
            raise
        finally: s.depth -= 1
        return None

    def check_key(s, key, ln):
        if not isinstance(key, (str, int, float, bool)):
            raise KovaError(ln, "Dictionary keys must be text or numbers")

    def do_import(s, path, ln):
        if not isinstance(path, str):
            raise KovaError(ln, "import needs a file name in quotes")
        full = path if os.path.isabs(path) else os.path.join(s.base_dir, path)
        if not os.path.exists(full) and os.path.exists(full + ".kova"): full += ".kova"
        full = os.path.abspath(full)
        if full in s.imported: return
        try:
            with open(full, encoding="utf-8") as f: text = f.read()
        except OSError:
            raise KovaError(ln, f"Can't import '{path}' - file not found")
        s.imported.add(full)
        SOURCES[full] = text.split("\n")
        parser = Parser(text); prog = parser.parse()
        if parser.problems:
            first = sorted(parser.problems, key=lambda e: e.line)[0]
            err = KovaError(first.line, f"Imported file has {len(parser.problems)} problem(s). First: {first.msg}", "Syntax")
            err.file = full; raise err
        saved = s.cur_file; s.cur_file = full
        try:
            for st in prog:
                if st[0] == "func": s.funcs[st[2]] = st; s.func_files[st[2]] = full
            s.block(prog, s.global_env)
        except KovaError as e:
            if e.file is None: e.file = full
            raise
        finally: s.cur_file = saved

    def run(s, prog):
        for st in prog:
            if st[0] == "func": s.funcs[st[2]] = st; s.func_files[st[2]] = ""
        s.block(prog, s.global_env)

    def block(s, stmts, env):
        for st in stmts: s.exec(st, env)

    def tick(s, ln):
        s.steps += 1
        if s.steps > s.MAX_STEPS:
            raise KovaError(ln, "Program ran too long - is there an infinite loop?")

    def exec(s, st, env):
        s.tick(st[1])
        k, ln = st[0], st[1]
        if k == "let":
            if st[2] in env.consts:
                raise KovaError(ln, f"'{st[2]}' is a constant and can't be changed")
            env.vars[st[2]] = s.ev(st[3], env)
        elif k == "assign": s.assign(st, env)
        elif k == "print": print(" ".join(show(s.ev(a, env)) for a in st[2]))
        elif k == "input":
            try: env.vars[st[2]] = s._ask(s.ev(st[3], env))
            except ValueError as e: raise KovaError(ln, str(e))
        elif k == "if":
            if s.ev(st[2], env): s.block(st[3], Env(env))
            else: s.block(st[4], Env(env))
        elif k == "while":
            while s.ev(st[2], env):
                s.tick(ln)
                try: s.block(st[3], Env(env))
                except BreakSignal: break
                except ContinueSignal: continue
        elif k == "for":
            it = s.ev(st[3], env)
            if not isinstance(it, (list, str, dict)):
                raise KovaError(ln, f"'for' can loop over a list, text, dictionary or range(...), not {show(it, False)}")
            for item in list(it):
                s.tick(ln)
                loop_env = Env(env); loop_env.vars[st[2]] = item
                try: s.block(st[4], loop_env)
                except BreakSignal: break
                except ContinueSignal: continue
        elif k == "break": raise BreakSignal()
        elif k == "continue": raise ContinueSignal()
        elif k == "const":
            if st[2] in env.vars:
                raise KovaError(ln, f"'{st[2]}' already exists in this scope")
            env.vars[st[2]] = s.ev(st[3], env); env.consts.add(st[2])
        elif k == "on":
            bot, event = s.ev(st[2], env), s.ev(st[3], env)
            try: s._bot_on(bot, event, KovaFunc(f"on {show(event)}", [st[4]], st[5], env, s.cur_file))
            except ValueError as e: raise KovaError(ln, str(e))
        elif k == "every":
            bot, secs = s.ev(st[2], env), s.ev(st[3], env)
            try: s._bot_every(bot, secs, KovaFunc("every", [], st[4], env, s.cur_file))
            except ValueError as e: raise KovaError(ln, str(e))
        elif k == "repeat":
            times = s.ev(st[2], env)
            if not is_num(times) or times != int(times) or times < 0:
                raise KovaError(ln, "repeat needs a whole number of times (0 or more)")
            for _ in range(int(times)):
                s.tick(ln)
                try: s.block(st[3], Env(env))
                except BreakSignal: break
                except ContinueSignal: continue
        elif k == "func": s.funcs[st[2]] = st; s.func_files[st[2]] = s.cur_file
        elif k == "import": s.do_import(s.ev(st[2], env), ln)
        elif k == "return": raise ReturnSignal(None if st[2] is None else s.ev(st[2], env))
        elif k == "throw": raise KovaError(ln, show(s.ev(st[2], env)), "Thrown")
        elif k == "try":
            try: s.block(st[2], Env(env))
            except KovaError as e:
                cenv = Env(env); cenv.vars[st[3]] = e.msg
                s.block(st[4], cenv)
        elif k == "expr": s.ev(st[2], env)

    def assign(s, st, env):
        _, ln, target, op, rhs = st
        val = s.ev(rhs, env)
        if target[0] == "var":
            name = target[2]; e = env.find(name)
            if not e: raise KovaError(ln, f"Variable '{name}' doesn't exist yet - create it with 'let {name} = ...'" + s.suggest(name, env))
            if name in e.consts:
                raise KovaError(ln, f"'{name}' is a constant and can't be changed")
            if op != "=": val = s.arith(op[0], e.vars[name], val, ln)
            e.vars[name] = val
        else:
            cont = s.ev(target[2], env); idx = s.ev(target[3], env)
            if isinstance(cont, str):
                raise KovaError(ln, "Text can't be changed by position - build a new text instead")
            if isinstance(cont, dict):
                s.check_key(idx, ln)
                if op != "=":
                    if idx not in cont:
                        raise KovaError(ln, f"Key {show(idx, False)} not found in dictionary")
                    val = s.arith(op[0], cont[idx], val, ln)
                cont[idx] = val
                return
            i = s.index(cont, idx, ln)
            if op != "=": val = s.arith(op[0], cont[i], val, ln)
            cont[i] = val

    def index(s, cont, idx, ln):
        if not isinstance(cont, (list, str)):
            raise KovaError(ln, f"Only lists, dictionaries and text can use [ ], not {show(cont, False)}")
        if is_num(idx) and idx == int(idx): idx = int(idx)
        else: raise KovaError(ln, f"A position must be a whole number, not {show(idx, False)}")
        if not -len(cont) <= idx < len(cont):
            raise KovaError(ln, f"Position {idx} is out of range (this has {len(cont)} item(s))")
        return idx

    def ev(s, n, env):
        k, ln = n[0], n[1]
        if k == "lit": return n[2]
        if k == "var":
            e = env.find(n[2])
            if e: return e.vars[n[2]]
            if n[2] in s.funcs: return s.make_func(n[2])
            raise KovaError(ln, f"Unknown variable '{n[2]}'" + s.suggest(n[2], env))
        if k == "list": return [s.ev(x, env) for x in n[2]]
        if k == "dict":
            d = {}
            for ke, ve in n[2]:
                key = s.ev(ke, env); s.check_key(key, ln); d[key] = s.ev(ve, env)
            return d
        if k == "index":
            c = s.ev(n[2], env); idx = s.ev(n[3], env)
            if isinstance(c, dict):
                s.check_key(idx, ln)
                if idx not in c: raise KovaError(ln, f"Key {show(idx, False)} not found in dictionary")
                return c[idx]
            return c[s.index(c, idx, ln)]
        if k == "fstr":
            return "".join(p if isinstance(p, str) else show(s.ev(p, env)) for p in n[2])
        if k == "lambda": return KovaFunc("lambda", n[2], n[3], env, s.cur_file, True)
        if k == "callv":
            f = s.ev(n[2], env)
            args = [s.ev(a, env) for a in n[3]]
            s.cur_ln = ln
            if not isinstance(f, KovaFunc):
                raise KovaError(ln, f"{show(f, False)} is not a function, so it can't be called")
            return s.invoke(f, args, ln)
        if k == "un":
            v = s.ev(n[3], env)
            if n[2] == "not": return not v
            s.need_num(v, ln, "-"); return -v
        if k == "bin":
            _, ln, op, le, re_ = n
            l = s.ev(le, env)
            if op == "and": return l and s.ev(re_, env)
            if op == "or": return l or s.ev(re_, env)
            return s.arith(op, l, s.ev(re_, env), ln)
        if k == "call": return s.call(n, env)

    def need_num(s, v, ln, op):
        if not is_num(v):
            raise KovaError(ln, f"'{op}' needs numbers, but got {show(v, False)}")

    def arith(s, op, l, r, ln):
        if op == "+":
            if isinstance(l, str) or isinstance(r, str): return show(l) + show(r)
            if isinstance(l, list) and isinstance(r, list): return l + r
        if op == "*":
            for a, b in ((l, r), (r, l)):
                if isinstance(a, (str, list)) and is_num(b) and b == int(b) and b >= 0:
                    if len(a) * b > s.MAX_SIZE: raise KovaError(ln, "That result would be too big")
                    return a * int(b)
        if op in ("==", "!="): return (l == r) == (op == "==")
        if op == "in":
            if isinstance(r, dict): s.check_key(l, ln); return l in r
            if isinstance(r, list): return l in r
            if isinstance(r, str) and isinstance(l, str): return l in r
            raise KovaError(ln, "'in' needs a list, a dictionary, or text on both sides")
        if op in ("<", ">", "<=", ">="):
            if not ((is_num(l) and is_num(r)) or (isinstance(l, str) and isinstance(r, str))):
                raise KovaError(ln, f"Can't compare {show(l, False)} {op} {show(r, False)} (need two numbers or two texts)")
            return {"<": l < r, ">": l > r, "<=": l <= r, ">=": l >= r}[op]
        s.need_num(l, ln, op); s.need_num(r, ln, op)
        if op == "+": return l + r
        if op == "-": return l - r
        if op == "*": return l * r
        if op == "^":
            if abs(r) > 10000: raise KovaError(ln, "That exponent is too big")
            try: res = l ** r
            except (OverflowError, ZeroDivisionError):
                raise KovaError(ln, "That power is too big or invalid")
            if isinstance(res, complex): raise KovaError(ln, "That power isn't a real number")
            return res
        if op in ("/", "%", "//"):
            if r == 0: raise KovaError(ln, "Can't divide by zero")
            return l / r if op == "/" else (l % r if op == "%" else l // r)

    def call(s, n, env):
        _, ln, name, argn = n
        args = [s.ev(a, env) for a in argn]
        s.cur_ln = ln
        e = env.find(name)
        if e and isinstance(e.vars[name], KovaFunc):
            return s.invoke(e.vars[name], args, ln)
        if name in s.funcs: return s.invoke(s.make_func(name), args, ln)
        if name in s.builtins:
            try: return s.builtins[name](*args)
            except KovaError: raise
            except TypeError:
                raise KovaError(ln, f"{name}() can't work with those arguments")
            except Exception as ex: raise KovaError(ln, f"{name}() failed: {ex}")
        if e: raise KovaError(ln, f"'{name}' holds {show(e.vars[name], False)}, not a function")
        raise KovaError(ln, f"Unknown function '{name}'" + s.suggest(name, env))

    def root(s, env):
        while env.parent: env = env.parent
        return env

# ---------------------------------------------------------------- runner
def report(e, src_lines):
    tag = {"Syntax": "Syntax error", "Thrown": "Error thrown"}.get(e.kind, "Runtime error")
    lines = SOURCES.get(e.file, src_lines) if e.file else src_lines
    where = f" [{os.path.basename(e.file)}]" if e.file else ""
    text = lines[e.line - 1].strip() if 0 < e.line <= len(lines) else ""
    return f"  line {e.line}{where}: {tag}: {e.msg}\n      {e.line} | {text}"

def print_problems(problems, src_lines):
    probs = sorted(problems, key=lambda e: e.line)
    print(f"Problems ({len(probs)}):")
    for e in probs: print(report(e, src_lines))

def run_source(source, check_only=False, base_dir=".", main_path=None):
    src_lines = source.split("\n")
    parser = Parser(source)
    prog = parser.parse()
    if parser.problems:
        print_problems(parser.problems, src_lines)
        print("\nFix the problems above and run again.")
        return False
    if check_only:
        print("No problems found."); return True
    try:
        Interpreter(src_lines, base_dir, main_path).run(prog)
    except KovaError as e:
        print("\n" + report(e, src_lines)); return False
    except RecursionError:
        print("\n  Runtime error: Too many nested calls - is a function calling itself forever?")
        return False
    return True

DEMO = '''# Kova demo
let name = "World"
print "Hello,", name + "!"

func fact(n)
  if n <= 1 then
    return 1
  end
  return n * fact(n - 1)
end

# lists + for loops
let nums = [3, 1, 4, 1, 5]
nums[0] = 10
push(nums, 9)
print "list:", nums, "sorted:", sort(nums)
let total = 0
for n in nums do
  total += n
end
print "total =", total, "max =", max(nums)

# break / continue
for i in range(1, 10) do
  if i % 2 == 0 then continue end
  if i > 6 then break end
  print i, "factorial =", fact(i)
end

# text tools
let words = split("kova is fun")
print join(reverse(words), "-"), upper("done"), len("hello")
if "fun" in words then
  print "found it"
end

# try / catch / throw
func safe_div(a, b)
  if b == 0 then throw "no dividing by zero!" end
  return a / b
end
try
  print safe_div(10, 2)
  print safe_div(1, 0)
catch err
  print "caught:", err
end

# dictionaries
let person = {"name": "Ana", "age": 30}
person["age"] += 1
person["city"] = "Lima"
for key in keys(person) do
  print key, "=", person[key]
end
print has(person, "name"), len(person), person

# f-text, constants, power, repeat
const GREETING = "Hi"
let who = "Kova"
print f"{GREETING}, {who}! 2^10 = {2 ^ 10}, 17 // 5 = {17 // 5}"
repeat 2 do
  print "repeat!"
end

# functions are values: lambdas, map, filter, reduce
let double = fn(x) -> x * 2
let evens = filter(fn(x) -> x % 2 == 0, range(1, 9))
print map(double, evens), reduce(fn(a, b) -> a + b, evens, 0)

# dot access on dictionaries
let car = {"brand": "Volvo", "year": 2020}
car.year += 1
print f"{car.brand} ({car.year})", type(double)
'''

def banner(): return f"Kova {VERSION}  |  {WATERMARK}"

HELP = f"""Kova {VERSION} - a tiny programming language
{WATERMARK}

Usage:
  kova FILE.kova          run a program
  kova --check FILE.kova  list problems without running
  kova --repl             interactive mode
  kova                    run the built-in demo
  kova --version          show the version
  kova --about            about this language
"""

def repl():
    print(banner())
    print("Type code and press Enter. Type exit() or press Ctrl+D to quit.")
    interp = Interpreter([])
    buf = []
    while True:
        try: line = input("... " if buf else ">>> ")
        except (EOFError, KeyboardInterrupt): print(); break
        buf.append(line)
        src = "\n".join(buf)
        if not src.strip(): buf = []; continue
        parser = Parser(src); prog = parser.parse()
        if parser.problems and all(e.open for e in parser.problems):
            continue  # a block is still open, keep reading lines
        if parser.problems and len(buf) == 1:  # maybe a bare expression like 1 + 2
            alt = Parser("print " + src); aprog = alt.parse()
            if not alt.problems: parser, prog = alt, aprog
        lines = buf[:]; buf = []
        if parser.problems:
            print_problems(parser.problems, lines); continue
        interp.src = lines
        try:
            if len(prog) == 1 and prog[0][0] == "expr":  # show a call's result
                val = interp.ev(prog[0][2], interp.global_env)
                if val is not None: print(show(val))
            else: interp.run(prog)
        except KovaError as e: print(report(e, lines))
        except SystemExit: break

def main():
    for stream in (sys.stdout, sys.stderr):
        try: stream.reconfigure(encoding="utf-8", line_buffering=True)
        except Exception: pass
    args = sys.argv[1:]
    if not args:
        print(banner()); print(); run_source(DEMO); return
    if args[0] in ("--version", "-v"): print(f"Kova {VERSION}\n{WATERMARK}"); return
    if args[0] == "--about":
        print(banner())
        print("A programming language built from scratch in Python.")
        print(f"Created by {AUTHOR}.")
        return
    if args[0] in ("--help", "-h"): print(HELP); return
    if args[0] == "--repl": repl(); return
    check = args[0] == "--check"
    if check: args = args[1:]
    if not args: print(HELP); sys.exit(2)
    path = args[0]
    try:
        with open(path, encoding="utf-8") as f: source = f.read()
    except OSError:
        print(f"Can't open '{path}' - file not found"); sys.exit(2)
    ok = run_source(source, check, os.path.dirname(os.path.abspath(path)), path)
    sys.exit(0 if ok else 1)

def cli():
    sys.setrecursionlimit(20000)
    try: main()
    except KeyboardInterrupt: print("\nStopped."); sys.exit(130)
    except BrokenPipeError: sys.exit(0)

if __name__ == "__main__":
    cli()
