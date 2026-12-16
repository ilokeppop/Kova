use rand::Rng;
use regex::Regex;
use serde_json::{json, Value as JsonValue};
use std::cell::RefCell;
use std::env;
use std::fs;
use std::io::{self, BufRead, Write};
use std::path::{Path, PathBuf};
use std::rc::Rc;
use std::time::{SystemTime, UNIX_EPOCH};

const VERSION: &str = "2.0.0";
const AUTHOR: &str = "Nibir Baruah";
const WATERMARK: &str = "Made By Nibir Baruah";
const MAX_STEPS: usize = 2_000_000;
const MAX_DEPTH: usize = 200;

#[derive(Clone, Debug)]
enum Expr {
    Lit(Value),
    Var(String),
    List(Vec<Expr>),
    Dict(Vec<(Expr, Expr)>),
    Unary(String, Box<Expr>),
    Binary(String, Box<Expr>, Box<Expr>),
    Index(Box<Expr>, Box<Expr>),
    Call(Box<Expr>, Vec<Expr>),
    NamedCall(String, Vec<Expr>),
    Lambda(Vec<String>, Box<Expr>),
    FString(Vec<FPart>),
}
#[derive(Clone, Debug)]
enum FPart {
    Text(String),
    Expr(Expr),
}
#[derive(Clone, Debug)]
enum Stmt {
    At(usize, Box<Stmt>),
    Let(String, Expr),
    Const(String, Expr),
    Assign(Expr, String, Expr),
    Print(Vec<Expr>),
    Input(String, Expr),
    If(Vec<(Expr, Vec<Stmt>)>, Vec<Stmt>),
    While(Expr, Vec<Stmt>),
    For(String, Expr, Vec<Stmt>),
    Repeat(Expr, Vec<Stmt>),
    Break,
    Continue,
    Func(String, Vec<String>, Vec<Stmt>),
    Return(Option<Expr>),
    Throw(Expr),
    Try(Vec<Stmt>, String, Vec<Stmt>),
    Import(Expr),
    Expr(Expr),
}
#[derive(Clone, Debug)]
enum Value {
    Null,
    Bool(bool),
    Num(f64),
    Str(String),
    List(Rc<RefCell<Vec<Value>>>),
    Dict(Rc<RefCell<Vec<(Value, Value)>>>),
    Func(Rc<Function>),
}
#[derive(Clone, Debug)]
struct Function {
    name: String,
    params: Vec<String>,
    body: FunctionBody,
    env: Env,
}
#[derive(Clone, Debug)]
enum FunctionBody {
    Statements(Vec<Stmt>),
    Expression(Expr),
}
#[derive(Clone, Debug)]
struct Frame {
    vars: Vec<(String, Value)>,
    consts: Vec<String>,
    parent: Option<Env>,
}
type Env = Rc<RefCell<Frame>>;
#[derive(Debug)]
struct KError {
    line: usize,
    msg: String,
    kind: &'static str,
}
type KResult<T> = Result<T, KError>;
fn err(line: usize, msg: impl Into<String>) -> KError {
    KError {
        line,
        msg: msg.into(),
        kind: "Runtime",
    }
}
fn syn(line: usize, msg: impl Into<String>) -> KError {
    KError {
        line,
        msg: msg.into(),
        kind: "Syntax",
    }
}
fn env_new(parent: Option<Env>) -> Env {
    Rc::new(RefCell::new(Frame {
        vars: Vec::new(),
        consts: Vec::new(),
        parent,
    }))
}
fn env_find(e: &Env, name: &str) -> Option<(Env, Value)> {
    let b = e.borrow();
    if let Some((_, v)) = b.vars.iter().find(|(k, _)| k == name) {
        return Some((e.clone(), v.clone()));
    }
    let p = b.parent.clone();
    drop(b);
    p.and_then(|p| env_find(&p, name))
}
fn env_set(e: &Env, name: &str, value: Value) {
    let mut b = e.borrow_mut();
    if let Some((_, v)) = b.vars.iter_mut().find(|(k, _)| k == name) {
        *v = value;
    } else {
        b.vars.push((name.to_owned(), value));
    }
}
fn env_is_const(e: &Env, name: &str) -> bool {
    e.borrow().consts.iter().any(|x| x == name)
}
fn truth(v: &Value) -> bool {
    match v {
        Value::Null => false,
        Value::Bool(b) => *b,
        Value::Num(n) => *n != 0.0,
        Value::Str(s) => !s.is_empty(),
        Value::List(x) => !x.borrow().is_empty(),
        Value::Dict(x) => !x.borrow().is_empty(),
        _ => true,
    }
}
fn show(v: &Value, nested: bool) -> String {
    match v {
        Value::Null => "null".into(),
        Value::Bool(b) => b.to_string(),
        Value::Num(n) => number_string(*n),
        Value::Str(s) => {
            if nested {
                format!("\"{}\"", s)
            } else {
                s.clone()
            }
        }
        Value::List(xs) => format!(
            "[{}]",
            xs.borrow()
                .iter()
                .map(|x| show(x, true))
                .collect::<Vec<_>>()
                .join(", ")
        ),
        Value::Dict(m) => format!(
            "{{{}}}",
            m.borrow()
                .iter()
                .map(|(k, v)| format!("{}: {}", show(k, true), show(v, true)))
                .collect::<Vec<_>>()
                .join(", ")
        ),
        Value::Func(f) => format!("<function {}>", f.name),
    }
}
fn number_string(n: f64) -> String {
    if n.is_finite() && n.fract() == 0.0 {
        format!("{:.0}", n)
    } else {
        n.to_string()
    }
}
fn same(a: &Value, b: &Value) -> bool {
    match (a, b) {
        (Value::Null, Value::Null) => true,
        (Value::Bool(x), Value::Bool(y)) => x == y,
        (Value::Num(x), Value::Num(y)) => x == y,
        (Value::Str(x), Value::Str(y)) => x == y,
        (Value::List(x), Value::List(y)) => {
            Rc::ptr_eq(x, y)
                || (x.borrow().len() == y.borrow().len()
                    && x.borrow()
                        .iter()
                        .zip(y.borrow().iter())
                        .all(|(a, b)| same(a, b)))
        }
        (Value::Dict(x), Value::Dict(y)) => {
            Rc::ptr_eq(x, y)
                || (x.borrow().len() == y.borrow().len()
                    && x.borrow().iter().all(|(k, v)| {
                        dict_get(&Value::Dict(y.clone()), k)
                            .map(|z| same(v, &z))
                            .unwrap_or(false)
                    }))
        }
        _ => false,
    }
}
fn scalar_key(v: &Value) -> bool {
    matches!(
        v,
        Value::Null | Value::Bool(_) | Value::Num(_) | Value::Str(_)
    )
}
fn dict_get(d: &Value, key: &Value) -> Option<Value> {
    if let Value::Dict(m) = d {
        m.borrow()
            .iter()
            .find(|(k, _)| same(k, key))
            .map(|(_, v)| v.clone())
    } else {
        None
    }
}
fn dict_put(d: &Value, key: Value, val: Value) {
    if let Value::Dict(m) = d {
        let mut m = m.borrow_mut();
        if let Some((_, v)) = m.iter_mut().find(|(k, _)| same(k, &key)) {
            *v = val
        } else {
            m.push((key, val))
        }
    }
}
fn dict_remove(d: &Value, key: &Value) -> Option<Value> {
    if let Value::Dict(m) = d {
        let mut m = m.borrow_mut();
        let i = m.iter().position(|(k, _)| same(k, key))?;
        Some(m.remove(i).1)
    } else {
        None
    }
}

