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
"""
import re, sys, math, random, os, time, difflib

VERSION = "1.2.0"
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
            "try", "catch", "throw", "import", "const", "repeat", "fn", "and", "or", "not"}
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
                    while s.at("op", ","): s.next(); args.append(s.expr())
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
                while s.at("op", ","): s.next(); items.append(s.expr())
            s.eat("op", "]", "']'")
            return ("list", s.ln, items)
        if k == "op" and v == "{":
            s.next(); pairs = []
            if not s.at("op", "}"):
                while True:
                    key = s.expr(); s.eat("op", ":", "':'")
                    pairs.append((key, s.expr()))
                    if s.at("op", ","): s.next(); continue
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
                    while s.at("op", ","): s.next(); args.append(s.expr())
                s.eat("op", ")", "')'")
                return ("call", s.ln, v, args)
            return ("var", s.ln, v)
        got = "end of line" if k is None else f"'{v}'"
        raise KovaError(s.ln, f"Expected a value but found {got}", "Syntax")

class Parser:
    def __init__(s, source):
        s.problems, s.lines = [], []
        s.loops = 0; s.in_func = 0
        for n, text in enumerate(source.split("\n"), 1):
            try: toks = tokenize(text, n)
            except KovaError as e: s.problems.append(e); continue
            if toks: s.lines.append((n, toks))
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
    if isinstance(v, bool): return "true" if v else "false"
    if isinstance(v, float) and math.isfinite(v) and v == int(v): return str(int(v))
    if isinstance(v, list): return "[" + ", ".join(show(x, False) for x in v) + "]"
    if isinstance(v, dict):
        return "{" + ", ".join(show(k, False) + ": " + show(x, False) for k, x in v.items()) + "}"
    if isinstance(v, str) and not top: return '"' + v + '"'
    return str(v)

def is_num(v): return isinstance(v, (int, float)) and not isinstance(v, bool)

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
        try: stream.reconfigure(encoding="utf-8")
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