#[derive(Clone, Debug)]
enum TK {
    Num(f64),
    Str(String),
    FString(String),
    Id(String),
    Op(String),
    Newline,
    Eof,
}
#[derive(Clone, Debug)]
struct Token {
    t: TK,
    line: usize,
}
fn lex(src: &str) -> KResult<Vec<Token>> {
    let mut out = Vec::new();
    for (li, raw) in src.lines().enumerate() {
        let line = li + 1;
        let cs: Vec<char> = raw.chars().collect();
        let mut i = 0;
        while i < cs.len() {
            let c = cs[i];
            if c.is_whitespace() {
                i += 1;
                continue;
            }
            if c == '#' {
                break;
            }
            if c.is_ascii_digit() {
                let st = i;
                i += 1;
                while i < cs.len() && cs[i].is_ascii_digit() {
                    i += 1
                }
                if i + 1 < cs.len() && cs[i] == '.' && cs[i + 1].is_ascii_digit() {
                    i += 1;
                    while i < cs.len() && cs[i].is_ascii_digit() {
                        i += 1
                    }
                }
                let s: String = cs[st..i].iter().collect();
                out.push(Token {
                    t: TK::Num(s.parse().unwrap_or(0.0)),
                    line,
                });
                continue;
            }
            if c == 'f' && i + 1 < cs.len() && cs[i + 1] == '"' {
                i += 2;
                let mut s = String::new();
                let mut closed = false;
                while i < cs.len() {
                    if cs[i] == '"' {
                        closed = true;
                        i += 1;
                        break;
                    }
                    if cs[i] == '\\' && i + 1 < cs.len() {
                        i += 1;
                        s.push(match cs[i] {
                            'n' => '\n',
                            't' => '\t',
                            x => x,
                        });
                        i += 1
                    } else {
                        s.push(cs[i]);
                        i += 1
                    }
                }
                if !closed {
                    return Err(syn(line, "Text is missing its closing quote"));
                }
                out.push(Token {
                    t: TK::FString(s),
                    line,
                });
                continue;
            }
            if c == '"' || c == '\'' {
                let q = c;
                i += 1;
                let mut s = String::new();
                let mut closed = false;
                while i < cs.len() {
                    if cs[i] == q {
                        closed = true;
                        i += 1;
                        break;
                    }
                    if cs[i] == '\\' && i + 1 < cs.len() {
                        i += 1;
                        s.push(match cs[i] {
                            'n' => '\n',
                            't' => '\t',
                            x => x,
                        });
                        i += 1
                    } else {
                        s.push(cs[i]);
                        i += 1
                    }
                }
                if !closed {
                    return Err(syn(line, "Text is missing its closing quote"));
                }
                out.push(Token {
                    t: TK::Str(s),
                    line,
                });
                continue;
            }
            if c.is_ascii_alphabetic() || c == '_' {
                let st = i;
                i += 1;
                while i < cs.len() && (cs[i].is_ascii_alphanumeric() || cs[i] == '_') {
                    i += 1
                }
                out.push(Token {
                    t: TK::Id(cs[st..i].iter().collect()),
                    line,
                });
                continue;
            }
            let two = if i + 1 < cs.len() {
                format!("{}{}", cs[i], cs[i + 1])
            } else {
                String::new()
            };
            if ["==", "!=", "<=", ">=", "->", "//", "+=", "-=", "*=", "/="].contains(&two.as_str())
            {
                out.push(Token {
                    t: TK::Op(two),
                    line,
                });
                i += 2;
                continue;
            }
            if "-+*/%^()<>=,.[]{}:".contains(c) {
                out.push(Token {
                    t: TK::Op(c.to_string()),
                    line,
                });
                i += 1;
                continue;
            }
            return Err(syn(line, format!("Unexpected character '{}'", c)));
        }
        out.push(Token {
            t: TK::Newline,
            line,
        });
    }
    out.push(Token {
        t: TK::Eof,
        line: src.lines().count().max(1),
    });
    Ok(out)
}
fn id_is(t: &Token, s: &str) -> bool {
    matches!(&t.t,TK::Id(x) if x==s)
}
fn op_is(t: &Token, s: &str) -> bool {
    matches!(&t.t,TK::Op(x) if x==s)
}
struct Parser {
    ts: Vec<Token>,
    i: usize,
}
impl Parser {
    fn new(ts: Vec<Token>) -> Self {
        Self { ts, i: 0 }
    }
    fn cur(&self) -> &Token {
        &self.ts[self.i.min(self.ts.len() - 1)]
    }
    fn bump(&mut self) -> Token {
        let t = self.cur().clone();
        if !matches!(t.t, TK::Eof) {
            self.i += 1
        }
        t
    }
    fn eat_op(&mut self, s: &str) -> KResult<()> {
        if op_is(self.cur(), s) {
            self.bump();
            Ok(())
        } else {
            Err(syn(self.cur().line, format!("Expected '{}'", s)))
        }
    }
    fn eat_id(&mut self, s: &str) -> KResult<()> {
        if id_is(self.cur(), s) {
            self.bump();
            Ok(())
        } else {
            Err(syn(self.cur().line, format!("Expected '{}'", s)))
        }
    }
    fn name(&mut self) -> KResult<String> {
        if let TK::Id(n) = self.bump().t {
            if [
                "let", "const", "print", "input", "if", "then", "elif", "else", "end", "while",
                "do", "for", "in", "repeat", "break", "continue", "func", "fn", "return", "try",
                "catch", "throw", "import", "and", "or", "not",
            ]
            .contains(&n.as_str())
                || ["true", "false", "null"].contains(&n.as_str())
            {
                Err(syn(
                    self.cur().line,
                    format!("'{}' is reserved, pick another name", n),
                ))
            } else {
                Ok(n)
            }
        } else {
            Err(syn(self.cur().line, "Expected a name"))
        }
    }
    fn skip_nl(&mut self) {
        while matches!(self.cur().t, TK::Newline) {
            self.bump();
        }
    }
    fn parse(&mut self) -> KResult<Vec<Stmt>> {
        self.parse_block(&[])
    }
    fn parse_block(&mut self, stops: &[&str]) -> KResult<Vec<Stmt>> {
        let mut body = Vec::new();
        self.skip_nl();
        while !matches!(self.cur().t, TK::Eof) && !stops.iter().any(|s| id_is(self.cur(), s)) {
            body.push(self.statement()?);
            self.skip_nl()
        }
        if !stops.is_empty() && matches!(self.cur().t, TK::Eof) {
            return Err(syn(
                self.cur().line,
                format!("Block is never closed (missing 'end')"),
            ));
        }
        Ok(body)
    }
    fn end_line(&mut self) -> KResult<()> {
        if matches!(self.cur().t, TK::Newline | TK::Eof) {
            Ok(())
        } else {
            Err(syn(self.cur().line, "Unexpected tokens after statement"))
        }
    }
    fn statement(&mut self) -> KResult<Stmt> {
        let line = self.cur().line;
        let inner = self.statement_inner()?;
        Ok(Stmt::At(line, Box::new(inner)))
    }
    fn statement_inner(&mut self) -> KResult<Stmt> {
        let line = self.cur().line;
        if id_is(self.cur(), "let") || id_is(self.cur(), "const") {
            let is_const = id_is(self.cur(), "const");
            self.bump();
            let n = self.name()?;
            self.eat_op("=")?;
            let e = self.expr(0)?;
            self.end_line()?;
            return Ok(if is_const {
                Stmt::Const(n, e)
            } else {
                Stmt::Let(n, e)
            });
        }
        if id_is(self.cur(), "print") {
            self.bump();
            let mut a = Vec::new();
            if !matches!(self.cur().t, TK::Newline | TK::Eof) {
                a.push(self.expr(0)?);
                while op_is(self.cur(), ",") {
                    self.bump();
                    a.push(self.expr(0)?);
                }
            }
            self.end_line()?;
            return Ok(Stmt::Print(a));
        }
        if id_is(self.cur(), "input") {
            self.bump();
            let n = self.name()?;
            let p = if matches!(self.cur().t, TK::Newline | TK::Eof) {
                Expr::Lit(Value::Str(String::new()))
            } else {
                self.expr(0)?
            };
            self.end_line()?;
            return Ok(Stmt::Input(n, p));
        }
        if id_is(self.cur(), "break") {
            self.bump();
            self.end_line()?;
            return Ok(Stmt::Break);
        }
        if id_is(self.cur(), "continue") {
            self.bump();
            self.end_line()?;
            return Ok(Stmt::Continue);
        }
        if id_is(self.cur(), "return") {
            self.bump();
            let e = if matches!(self.cur().t, TK::Newline | TK::Eof) {
                None
            } else {
                Some(self.expr(0)?)
            };
            self.end_line()?;
            return Ok(Stmt::Return(e));
        }
        if id_is(self.cur(), "throw") {
            self.bump();
            let e = self.expr(0)?;
            self.end_line()?;
            return Ok(Stmt::Throw(e));
        }
        if id_is(self.cur(), "import") {
            self.bump();
            let e = self.expr(0)?;
            self.end_line()?;
            return Ok(Stmt::Import(e));
        }
        if id_is(self.cur(), "if") {
            return self.if_statement();
        }
        if id_is(self.cur(), "while") {
            self.bump();
            let c = self.expr(0)?;
            self.eat_id("do")?;
            self.end_line()?;
            self.skip_nl();
            let b = self.parse_block(&["end"])?;
            self.eat_id("end")?;
            self.end_line()?;
            return Ok(Stmt::While(c, b));
        }
        if id_is(self.cur(), "for") {
            self.bump();
            let n = self.name()?;
            self.eat_id("in")?;
            let it = self.expr(0)?;
            self.eat_id("do")?;
            self.end_line()?;
            self.skip_nl();
            let b = self.parse_block(&["end"])?;
            self.eat_id("end")?;
            self.end_line()?;
            return Ok(Stmt::For(n, it, b));
        }
        if id_is(self.cur(), "repeat") {
            self.bump();
            let e = self.expr(0)?;
            self.eat_id("do")?;
            self.end_line()?;
            self.skip_nl();
            let b = self.parse_block(&["end"])?;
            self.eat_id("end")?;
            self.end_line()?;
            return Ok(Stmt::Repeat(e, b));
        }
        if id_is(self.cur(), "func") {
            self.bump();
            let n = self.name()?;
            let p = self.params()?;
            self.end_line()?;
            self.skip_nl();
            let b = self.parse_block(&["end"])?;
            self.eat_id("end")?;
            self.end_line()?;
            return Ok(Stmt::Func(n, p, b));
        }
        if id_is(self.cur(), "try") {
            self.bump();
            self.end_line()?;
            self.skip_nl();
            let b = self.parse_block(&["catch"])?;
            self.eat_id("catch")?;
            let n = self.name()?;
            self.end_line()?;
            self.skip_nl();
            let cb = self.parse_block(&["end"])?;
            self.eat_id("end")?;
            self.end_line()?;
            return Ok(Stmt::Try(b, n, cb));
        }
        if matches!(self.cur().t, TK::Eof) {
            return Err(syn(line, "Expected a statement"));
        }
        let lhs = self.expr(0)?;
        if let TK::Op(op) = &self.cur().t {
            if ["=", "+=", "-=", "*=", "/="].contains(&op.as_str()) {
                let op = op.clone();
                self.bump();
                let rhs = self.expr(0)?;
                self.end_line()?;
                return Ok(Stmt::Assign(lhs, op, rhs));
            }
        }
        self.end_line()?;
        Ok(Stmt::Expr(lhs))
    }
    fn params(&mut self) -> KResult<Vec<String>> {
        self.eat_op("(")?;
        let mut p = Vec::new();
        if !op_is(self.cur(), ")") {
            p.push(self.name()?);
            while op_is(self.cur(), ",") {
                self.bump();
                p.push(self.name()?);
            }
        }
        self.eat_op(")")?;
        Ok(p)
    }
    fn inline_statement(&mut self) -> KResult<Stmt> {
        if id_is(self.cur(), "print") {
            self.bump();
            let mut a = Vec::new();
            if !id_is(self.cur(), "end") {
                a.push(self.expr(0)?);
                while op_is(self.cur(), ",") {
                    self.bump();
                    a.push(self.expr(0)?);
                }
            }
            return Ok(Stmt::Print(a));
        }
        if id_is(self.cur(), "throw") {
            self.bump();
            return Ok(Stmt::Throw(self.expr(0)?));
        }
        if id_is(self.cur(), "break") {
            self.bump();
            return Ok(Stmt::Break);
        }
        if id_is(self.cur(), "continue") {
            self.bump();
            return Ok(Stmt::Continue);
        }
        let lhs = self.expr(0)?;
        if let TK::Op(op) = &self.cur().t {
            if ["=", "+=", "-=", "*=", "/="].contains(&op.as_str()) {
                let op = op.clone();
                self.bump();
                return Ok(Stmt::Assign(lhs, op, self.expr(0)?));
            }
        }
        Ok(Stmt::Expr(lhs))
    }
    fn if_statement(&mut self) -> KResult<Stmt> {
        self.eat_id("if")?;
        let cond = self.expr(0)?;
        self.eat_id("then")?;
        if !matches!(self.cur().t, TK::Newline | TK::Eof) {
            let body = vec![self.inline_statement()?];
            self.eat_id("end")?;
            self.end_line()?;
            return Ok(Stmt::If(vec![(cond, body)], Vec::new()));
        }
        self.end_line()?;
        self.skip_nl();
        let body = self.parse_block(&["elif", "else", "end"])?;
        let mut branches = vec![(cond, body)];
        let mut other = Vec::new();
        while id_is(self.cur(), "elif") {
            self.bump();
            let c = self.expr(0)?;
            self.eat_id("then")?;
            self.end_line()?;
            self.skip_nl();
            let b = self.parse_block(&["elif", "else", "end"])?;
            branches.push((c, b));
        }
        if id_is(self.cur(), "else") {
            self.bump();
            self.end_line()?;
            self.skip_nl();
            other = self.parse_block(&["end"])?;
        }
        self.eat_id("end")?;
        self.end_line()?;
        Ok(Stmt::If(branches, other))
    }
    fn expr(&mut self, min: u8) -> KResult<Expr> {
        let mut left = self.prefix()?;
        loop {
            if op_is(self.cur(), "[") && 9 >= min {
                self.bump();
                let idx = self.expr(0)?;
                self.eat_op("]")?;
                left = Expr::Index(Box::new(left), Box::new(idx));
                continue;
            }
            if op_is(self.cur(), ".") && 9 >= min {
                self.bump();
                let n = self.name()?;
                left = Expr::Index(Box::new(left), Box::new(Expr::Lit(Value::Str(n))));
                continue;
            }
            if op_is(self.cur(), "(") && 9 >= min {
                self.bump();
                let args = self.args_after_open()?;
                left = match left {
                    Expr::Var(n) => Expr::NamedCall(n, args),
                    x => Expr::Call(Box::new(x), args),
                };
                continue;
            }
            let op = match &self.cur().t {
                TK::Op(o) => o.clone(),
                TK::Id(o) if ["and", "or", "in"].contains(&o.as_str()) => o.clone(),
                _ => break,
            };
            let prec = match op.as_str() {
                "or" => 1,
                "and" => 2,
                "==" | "!=" | "<" | ">" | "<=" | ">=" | "in" => 3,
                "+" | "-" => 4,
                "*" | "/" | "//" | "%" => 5,
                "^" => 6,
                _ => 0,
            };
            if prec < min || prec == 0 {
                break;
            }
            self.bump();
            let rhs = self.expr(if op == "^" { prec } else { prec + 1 })?;
            left = Expr::Binary(op, Box::new(left), Box::new(rhs));
        }
        Ok(left)
    }
    fn args_after_open(&mut self) -> KResult<Vec<Expr>> {
        let mut a = Vec::new();
        if !op_is(self.cur(), ")") {
            a.push(self.expr(0)?);
            while op_is(self.cur(), ",") {
                self.bump();
                if op_is(self.cur(), ")") {
                    break;
                }
                a.push(self.expr(0)?);
            }
        }
        self.eat_op(")")?;
        Ok(a)
    }
    fn prefix(&mut self) -> KResult<Expr> {
        let t = self.bump();
        match t.t {
            TK::Num(n) => Ok(Expr::Lit(Value::Num(n))),
            TK::Str(s) => Ok(Expr::Lit(Value::Str(s))),
            TK::FString(s) => Ok(Expr::FString(parse_fstring(&s, t.line)?)),
            TK::Id(n) if n == "true" => Ok(Expr::Lit(Value::Bool(true))),
            TK::Id(n) if n == "false" => Ok(Expr::Lit(Value::Bool(false))),
            TK::Id(n) if n == "null" => Ok(Expr::Lit(Value::Null)),
            TK::Id(n) if n == "not" => Ok(Expr::Unary(n, Box::new(self.expr(3)?))),
            TK::Op(o) if o == "-" => Ok(Expr::Unary(o, Box::new(self.expr(6)?))),
            TK::Op(o) if o == "(" => {
                let e = self.expr(0)?;
                self.eat_op(")")?;
                Ok(e)
            }
            TK::Op(o) if o == "[" => {
                let mut a = Vec::new();
                if !op_is(self.cur(), "]") {
                    a.push(self.expr(0)?);
                    while op_is(self.cur(), ",") {
                        self.bump();
                        if op_is(self.cur(), "]") {
                            break;
                        }
                        a.push(self.expr(0)?);
                    }
                }
                self.eat_op("]")?;
                Ok(Expr::List(a))
            }
            TK::Op(o) if o == "{" => {
                let mut a = Vec::new();
                if !op_is(self.cur(), "}") {
                    loop {
                        let k = self.expr(0)?;
                        self.eat_op(":")?;
                        let v = self.expr(0)?;
                        a.push((k, v));
                        if op_is(self.cur(), ",") {
                            self.bump();
                            if op_is(self.cur(), "}") {
                                break;
                            }
                        } else {
                            break;
                        }
                    }
                }
                self.eat_op("}")?;
                Ok(Expr::Dict(a))
            }
            TK::Id(n) if n == "fn" => {
                let p = self.params()?;
                self.eat_op("->")?;
                Ok(Expr::Lambda(p, Box::new(self.expr(0)?)))
            }
            TK::Id(n) => Ok(Expr::Var(n)),
            x => Err(syn(t.line, format!("Expected a value, found {:?}", x))),
        }
    }
}
fn parse_fstring(s: &str, line: usize) -> KResult<Vec<FPart>> {
    let mut out = Vec::new();
    let mut i = 0;
    while let Some(rel) = s[i..].find('{') {
        let st = i + rel;
        if st > i {
            out.push(FPart::Text(s[i..st].to_owned()))
        }
        let after = st + 1;
        let end = s[after..]
            .find('}')
            .map(|x| after + x)
            .ok_or_else(|| syn(line, "Unclosed { in f-text"))?;
        let inner = s[after..end].trim();
        if inner.is_empty() {
            return Err(syn(line, "Empty { } inside f-text"));
        }
        let mut p = Parser::new(lex(inner)?);
        let e = p.expr(0)?;
        out.push(FPart::Expr(e));
        i = end + 1;
    }
    if i < s.len() {
        out.push(FPart::Text(s[i..].to_owned()))
    }
    Ok(out)
}

struct Interpreter {
    global: Env,
    funcs: Vec<(String, Vec<String>, Vec<Stmt>)>,
    steps: usize,
    depth: usize,
    base: PathBuf,
    imported: Vec<PathBuf>,
    source: Vec<String>,
    cur_line: usize,
}
#[derive(Debug)]
enum Flow {
    Error(KError),
    Return(Value),
    Break,
    Continue,
}
impl From<KError> for Flow {
    fn from(e: KError) -> Self {
        Flow::Error(e)
    }
}
type FlowResult<T> = Result<T, Flow>;
impl Interpreter {
    fn new(base: PathBuf, main: Option<PathBuf>, source: Vec<String>) -> Self {
        let e = env_new(None);
        env_set(&e, "PI", Value::Num(std::f64::consts::PI));
        env_set(&e, "E", Value::Num(std::f64::consts::E));
        e.borrow_mut().consts.extend(["PI".into(), "E".into()]);
        Self {
            global: e,
            funcs: Vec::new(),
            steps: 0,
            depth: 0,
            base,
            imported: main.into_iter().collect(),
            source,
            cur_line: 1,
        }
    }
    fn step(&mut self, line: usize) -> FlowResult<()> {
        self.steps += 1;
        if self.steps > MAX_STEPS {
            return Err(Flow::Error(err(
                line,
                "Program ran too long - is there an infinite loop?",
            )));
        }
        Ok(())
    }
    fn run(&mut self, ss: &[Stmt]) -> FlowResult<()> {
        for s in ss {
            let s = if let Stmt::At(_, inner) = s {
                inner.as_ref()
            } else {
                s
            };
            if let Stmt::Func(n, p, b) = s {
                self.put_func(n, p.clone(), b.clone())
            }
        }
        self.block(ss, self.global.clone())
    }
    fn put_func(&mut self, n: &str, p: Vec<String>, b: Vec<Stmt>) {
        if let Some(x) = self.funcs.iter_mut().find(|x| x.0 == n) {
            x.1 = p;
            x.2 = b
        } else {
            self.funcs.push((n.to_owned(), p, b))
        }
    }
    fn block(&mut self, ss: &[Stmt], e: Env) -> FlowResult<()> {
        for s in ss {
            if let Stmt::At(line, _) = s {
                self.cur_line = *line;
            }
            self.step(self.cur_line)?;
            self.exec(s, &e)?;
        }
        Ok(())
    }
    fn exec(&mut self, s: &Stmt, e: &Env) -> FlowResult<()> {
        if let Stmt::At(line, inner) = s {
            self.cur_line = *line;
            return self.exec(inner, e);
        }
        match s {
            Stmt::Let(n, x) => {
                if env_is_const(e, n) {
                    return Err(Flow::Error(err(
                        self.cur_line,
                        format!("'{}' is a constant and can't be changed", n),
                    )));
                }
                let v = self.eval(x, e)?;
                env_set(e, n, v);
            }
            Stmt::Const(n, x) => {
                if env_find(e, n).is_some() {
                    return Err(Flow::Error(err(
                        self.cur_line,
                        format!("'{}' already exists in this scope", n),
                    )));
                }
                let v = self.eval(x, e)?;
                env_set(e, n, v);
                e.borrow_mut().consts.push(n.clone());
            }
            Stmt::Assign(target, op, rhs) => {
                let v = self.eval(rhs, e)?;
                match target {
                    Expr::Var(n) => {
                        let Some((owner, old)) = env_find(e, n) else {
                            return Err(Flow::Error(err(self.cur_line,format!("Variable '{}' doesn't exist yet - create it with 'let {} = ...'",n,n))));
                        };
                        if env_is_const(&owner, n) {
                            return Err(Flow::Error(err(
                                self.cur_line,
                                format!("'{}' is a constant and can't be changed", n),
                            )));
                        }
                        let v = if op == "=" {
                            v
                        } else {
                            self.binary(&op[..1], old, v, self.cur_line)
                                .map_err(Flow::Error)?
                        };
                        env_set(&owner, n, v);
                    }
                    Expr::Index(c, i) => {
                        let cont = self.eval(c, e)?;
                        let key = self.eval(i, e)?;
                        if let Value::Dict(_) = cont {
                            let v = if op == "=" {
                                v
                            } else {
                                let old = dict_get(&cont, &key).ok_or_else(|| {
                                    Flow::Error(err(self.cur_line, "Dictionary key not found"))
                                })?;
                                self.binary(&op[..1], old, v, self.cur_line)
                                    .map_err(Flow::Error)?
                            };
                            dict_put(&cont, key, v)
                        } else if let Value::List(xs) = cont {
                            let ix = self
                                .to_index(&key, xs.borrow().len(), self.cur_line)
                                .map_err(Flow::Error)?;
                            let val = if op == "=" {
                                v
                            } else {
                                self.binary(&op[..1], xs.borrow()[ix].clone(), v, self.cur_line)
                                    .map_err(Flow::Error)?
                            };
                            xs.borrow_mut()[ix] = val;
                        } else {
                            return Err(Flow::Error(err(
                                self.cur_line,
                                "Only lists and dictionaries can be assigned by position",
                            )));
                        }
                    }
                    _ => {
                        return Err(Flow::Error(err(
                            self.cur_line,
                            "You can only assign to a variable or collection item",
                        )))
                    }
                }
            }
            Stmt::Print(xs) => {
                let mut o = Vec::new();
                for x in xs {
                    o.push(show(&self.eval(x, e)?, false))
                }
                println!("{}", o.join(" "));
            }
            Stmt::Input(n, p) => {
                print!("{}", show(&self.eval(p, e)?, false));
                let _ = io::stdout().flush();
                let mut s = String::new();
                io::stdin()
                    .read_line(&mut s)
                    .map_err(|x| Flow::Error(err(self.cur_line, x.to_string())))?;
                let s = s.trim_end_matches(['\r', '\n']).to_string();
                let v = s.parse::<f64>().map(Value::Num).unwrap_or(Value::Str(s));
                env_set(e, n, v);
            }
            Stmt::If(bs, other) => {
                let mut ran = false;
                for (c, b) in bs {
                    if truth(&self.eval(c, e)?) {
                        self.block(b, env_new(Some(e.clone())))?;
                        ran = true;
                        break;
                    }
                }
                if !ran {
                    self.block(other, env_new(Some(e.clone())))?
                }
            }
            Stmt::While(c, b) => {
                while truth(&self.eval(c, e)?) {
                    self.step(self.cur_line)?;
                    match self.block(b, env_new(Some(e.clone()))) {
                        Ok(()) => (),
                        Err(Flow::Break) => break,
                        Err(Flow::Continue) => continue,
                        Err(x) => return Err(x),
                    }
                }
            }
            Stmt::For(n, it, b) => {
                let v = self.eval(it, e)?;
                let items = match v {
                    Value::List(x) => x.borrow().clone(),
                    Value::Str(s) => s.chars().map(|c| Value::Str(c.to_string())).collect(),
                    Value::Dict(d) => d.borrow().iter().map(|(k, _)| k.clone()).collect(),
                    _ => {
                        return Err(Flow::Error(err(
                            self.cur_line,
                            "for needs a list, text, dictionary or range(...)",
                        )))
                    }
                };
                for x in items {
                    self.step(self.cur_line)?;
                    let child = env_new(Some(e.clone()));
                    env_set(&child, n, x);
                    match self.block(b, child) {
                        Ok(()) => (),
                        Err(Flow::Break) => break,
                        Err(Flow::Continue) => continue,
                        Err(x) => return Err(x),
                    }
                }
            }
            Stmt::Repeat(x, b) => {
                let n = self.eval(x, e)?;
                let Value::Num(n) = n else {
                    return Err(Flow::Error(err(
                        self.cur_line,
                        "repeat needs a whole number",
                    )));
                };
                if n < 0.0 || n.fract() != 0.0 || n > 1_000_000.0 {
                    return Err(Flow::Error(err(
                        self.cur_line,
                        "repeat needs a whole number of times (0 or more)",
                    )));
                }
                for _ in 0..n as usize {
                    self.step(self.cur_line)?;
                    match self.block(b, env_new(Some(e.clone()))) {
                        Ok(()) => (),
                        Err(Flow::Break) => break,
                        Err(Flow::Continue) => continue,
                        Err(x) => return Err(x),
                    }
                }
            }
            Stmt::Break => return Err(Flow::Break),
            Stmt::Continue => return Err(Flow::Continue),
            Stmt::Func(n, p, b) => self.put_func(n, p.clone(), b.clone()),
            Stmt::Return(x) => {
                return Err(Flow::Return(if let Some(x) = x {
                    self.eval(x, e)?
                } else {
                    Value::Null
                }))
            }
            Stmt::Throw(x) => {
                return Err(Flow::Error(KError {
                    line: self.cur_line,
                    msg: show(&self.eval(x, e)?, false),
                    kind: "Thrown",
                }))
            }
            Stmt::Try(b, n, cb) => match self.block(b, env_new(Some(e.clone()))) {
                Ok(()) => (),
                Err(Flow::Error(x)) => {
                    let child = env_new(Some(e.clone()));
                    env_set(&child, n, Value::Str(x.msg));
                    self.block(cb, child)?
                }
                Err(x) => return Err(x),
            },
            Stmt::Import(x) => {
                let p = self.eval(x, e)?;
                self.import_file(p).map_err(Flow::Error)?;
            }
            Stmt::Expr(x) => {
                self.eval(x, e)?;
            }
            Stmt::At(_, _) => unreachable!("statement wrapper is handled before dispatch"),
        }
        Ok(())
    }
    fn eval(&mut self, x: &Expr, e: &Env) -> KResult<Value> {
        match x {
            Expr::Lit(v) => Ok(v.clone()),
            Expr::Var(n) => {
                if let Some((_, v)) = env_find(e, n) {
                    Ok(v)
                } else if let Some((_, p, b)) = self.funcs.iter().find(|x| &x.0 == n).cloned() {
                    Ok(Value::Func(Rc::new(Function {
                        name: n.clone(),
                        params: p,
                        body: FunctionBody::Statements(b),
                        env: self.global.clone(),
                    })))
                } else {
                    Err(err(self.cur_line, format!("Unknown variable '{}'", n)))
                }
            }
            Expr::List(a) => Ok(Value::List(Rc::new(RefCell::new(
                a.iter()
                    .map(|x| self.eval(x, e))
                    .collect::<KResult<Vec<_>>>()?,
            )))),
            Expr::Dict(a) => {
                let d = Value::Dict(Rc::new(RefCell::new(Vec::new())));
                for (k, v) in a {
                    let key = self.eval(k, e)?;
                    if !scalar_key(&key) {
                        return Err(err(
                            self.cur_line,
                            "Dictionary keys must be text or numbers",
                        ));
                    }
                    let val = self.eval(v, e)?;
                    dict_put(&d, key, val)
                }
                Ok(d)
            }
            Expr::Unary(op, a) => {
                let v = self.eval(a, e)?;
                if op == "not" {
                    Ok(Value::Bool(!truth(&v)))
                } else {
                    let n = self.num(&v, self.cur_line)?;
                    Ok(Value::Num(-n))
                }
            }
            Expr::Binary(op, a, b) => {
                let l = self.eval(a, e)?;
                if op == "and" {
                    return if truth(&l) { self.eval(b, e) } else { Ok(l) };
                }
                if op == "or" {
                    return if truth(&l) { Ok(l) } else { self.eval(b, e) };
                }
                let r = self.eval(b, e)?;
                self.binary(op, l, r, self.cur_line)
            }
            Expr::Index(c, i) => {
                let c = self.eval(c, e)?;
                let i = self.eval(i, e)?;
                match c {
                    Value::Dict(_) => dict_get(&c, &i).ok_or_else(|| {
                        err(self.cur_line, format!("Key {} not found", show(&i, false)))
                    }),
                    Value::List(xs) => {
                        let ix = self.to_index(&i, xs.borrow().len(), self.cur_line)?;
                        Ok(xs.borrow()[ix].clone())
                    }
                    Value::Str(s) => {
                        let cs: Vec<char> = s.chars().collect();
                        let ix = self.to_index(&i, cs.len(), self.cur_line)?;
                        Ok(Value::Str(cs[ix].to_string()))
                    }
                    _ => Err(err(
                        self.cur_line,
                        "Only lists, dictionaries and text can use [ ]",
                    )),
                }
            }
            Expr::Call(f, a) => {
                let f = self.eval(f, e)?;
                let args = a
                    .iter()
                    .map(|x| self.eval(x, e))
                    .collect::<KResult<Vec<_>>>()?;
                self.call_value(f, args, self.cur_line)
            }
            Expr::NamedCall(n, a) => {
                let args = a
                    .iter()
                    .map(|x| self.eval(x, e))
                    .collect::<KResult<Vec<_>>>()?;
                if let Some((_, v)) = env_find(e, n) {
                    if matches!(v, Value::Func(_)) {
                        return self.call_value(v, args, self.cur_line);
                    } else {
                        return Err(err(
                            self.cur_line,
                            format!("'{}' holds {}, not a function", n, show(&v, false)),
                        ));
                    }
                }
                if let Some((_, p, b)) = self.funcs.iter().find(|x| &x.0 == n).cloned() {
                    let f = Value::Func(Rc::new(Function {
                        name: n.clone(),
                        params: p,
                        body: FunctionBody::Statements(b),
                        env: self.global.clone(),
                    }));
                    return self.call_value(f, args, self.cur_line);
                }
                self.builtin(n, args, self.cur_line)
            }
            Expr::Lambda(p, b) => Ok(Value::Func(Rc::new(Function {
                name: "lambda".into(),
                params: p.clone(),
                body: FunctionBody::Expression((**b).clone()),
                env: e.clone(),
            }))),
            Expr::FString(parts) => {
                let mut s = String::new();
                for p in parts {
                    match p {
                        FPart::Text(t) => s.push_str(t),
                        FPart::Expr(x) => s.push_str(&show(&self.eval(x, e)?, false)),
                    }
                }
                Ok(Value::Str(s))
            }
        }
    }
    fn call_value(&mut self, f: Value, args: Vec<Value>, line: usize) -> KResult<Value> {
        let Value::Func(f) = f else {
            return Err(err(line, format!("{} is not a function", show(&f, false))));
        };
        if args.len() != f.params.len() {
            return Err(err(
                line,
                format!(
                    "'{}' needs {} argument(s) but got {}",
                    f.name,
                    f.params.len(),
                    args.len()
                ),
            ));
        }
        if self.depth >= MAX_DEPTH {
            return Err(err(
                line,
                "Too many nested calls - is a function calling itself forever?",
            ));
        }
        let child = env_new(Some(f.env.clone()));
        for (n, v) in f.params.iter().zip(args) {
            env_set(&child, n, v)
        }
        self.depth += 1;
        let result = match &f.body {
            FunctionBody::Expression(x) => self.eval(x, &child),
            FunctionBody::Statements(b) => match self.block(b, child) {
                Ok(()) => Ok(Value::Null),
                Err(Flow::Return(v)) => Ok(v),
                Err(Flow::Error(e)) => Err(e),
                Err(Flow::Break) => Err(err(line, "break used outside a loop")),
                Err(Flow::Continue) => Err(err(line, "continue used outside a loop")),
            },
        };
        self.depth -= 1;
        result
    }
    fn num(&self, v: &Value, line: usize) -> KResult<f64> {
        match v {
            Value::Num(n) => Ok(*n),
            Value::Str(s) => s
                .parse()
                .map_err(|_| err(line, format!("can't turn {} into a number", show(v, false)))),
            Value::Bool(b) => Ok(if *b { 1.0 } else { 0.0 }),
            _ => Err(err(
                line,
                format!("expected a number, got {}", show(v, false)),
            )),
        }
    }
    fn to_index(&self, v: &Value, len: usize, line: usize) -> KResult<usize> {
        let n = self.num(v, line)?;
        if n.fract() != 0.0 {
            return Err(err(line, "A position must be a whole number"));
        }
        let i = n as isize;
        let i = if i < 0 { len as isize + i } else { i };
        if i < 0 || i >= len as isize {
            return Err(err(
                line,
                format!("Position {} is out of range (this has {} item(s))", n, len),
            ));
        }
        Ok(i as usize)
    }
    fn binary(&self, op: &str, l: Value, r: Value, line: usize) -> KResult<Value> {
        use Value::*;
        match op {
            "==" => Ok(Bool(same(&l, &r))),
            "!=" => Ok(Bool(!same(&l, &r))),
            "+" => match (&l, &r) {
                (Str(_), _) | (_, Str(_)) => {
                    Ok(Str(format!("{}{}", show(&l, false), show(&r, false))))
                }
                (List(a), List(b)) => Ok(List(Rc::new(RefCell::new(
                    a.borrow()
                        .iter()
                        .chain(b.borrow().iter())
                        .cloned()
                        .collect(),
                )))),
                _ => Ok(Num(self.num(&l, line)? + self.num(&r, line)?)),
            },
            "*" => match (&l, &r) {
                (Str(s), Num(n)) | (Num(n), Str(s)) if *n >= 0.0 && *n < 1_000_000.0 => {
                    Ok(Str(s.repeat(*n as usize)))
                }
                (List(a), Num(n)) | (Num(n), List(a)) if *n >= 0.0 && *n < 1_000_000.0 => {
                    Ok(List(Rc::new(RefCell::new(
                        a.borrow()
                            .iter()
                            .cloned()
                            .cycle()
                            .take(a.borrow().len() * (*n as usize))
                            .collect(),
                    ))))
                }
                _ => Ok(Num(self.num(&l, line)? * self.num(&r, line)?)),
            },
            "-" => Ok(Num(self.num(&l, line)? - self.num(&r, line)?)),
            "/" | "//" | "%" | "^" => {
                let a = self.num(&l, line)?;
                let b = self.num(&r, line)?;
                if b == 0.0 && op != "^" {
                    return Err(err(line, "Can't divide by zero"));
                }
                Ok(Num(match op {
                    "/" => a / b,
                    "//" => (a / b).floor(),
                    "%" => a % b,
                    _ => a.powf(b),
                }))
            }
            "<" | ">" | "<=" | ">=" => {
                let yes = match (&l, &r) {
                    (Num(a), Num(b)) => match op {
                        "<" => a < b,
                        ">" => a > b,
                        "<=" => a <= b,
                        _ => a >= b,
                    },
                    (Str(a), Str(b)) => match op {
                        "<" => a < b,
                        ">" => a > b,
                        "<=" => a <= b,
                        _ => a >= b,
                    },
                    _ => return Err(err(line, "Can only compare two numbers or two texts")),
                };
                Ok(Bool(yes))
            }
            "in" => Ok(Bool(match r {
                List(a) => a.borrow().iter().any(|x| same(x, &l)),
                Dict(_) => dict_get(&r, &l).is_some(),
                Str(s) => match l {
                    Str(x) => s.contains(&x),
                    _ => false,
                },
                _ => {
                    return Err(err(
                        line,
                        "'in' needs a list, a dictionary, or text on both sides",
                    ))
                }
            })),
            _ => Err(err(line, format!("unknown operator {}", op))),
        }
    }
    fn builtin(&mut self, n: &str, a: Vec<Value>, line: usize) -> KResult<Value> {
        let need = |min: usize, max: usize| -> KResult<()> {
            if a.len() < min || a.len() > max {
                Err(err(
                    line,
                    format!("{}() got the wrong number of arguments", n),
                ))
            } else {
                Ok(())
            }
        };
        let num = |i: usize| self.num(a.get(i).unwrap_or(&Value::Null), line);
        let text = |i: usize| show(a.get(i).unwrap_or(&Value::Null), false);
        let seq = |i: usize| -> KResult<Vec<Value>> {
            match a.get(i) {
                Some(Value::List(x)) => Ok(x.borrow().clone()),
                Some(Value::Str(s)) => Ok(s.chars().map(|c| Value::Str(c.to_string())).collect()),
                Some(Value::Dict(d)) => Ok(d.borrow().iter().map(|(k, _)| k.clone()).collect()),
                _ => Err(err(line, format!("{}() needs a list or text", n))),
            }
        };
        match n {
            "about" => {
                need(0, 0)?;
                Ok(Value::Str(WATERMARK.into()))
            }
            "len" => {
                need(1, 1)?;
                Ok(Value::Num(
                    (match &a[0] {
                        Value::Str(s) => s.chars().count(),
                        Value::List(x) => x.borrow().len(),
                        Value::Dict(x) => x.borrow().len(),
                        _ => return Err(err(line, "len() needs text, a list, or a dictionary")),
                    }) as f64,
                ))
            }
            "str" => {
                need(1, 1)?;
                Ok(Value::Str(show(&a[0], false)))
            }
            "num" | "int" => {
                need(1, 1)?;
                let v = num(0)?;
                Ok(Value::Num(if n == "int" { v.trunc() } else { v }))
            }
            "type" => {
                need(1, 1)?;
                Ok(Value::Str(
                    match a[0] {
                        Value::Null => "null",
                        Value::Bool(_) => "bool",
                        Value::Num(_) => "number",
                        Value::Str(_) => "text",
                        Value::List(_) => "list",
                        Value::Dict(_) => "dict",
                        Value::Func(_) => "function",
                    }
                    .into(),
                ))
            }
            "upper" | "lower" | "title" | "trim" => {
                need(1, 1)?;
                let s = text(0);
                Ok(Value::Str(match n {
                    "upper" => s.to_uppercase(),
                    "lower" => s.to_lowercase(),
                    "trim" => s.trim().into(),
                    _ => s
                        .split_whitespace()
                        .map(|w| {
                            let mut c = w.chars();
                            c.next()
                                .map(|x| x.to_uppercase().to_string() + c.as_str())
                                .unwrap_or_default()
                        })
                        .collect::<Vec<_>>()
                        .join(" "),
                }))
            }
            "abs" | "floor" | "ceil" | "round" | "sqrt" | "sin" | "cos" | "tan" | "log" | "exp" => {
                need(1, if n == "round" { 2 } else { 1 })?;
                let x = num(0)?;
                let v = match n {
                    "abs" => x.abs(),
                    "floor" => x.floor(),
                    "ceil" => x.ceil(),
                    "round" => {
                        if a.len() > 1 {
                            let p = 10f64.powf(num(1)?);
                            (x * p).round() / p
                        } else {
                            x.round()
                        }
                    }
                    "sqrt" => x.sqrt(),
                    "sin" => x.sin(),
                    "cos" => x.cos(),
                    "tan" => x.tan(),
                    "log" => x.ln(),
                    _ => x.exp(),
                };
                Ok(Value::Num(v))
            }
            "min" | "max" | "sum" => {
                need(1, 1)?;
                let xs = match &a[0] {
                    Value::List(l) => l.borrow().clone(),
                    v => vec![v.clone()],
                };
                let ns = xs
                    .iter()
                    .map(|v| self.num(v, line))
                    .collect::<KResult<Vec<_>>>()?;
                Ok(Value::Num(if n == "sum" {
                    ns.iter().sum()
                } else if n == "min" {
                    ns.iter().copied().fold(f64::INFINITY, f64::min)
                } else {
                    ns.iter().copied().fold(f64::NEG_INFINITY, f64::max)
                }))
            }
            "range" => {
                need(1, 3)?;
                let (start, end, step) = if a.len() == 1 {
                    (0.0, num(0)?, 1.0)
                } else if a.len() == 2 {
                    (num(0)?, num(1)?, 1.0)
                } else {
                    (num(0)?, num(1)?, num(2)?)
                };
                if step == 0.0 {
                    return Err(err(line, "range() step cannot be zero"));
                }
                let mut v = Vec::new();
                let mut x = start;
                while if step > 0.0 { x < end } else { x > end } {
                    if v.len() >= 1_000_000 {
                        return Err(err(line, "range is too big"));
                    }
                    v.push(Value::Num(x));
                    x += step;
                }
                Ok(Value::List(Rc::new(RefCell::new(v))))
            }
            "push" => {
                need(2, 2)?;
                if let Value::List(x) = &a[0] {
                    x.borrow_mut().push(a[1].clone());
                    Ok(Value::Null)
                } else {
                    Err(err(line, "push() needs a list"))
                }
            }
            "pop" => {
                need(1, 1)?;
                if let Value::List(x) = &a[0] {
                    x.borrow_mut()
                        .pop()
                        .ok_or_else(|| err(line, "pop() can't use an empty list"))
                } else {
                    Err(err(line, "pop() needs a list"))
                }
            }
            "reverse" => {
                need(1, 1)?;
                let mut x = seq(0)?;
                x.reverse();
                Ok(Value::List(Rc::new(RefCell::new(x))))
            }
            "enumerate" => {
                need(1, 1)?;
                let xs = seq(0)?;
                Ok(Value::List(Rc::new(RefCell::new(
                    xs.into_iter()
                        .enumerate()
                        .map(|(i, x)| {
                            Value::List(Rc::new(RefCell::new(vec![Value::Num(i as f64), x])))
                        })
                        .collect(),
                ))))
            }
            "zip" => {
                need(2, 2)?;
                let left = seq(0)?;
                let right = seq(1)?;
                Ok(Value::List(Rc::new(RefCell::new(
                    left.into_iter()
                        .zip(right)
                        .map(|(x, y)| Value::List(Rc::new(RefCell::new(vec![x, y]))))
                        .collect(),
                ))))
            }
            "unique" => {
                need(1, 1)?;
                let xs = seq(0)?;
                let mut out = Vec::new();
                for x in xs {
                    if !out.iter().any(|v| same(v, &x)) {
                        out.push(x);
                    }
                }
                Ok(Value::List(Rc::new(RefCell::new(out))))
            }
            "index_of" => {
                need(2, 2)?;
                let pos = match &a[0] {
                    Value::Str(s) => s.find(&text(1)).map(|i| s[..i].chars().count()),
                    Value::List(xs) => xs.borrow().iter().position(|v| same(v, &a[1])),
                    _ => return Err(err(line, "index_of() needs text or a list")),
                };
                Ok(Value::Num(pos.map(|i| i as f64).unwrap_or(-1.0)))
            }
            "count" => {
                need(2, 2)?;
                let count = match &a[0] {
                    Value::Str(s) => s.matches(&text(1)).count(),
                    Value::List(xs) => xs.borrow().iter().filter(|v| same(v, &a[1])).count(),
                    _ => return Err(err(line, "count() needs text or a list")),
                };
                Ok(Value::Num(count as f64))
            }
            "starts_with" | "ends_with" => {
                need(2, 2)?;
                let s = text(0);
                let pat = text(1);
                Ok(Value::Bool(if n == "starts_with" {
                    s.starts_with(&pat)
                } else {
                    s.ends_with(&pat)
                }))
            }
            "sort" => {
                need(1, 1)?;
                let mut x = seq(0)?;
                x.sort_by(|a, b| show(a, false).cmp(&show(b, false)));
                Ok(Value::List(Rc::new(RefCell::new(x))))
            }
            "join" => {
                need(1, 2)?;
                let x = seq(0)?;
                let sep = if a.len() == 2 { text(1) } else { "".into() };
                Ok(Value::Str(
                    x.iter()
                        .map(|v| show(v, false))
                        .collect::<Vec<_>>()
                        .join(&sep),
                ))
            }
            "split" => {
                need(1, 2)?;
                let s = text(0);
                let xs: Vec<Value> = if a.len() == 2 {
                    let sep = text(1);
                    if sep.is_empty() {
                        s.chars().map(|c| Value::Str(c.to_string())).collect()
                    } else {
                        s.split(&sep).map(|x| Value::Str(x.into())).collect()
                    }
                } else {
                    s.split_whitespace().map(|x| Value::Str(x.into())).collect()
                };
                Ok(Value::List(Rc::new(RefCell::new(xs))))
            }
            "replace" => {
                need(3, 3)?;
                Ok(Value::Str(text(0).replace(&text(1), &text(2))))
            }
            "contains" => {
                need(2, 2)?;
                Ok(Value::Bool(match &a[0] {
                    Value::Str(s) => s.contains(&text(1)),
                    Value::List(x) => x.borrow().iter().any(|v| same(v, &a[1])),
                    Value::Dict(_) => dict_get(&a[0], &a[1]).is_some(),
                    _ => false,
                }))
            }
            "has" => {
                need(2, 2)?;
                Ok(Value::Bool(dict_get(&a[0], &a[1]).is_some()))
            }
            "keys" | "values" | "items" => {
                need(1, 1)?;
                if let Value::Dict(d) = &a[0] {
                    let xs = d
                        .borrow()
                        .iter()
                        .map(|(k, v)| match n {
                            "keys" => k.clone(),
                            "values" => v.clone(),
                            _ => Value::List(Rc::new(RefCell::new(vec![k.clone(), v.clone()]))),
                        })
                        .collect();
                    Ok(Value::List(Rc::new(RefCell::new(xs))))
                } else {
                    Err(err(line, format!("{}() needs a dictionary", n)))
                }
            }
            "remove" => {
                need(2, 2)?;
                dict_remove(&a[0], &a[1]).ok_or_else(|| err(line, "key not found"))
            }
            "copy" => {
                need(1, 1)?;
                Ok(match &a[0] {
                    Value::List(x) => Value::List(Rc::new(RefCell::new(x.borrow().clone()))),
                    Value::Dict(x) => Value::Dict(Rc::new(RefCell::new(x.borrow().clone()))),
                    x => x.clone(),
                })
            }
            "random" => {
                need(2, 2)?;
                let lo = num(0)? as i64;
                let hi = num(1)? as i64;
                if lo > hi {
                    return Err(err(line, "random() lower bound exceeds upper bound"));
                }
                Ok(Value::Num(rand::thread_rng().gen_range(lo..=hi) as f64))
            }
            "sleep" => {
                need(1, 1)?;
                std::thread::sleep(std::time::Duration::from_secs_f64(num(0)?.max(0.0)));
                Ok(Value::Null)
            }
            "time" => {
                need(0, 0)?;
                Ok(Value::Num(
                    SystemTime::now()
                        .duration_since(UNIX_EPOCH)
                        .unwrap_or_default()
                        .as_secs_f64(),
                ))
            }
            "read_file" => {
                need(1, 1)?;
                Ok(Value::Str(
                    fs::read_to_string(text(0)).map_err(|e| err(line, e.to_string()))?,
                ))
            }
            "write_file" | "append_file" => {
                need(2, 2)?;
                let path = text(0);
                let data = text(1);
                if n == "write_file" {
                    fs::write(path, data).map_err(|e| err(line, e.to_string()))?
                } else {
                    use std::fs::OpenOptions;
                    let mut f = OpenOptions::new()
                        .create(true)
                        .append(true)
                        .open(path)
                        .map_err(|e| err(line, e.to_string()))?;
                    f.write_all(data.as_bytes())
                        .map_err(|e| err(line, e.to_string()))?
                }
                Ok(Value::Null)
            }
            "file_exists" => {
                need(1, 1)?;
                Ok(Value::Bool(Path::new(&text(0)).exists()))
            }
            "env" => {
                need(1, 2)?;
                Ok(Value::Str(env::var(text(0)).unwrap_or_else(|_| {
                    a.get(1).map(|v| show(v, false)).unwrap_or_default()
                })))
            }
            "load_env" => {
                need(0, 1)?;
                let p = if a.is_empty() { ".env".into() } else { text(0) };
                let content = fs::read_to_string(&p)
                    .or_else(|_| fs::read_to_string(self.base.join(&p)))
                    .unwrap_or_default();
                let mut count = 0;
                for l in content.lines() {
                    let l = l.trim();
                    if l.is_empty() || l.starts_with('#') {
                        continue;
                    }
                    if let Some((k, v)) = l.split_once('=') {
                        let k = k.trim().strip_prefix("export ").unwrap_or(k.trim()).trim();
                        let v = v.trim().trim_matches(['\"', '\'']);
                        if env::var_os(k).is_none() {
                            env::set_var(k, v);
                            count += 1
                        }
                    }
                }
                Ok(Value::Num(count as f64))
            }
            "json_parse" => {
                need(1, 1)?;
                Ok(from_json(serde_json::from_str(&text(0)).map_err(|e| {
                    err(line, format!("that isn't valid JSON ({})", e))
                })?))
            }
            "json_stringify" => {
                need(1, 2)?;
                Ok(Value::Str(
                    serde_json::to_string(&to_json(&a[0])).map_err(|e| err(line, e.to_string()))?,
                ))
            }
            "load_json" => {
                need(1, 2)?;
                match fs::read_to_string(text(0)) {
                    Ok(s) => Ok(from_json(
                        serde_json::from_str(&s)
                            .map_err(|e| err(line, format!("invalid JSON: {}", e)))?,
                    )),
                    Err(_) => Ok(a.get(1).cloned().unwrap_or(Value::Null)),
                }
            }
            "save_json" => {
                need(2, 2)?;
                fs::write(
                    text(0),
                    serde_json::to_string_pretty(&to_json(&a[1])).unwrap_or_default(),
                )
                .map_err(|e| err(line, e.to_string()))?;
                Ok(Value::Null)
            }
            "re_match" | "re_find_all" | "re_replace" => {
                need(
                    if n == "re_replace" { 3 } else { 2 },
                    if n == "re_replace" { 3 } else { 2 },
                )?;
                let re =
                    Regex::new(&text(0)).map_err(|e| err(line, format!("bad pattern: {}", e)))?;
                let s = text(if n == "re_replace" { 2 } else { 1 });
                if n == "re_match" {
                    Ok(if let Some(m) = re.captures(&s) {
                        Value::List(Rc::new(RefCell::new(
                            m.iter()
                                .map(|v| {
                                    v.map(|x| Value::Str(x.as_str().into()))
                                        .unwrap_or(Value::Null)
                                })
                                .collect(),
                        )))
                    } else {
                        Value::Null
                    })
                } else if n == "re_find_all" {
                    Ok(Value::List(Rc::new(RefCell::new(
                        re.find_iter(&s)
                            .map(|m| Value::Str(m.as_str().into()))
                            .collect(),
                    ))))
                } else {
                    Ok(Value::Str(
                        re.replace_all(&s, text(1).as_str()).into_owned(),
                    ))
                }
            }
            "assert" => {
                need(1, 2)?;
                if truth(&a[0]) {
                    Ok(Value::Null)
                } else {
                    Err(err(
                        line,
                        a.get(1)
                            .map(|x| show(x, false))
                            .unwrap_or("Assertion failed".into()),
                    ))
                }
            }
            "exit" => {
                need(0, 1)?;
                std::process::exit(
                    a.first()
                        .map(|x| self.num(x, line).unwrap_or(0.0) as i32)
                        .unwrap_or(0),
                )
            }
            "url_encode" => {
                need(1, 1)?;
                let mut s = String::new();
                for b in text(0).bytes() {
                    if b.is_ascii_alphanumeric() || b"-_.~".contains(&b) {
                        s.push(b as char)
                    } else {
                        s.push_str(&format!("%{:02X}", b))
                    }
                }
                Ok(Value::Str(s))
            }
            "map" | "filter" => {
                need(2, 2)?;
                let Value::Func(f) = a[0].clone() else {
                    return Err(err(line, format!("{}() needs a function", n)));
                };
                let xs = seq(1)?;
                let mut out = Vec::new();
                for x in xs {
                    let v = self.call_value(Value::Func(f.clone()), vec![x.clone()], line)?;
                    if n == "map" || truth(&v) {
                        out.push(if n == "map" { v } else { x })
                    }
                }
                Ok(Value::List(Rc::new(RefCell::new(out))))
            }
            "reduce" => {
                need(2, 3)?;
                let Value::Func(f) = a[0].clone() else {
                    return Err(err(line, "reduce() needs a function"));
                };
                let mut xs = seq(1)?;
                let mut acc = if a.len() == 3 {
                    a[2].clone()
                } else if !xs.is_empty() {
                    xs.remove(0)
                } else {
                    return Err(err(
                        line,
                        "can't reduce an empty list without a starting value",
                    ));
                };
                for x in xs {
                    acc = self.call_value(Value::Func(f.clone()), vec![acc, x], line)?
                }
                Ok(acc)
            }
            "chr" => {
                need(1, 1)?;
                Ok(Value::Str(
                    char::from_u32(num(0)? as u32)
                        .unwrap_or('\u{fffd}')
                        .to_string(),
                ))
            }
            "ord" => {
                need(1, 1)?;
                Ok(Value::Num(
                    text(0)
                        .chars()
                        .next()
                        .ok_or_else(|| err(line, "ord() needs non-empty text"))?
                        as u32 as f64,
                ))
            }
            "slice" => {
                need(2, 3)?;
                let xs = seq(0)?;
                let start = num(1)? as isize;
                let end = if a.len() == 3 {
                    num(2)? as isize
                } else {
                    xs.len() as isize
                };
                let ix = |v: isize| {
                    if v < 0 {
                        (xs.len() as isize + v).max(0) as usize
                    } else {
                        (v as usize).min(xs.len())
                    }
                };
                let (lo, hi) = (ix(start), ix(end));
                Ok(Value::List(Rc::new(RefCell::new(if lo <= hi {
                    xs[lo..hi].to_vec()
                } else {
                    Vec::new()
                }))))
            }
            _ => Err(err(line, format!("Unknown function '{}'", n))),
        }
    }
    fn import_file(&mut self, v: Value) -> KResult<()> {
        let Value::Str(p) = v else {
            return Err(err(self.cur_line, "import needs a file name in quotes"));
        };
        let mut full = PathBuf::from(&p);
        if !full.is_absolute() {
            full = self.base.join(full)
        }
        if !full.exists() && full.extension().is_none() {
            full.set_extension("kova");
        }
        let full = fs::canonicalize(&full).map_err(|_| {
            err(
                self.cur_line,
                format!("Can't import '{}' - file not found", p),
            )
        })?;
        if self.imported.contains(&full) {
            return Ok(());
        }
        self.imported.push(full.clone());
        let src = fs::read_to_string(&full).map_err(|e| err(self.cur_line, e.to_string()))?;
        let toks = lex(&src)?;
        let mut parser = Parser::new(toks);
        let prog = parser.parse()?;
        let prev = std::mem::replace(
            &mut self.base,
            full.parent().unwrap_or(Path::new(".")).to_path_buf(),
        );
        let res = self.run(&prog);
        self.base = prev;
        res.map_err(|f| match f {
            Flow::Error(e) => e,
            _ => err(
                self.cur_line,
                "control flow is not allowed in an imported file",
            ),
        })
    }
}
fn to_json(v: &Value) -> JsonValue {
    match v {
        Value::Null => JsonValue::Null,
        Value::Bool(b) => json!(b),
        Value::Num(n) => json!(n),
        Value::Str(s) => json!(s),
        Value::List(x) => JsonValue::Array(x.borrow().iter().map(to_json).collect()),
        Value::Dict(d) => {
            let mut m = serde_json::Map::new();
            for (k, v) in d.borrow().iter() {
                m.insert(show(k, false), to_json(v));
            }
            JsonValue::Object(m)
        }
        Value::Func(_) => json!("<function>"),
    }
}
fn from_json(v: JsonValue) -> Value {
    match v {
        JsonValue::Null => Value::Null,
        JsonValue::Bool(b) => Value::Bool(b),
        JsonValue::Number(n) => Value::Num(n.as_f64().unwrap_or(0.0)),
        JsonValue::String(s) => Value::Str(s),
        JsonValue::Array(a) => Value::List(Rc::new(RefCell::new(
            a.into_iter().map(from_json).collect(),
        ))),
        JsonValue::Object(m) => Value::Dict(Rc::new(RefCell::new(
            m.into_iter()
                .map(|(k, v)| (Value::Str(k), from_json(v)))
                .collect(),
        ))),
    }
}

fn banner() -> String {
    format!("Kova {}  |  {}", VERSION, WATERMARK)
}
fn help() -> String {
    format!("Kova {} - a tiny programming language\n{}\n\nUsage:\n  kova FILE.kova          run a program\n  kova --check FILE.kova  check syntax without running\n  kova --repl             interactive mode\n  kova                    run the built-in demo\n  kova --version          show the version\n  kova --about            about this language\n",VERSION,WATERMARK)
}
const DEMO: &str = r#"let name = "World"
print "Hello,", name + "!"
func fact(n)
  if n <= 1 then
    return 1
  end
  return n * fact(n - 1)
end
let nums = [3, 1, 4, 1, 5]
push(nums, 9)
print "list:", nums, "sorted:", sort(nums)
print "factorial:", fact(6)
const GREETING = "Hi"
print f"{GREETING}, {name}! 2^10 = {2 ^ 10}"
let double = fn(x) -> x * 2
print map(double, range(1, 5))
"#;
fn report(e: &KError, src: &[String]) -> String {
    let text = src
        .get(e.line.saturating_sub(1))
        .map(|s| s.trim())
        .unwrap_or("");
    format!(
        "  line {}: {}: {}\n      {} | {}",
        e.line,
        if e.kind == "Syntax" {
            "Syntax error"
        } else if e.kind == "Thrown" {
            "Error thrown"
        } else {
            "Runtime error"
        },
        e.msg,
        e.line,
        text
    )
}
fn run_source(src: &str, check: bool, base: PathBuf, main: Option<PathBuf>) -> bool {
    let lines: Vec<String> = src.lines().map(|x| x.into()).collect();
    let ts = match lex(src) {
        Ok(x) => x,
        Err(e) => {
            println!(
                "Problems (1):\n{}\n\nFix the problems above and run again.",
                report(&e, &lines)
            );
            return false;
        }
    };
    let mut p = Parser::new(ts);
    let prog = match p.parse() {
        Ok(x) => x,
        Err(e) => {
            println!(
                "Problems (1):\n{}\n\nFix the problems above and run again.",
                report(&e, &lines)
            );
            return false;
        }
    };
    if check {
        println!("No problems found.");
        return true;
    }
    let mut i = Interpreter::new(base, main, lines.clone());
    match i.run(&prog) {
        Ok(()) => true,
        Err(Flow::Error(e)) => {
            println!("\n{}", report(&e, &lines));
            false
        }
        Err(Flow::Return(_)) => {
            println!("\nRuntime error: return used outside a function");
            false
        }
        Err(Flow::Break) => {
            println!("\nRuntime error: break used outside a loop");
            false
        }
        Err(Flow::Continue) => {
            println!("\nRuntime error: continue used outside a loop");
            false
        }
    }
}
fn repl() {
    println!(
        "{}\nType code and press Enter. Type exit() or press Ctrl+D to quit.",
        banner()
    );
    let stdin = io::stdin();
    let mut interp = Interpreter::new(PathBuf::from("."), None, vec![]);
    let mut buf = String::new();
    loop {
        print!("{}", if buf.is_empty() { ">>> " } else { "... " });
        let _ = io::stdout().flush();
        let mut line = String::new();
        if stdin.lock().read_line(&mut line).unwrap_or(0) == 0 {
            println!();
            break;
        }
        buf.push_str(&line);
        let lines: Vec<String> = buf.lines().map(|x| x.into()).collect();
        let parsed = lex(&buf).and_then(|ts| {
            let mut p = Parser::new(ts);
            p.parse()
        });
        match parsed {
            Ok(ss) => {
                interp.source = lines.clone();
                match interp.run(&ss) {
                    Ok(()) => {}
                    Err(Flow::Error(e)) => println!("{}", report(&e, &lines)),
                    Err(_) => println!("Control flow outside a loop/function"),
                };
                buf.clear()
            }
            Err(e) => {
                if e.msg.contains("never closed")
                    || e.msg.contains("Expected") && buf.matches('\n').count() < 1
                {
                    continue;
                }
                println!("{}", report(&e, &lines));
                buf.clear()
            }
        }
    }
}
fn main() {
    let args: Vec<String> = env::args().skip(1).collect();
    if args.is_empty() {
        println!("{}\n", banner());
        run_source(DEMO, false, PathBuf::from("."), None);
        return;
    }
    match args[0].as_str() {
        "--version" | "-v" => {
            println!("Kova {}\n{}", VERSION, WATERMARK);
            return;
        }
        "--about" => {
            println!(
                "{}\nA programming language built from scratch in Rust.\nCreated by {}.",
                banner(),
                AUTHOR
            );
            return;
        }
        "--help" | "-h" => {
            print!("{}", help());
            return;
        }
        "--repl" => {
            repl();
            return;
        }
        _ => (),
    };
    let check = args[0] == "--check";
    let Some(path) = args.get(if check { 1 } else { 0 }) else {
        eprint!("{}", help());
        std::process::exit(2)
    };
    let src = match fs::read_to_string(path) {
        Ok(x) => x,
        Err(_) => {
            eprintln!("Can't open '{}' - file not found", path);
            std::process::exit(2)
        }
    };
    let full = fs::canonicalize(path).unwrap_or_else(|_| PathBuf::from(path));
    let base = full.parent().unwrap_or(Path::new(".")).to_path_buf();
    let ok = run_source(&src, check, base, Some(full));
    std::process::exit(if ok { 0 } else { 1 })
}
