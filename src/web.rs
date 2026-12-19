use super::*;
use std::io::Read;
use tiny_http::{
    Header, Request, Response as HttpResponse, Server as HttpServer, SslConfig, StatusCode,
};

const MAX_REQUEST_BODY: usize = 1_048_576;
const MAX_STATIC_FILE: usize = 10_485_760;
const MAX_RESPONSE_BODY: usize = 10_485_760;

#[derive(Clone)]
pub(super) struct WebHandle(Rc<RefCell<WebApp>>);
impl std::fmt::Debug for WebHandle {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.debug_tuple("Web").field(&Rc::as_ptr(&self.0)).finish()
    }
}
#[derive(Clone)]
struct Route {
    method: String,
    path: String,
    handler: Rc<Function>,
}
#[derive(Clone)]
struct StaticMount {
    prefix: String,
    root: PathBuf,
}
struct WebApp {
    routes: Vec<Route>,
    static_mounts: Vec<StaticMount>,
    stop: Arc<AtomicBool>,
    started: bool,
}

pub(super) fn same_handle(a: &WebHandle, b: &WebHandle) -> bool {
    Rc::ptr_eq(&a.0, &b.0)
}
pub(super) fn stop(value: &Value, line: usize) -> KResult<Value> {
    let Value::Web(handle) = value else {
        return Err(err(line, "web_stop() needs an app made with web_app()"));
    };
    handle.0.borrow().stop.store(true, Ordering::Relaxed);
    Ok(Value::Null)
}

pub(super) fn app() -> Value {
    Value::Web(WebHandle(Rc::new(RefCell::new(WebApp {
        routes: Vec::new(),
        static_mounts: Vec::new(),
        stop: Arc::new(AtomicBool::new(false)),
        started: false,
    }))))
}

fn supported_route_method(method: &str) -> bool {
    matches!(
        method,
        "GET" | "POST" | "PUT" | "PATCH" | "DELETE" | "OPTIONS"
    )
}

pub(super) fn register_route(
    app: &Value,
    method: &Value,
    path: &Value,
    handler: &Value,
    line: usize,
) -> KResult<Value> {
    let Value::Web(app) = app else {
        return Err(err(line, "expected an app made with web_app()"));
    };
    let method = show(method, false).to_ascii_uppercase();
    if !supported_route_method(&method) {
        return Err(err(
            line,
            "web_route() supports GET, POST, PUT, PATCH, DELETE, and OPTIONS",
        ));
    }
    let Value::Str(path) = path else {
        return Err(err(line, "route path must be text"));
    };
    if !path.starts_with('/') || path.contains('?') || path.contains('#') {
        return Err(err(
            line,
            "route path must start with / and must not include a query or fragment",
        ));
    }
    let Value::Func(handler) = handler else {
        return Err(err(line, "route handler must be a function"));
    };
    if handler.params.len() != 1 {
        return Err(err(
            line,
            "a web route handler must accept one request dictionary",
        ));
    }
    let mut state = app.0.borrow_mut();
    if state.started {
        return Err(err(
            line,
            "routes cannot be changed after web_listen() starts",
        ));
    }
    if state
        .routes
        .iter()
        .any(|r| r.method == method && r.path == *path)
    {
        return Err(err(
            line,
            format!("{} {} is already registered", method, path),
        ));
    }
    state.routes.push(Route {
        method,
        path: path.clone(),
        handler: handler.clone(),
    });
    Ok(Value::Null)
}

pub(super) fn register_static(
    app: &Value,
    prefix: &Value,
    root: &Value,
    base: &Path,
    line: usize,
) -> KResult<Value> {
    let Value::Web(app) = app else {
        return Err(err(line, "expected an app made with web_app()"));
    };
    let Value::Str(prefix) = prefix else {
        return Err(err(line, "static URL prefix must be text"));
    };
    let Value::Str(root) = root else {
        return Err(err(line, "static directory must be text"));
    };
    if !prefix.starts_with('/') || prefix.contains('?') || prefix.contains('#') {
        return Err(err(
            line,
            "static URL prefix must start with / and contain no query or fragment",
        ));
    }
    let root_path = if Path::new(root).is_absolute() {
        PathBuf::from(root)
    } else {
        base.join(root)
    };
    let root = fs::canonicalize(root_path)
        .map_err(|e| err(line, format!("cannot open static directory: {}", e)))?;
    if !root.is_dir() {
        return Err(err(line, "static root must be a directory"));
    }
    let mut state = app.0.borrow_mut();
    if state.started {
        return Err(err(
            line,
            "static mounts cannot be changed after web_listen() starts",
        ));
    }
    state.static_mounts.push(StaticMount {
        prefix: prefix.trim_end_matches('/').to_owned().max("/".to_owned()),
        root,
    });
    Ok(Value::Null)
}

fn dict(entries: Vec<(Value, Value)>) -> Value {
    Value::Dict(Rc::new(RefCell::new(entries)))
}
fn string_dict(entries: impl IntoIterator<Item = (String, Value)>) -> Value {
    dict(
        entries
            .into_iter()
            .map(|(k, v)| (Value::Str(k), v))
            .collect(),
    )
}
fn field(value: &Value, name: &str) -> Option<Value> {
    value_field(value, name)
}
fn string_field(value: &Value, name: &str) -> Option<String> {
    match field(value, name) {
        Some(Value::Str(s)) => Some(s),
        _ => None,
    }
}
fn number_field(value: &Value, name: &str, default: u16) -> u16 {
    match field(value, name) {
        Some(Value::Num(n))
            if n.is_finite() && n.fract() == 0.0 && (100.0..=599.0).contains(&n) =>
        {
            n as u16
        }
        _ => default,
    }
}
fn response_value(body: String, status: u16, content_type: &str, headers: Value) -> Value {
    string_dict([
        ("__kova_web_response".into(), Value::Bool(true)),
        ("status".into(), Value::Num(status as f64)),
        ("body".into(), Value::Str(body)),
        ("content_type".into(), Value::Str(content_type.into())),
        ("headers".into(), headers),
    ])
}
fn empty_headers() -> Value {
    dict(Vec::new())
}

pub(super) fn make_response(kind: &str, args: &[Value], line: usize) -> KResult<Value> {
    let valid = match kind {
        "web_html" | "web_text" | "web_json" => (1, 2),
        "web_redirect" => (1, 2),
        "web_response" => (1, 4),
        _ => return Err(err(line, "unknown web response helper")),
    };
    if args.len() < valid.0 || args.len() > valid.1 {
        return Err(err(
            line,
            format!("{}() got the wrong number of arguments", kind),
        ));
    }
    if kind == "web_response" && args.len() == 3 {
        // body, status, content-type; headers remain optional.
    }
    let status_arg = match kind {
        "web_response" => args.get(1),
        "web_redirect" => args.get(1),
        _ => args.get(1),
    };
    let status = match status_arg {
        Some(Value::Num(n)) if n.is_finite() && n.fract() == 0.0 && (100.0..=599.0).contains(n) => {
            *n as u16
        }
        Some(_) => {
            return Err(err(
                line,
                "response status must be a whole number from 100 to 599",
            ))
        }
        None if kind == "web_redirect" => 302,
        None => 200,
    };
    if kind == "web_redirect" {
        let location = show(&args[0], false);
        if location.contains('\r') || location.contains('\n') {
            return Err(err(line, "redirect URL must not contain line breaks"));
        }
        let headers = string_dict([("location".into(), Value::Str(location))]);
        return Ok(response_value(
            String::new(),
            status,
            "text/plain; charset=utf-8",
            headers,
        ));
    }
    if kind == "web_response" {
        let content_type = args
            .get(2)
            .map(|v| show(v, false))
            .unwrap_or_else(|| "text/html; charset=utf-8".into());
        if content_type.contains('\r') || content_type.contains('\n') {
            return Err(err(line, "content type must not contain line breaks"));
        }
        let headers = match args.get(3) {
            Some(Value::Dict(_)) => args[3].clone(),
            Some(Value::Null) | None => empty_headers(),
            _ => return Err(err(line, "response headers must be a dictionary")),
        };
        let body = response_body(&args[0]);
        return Ok(response_value(body, status, &content_type, headers));
    }
    let (body, content_type) = match kind {
        "web_html" => (show(&args[0], false), "text/html; charset=utf-8".to_owned()),
        "web_text" => (
            show(&args[0], false),
            "text/plain; charset=utf-8".to_owned(),
        ),
        _ => (
            serde_json::to_string(&to_json(&args[0])).map_err(|e| err(line, e.to_string()))?,
            "application/json; charset=utf-8".to_owned(),
        ),
    };
    Ok(response_value(body, status, &content_type, empty_headers()))
}
fn response_body(value: &Value) -> String {
    match value {
        Value::Str(s) => s.clone(),
        other => serde_json::to_string(&to_json(other)).unwrap_or_else(|_| "null".into()),
    }
}

fn decode_component(input: &str) -> String {
    let bytes = input.as_bytes();
    let mut out = Vec::with_capacity(bytes.len());
    let mut i = 0;
    while i < bytes.len() {
        if bytes[i] == b'%' && i + 2 < bytes.len() {
            if let (Some(a), Some(b)) = (
                (bytes[i + 1] as char).to_digit(16),
                (bytes[i + 2] as char).to_digit(16),
            ) {
                out.push(((a << 4) | b) as u8);
                i += 3;
                continue;
            }
        }
        out.push(if bytes[i] == b'+' { b' ' } else { bytes[i] });
        i += 1;
    }
    String::from_utf8_lossy(&out).into_owned()
}
fn parse_pairs(input: &str) -> Value {
    let mut result = Vec::new();
    for pair in input.split('&').filter(|p| !p.is_empty()) {
        let (key, value) = pair.split_once('=').unwrap_or((pair, ""));
        // Preserve insertion order and replace duplicate keys like browsers/frameworks do.
        let key = Value::Str(decode_component(key));
        if let Some((_, existing)) = result.iter_mut().find(|(k, _)| same(k, &key)) {
            *existing = Value::Str(decode_component(value));
        } else {
            result.push((key, Value::Str(decode_component(value))));
        }
    }
    dict(result)
}
fn path_params(pattern: &str, path: &str) -> Option<Value> {
    let p: Vec<_> = pattern.trim_start_matches('/').split('/').collect();
    let actual: Vec<_> = path.trim_start_matches('/').split('/').collect();
    if p.len() != actual.len() {
        return None;
    }
    let mut params = Vec::new();
    for (want, got) in p.iter().zip(actual.iter()) {
        if let Some(name) = want.strip_prefix(':') {
            if name.is_empty() {
                return None;
            }
            params.push((
                Value::Str(name.to_owned()),
                Value::Str(decode_component(got)),
            ));
        } else if *want != decode_component(got) {
            return None;
        }
    }
    Some(dict(params))
}
fn normalized_path(raw: &str) -> (String, Value) {
    let (path, query) = raw.split_once('?').unwrap_or((raw, ""));
    let path = if path.is_empty() { "/" } else { path };
    (path.to_owned(), parse_pairs(query))
}
fn request_value(
    request: &mut Request,
    method: &str,
    path: &str,
    query: Value,
    params: Value,
    line: usize,
) -> Result<(Value, Vec<u8>), (u16, String)> {
    if request.headers().len() > 100 {
        return Err((431, "Too many request headers".into()));
    }
    let header_bytes: usize = request
        .headers()
        .iter()
        .map(|h| h.field.to_string().len() + h.value.as_str().len())
        .sum();
    if header_bytes > 32_768 {
        return Err((431, "Request headers are too large".into()));
    }
    if request.body_length().unwrap_or(0) > MAX_REQUEST_BODY {
        return Err((413, "Request body is too large (1 MiB limit)".into()));
    }
    let mut body = Vec::new();
    let reader = request.as_reader();
    reader
        .take((MAX_REQUEST_BODY + 1) as u64)
        .read_to_end(&mut body)
        .map_err(|_| (400, "Could not read request body".into()))?;
    if body.len() > MAX_REQUEST_BODY {
        return Err((413, "Request body is too large (1 MiB limit)".into()));
    }
    let body_text = String::from_utf8_lossy(&body).into_owned();
    let mut headers = Vec::new();
    let mut content_type = String::new();
    for header in request.headers() {
        let key = header.field.to_string().to_ascii_lowercase();
        let value = header.value.as_str().to_owned();
        if key == "content-type" {
            content_type = value.clone();
        }
        headers.push((key, Value::Str(value)));
    }
    let parsed_json = if content_type
        .to_ascii_lowercase()
        .contains("application/json")
        && !body.is_empty()
    {
        serde_json::from_slice::<JsonValue>(&body).ok()
    } else {
        None
    };
    let form = if content_type
        .to_ascii_lowercase()
        .contains("application/x-www-form-urlencoded")
    {
        parse_pairs(&body_text)
    } else {
        dict(Vec::new())
    };
    let values = vec![
        ("method", Value::Str(method.to_owned())),
        ("path", Value::Str(path.to_owned())),
        ("secure", Value::Bool(request.secure())),
        ("query", query),
        ("params", params),
        ("headers", string_dict(headers)),
        ("body", Value::Str(body_text)),
        ("json", parsed_json.map(from_json).unwrap_or(Value::Null)),
        ("form", form),
    ];
    let _ = line;
    Ok((
        string_dict(values.into_iter().map(|(k, v)| (k.to_owned(), v))),
        body,
    ))
}
fn route_response(value: Value) -> (u16, String, String, Value) {
    if matches!(
        field(&value, "__kova_web_response"),
        Some(Value::Bool(true))
    ) {
        let status = number_field(&value, "status", 200);
        let body = string_field(&value, "body").unwrap_or_default();
        let content_type = string_field(&value, "content_type")
            .unwrap_or_else(|| "text/html; charset=utf-8".into());
        let headers = field(&value, "headers").unwrap_or_else(empty_headers);
        (status, body, content_type, headers)
    } else if let Value::Str(body) = value {
        (
            200,
            body,
            "text/html; charset=utf-8".into(),
            empty_headers(),
        )
    } else {
        let body = serde_json::to_string(&to_json(&value)).unwrap_or_else(|_| "null".into());
        (
            200,
            body,
            "application/json; charset=utf-8".into(),
            empty_headers(),
        )
    }
}
fn respond(
    request: Request,
    status: u16,
    body: Vec<u8>,
    content_type: &str,
    headers: &Value,
    head: bool,
) -> Result<(), String> {
    let status = if (100..=599).contains(&status) {
        status
    } else {
        500
    };
    let mut response = HttpResponse::from_data(if head { Vec::new() } else { body })
        .with_status_code(StatusCode(status))
        .with_header(
            Header::from_bytes("Content-Type", content_type)
                .map_err(|_| "invalid content type".to_owned())?,
        )
        .with_header(
            Header::from_bytes("X-Content-Type-Options", "nosniff")
                .map_err(|e| format!("invalid default header: {:?}", e))?,
        );
    if let Value::Dict(entries) = headers {
        for (key, value) in entries.borrow().iter() {
            let name = show(key, false);
            let value = show(value, false);
            if name.eq_ignore_ascii_case("content-type")
                || name.eq_ignore_ascii_case("content-length")
                || name.eq_ignore_ascii_case("connection")
                || name.eq_ignore_ascii_case("transfer-encoding")
            {
                continue;
            }
            let header = Header::from_bytes(name.as_bytes(), value.as_bytes()).map_err(|_| format!("invalid response header '{}'; header names and values must not contain line breaks", name))?;
            response = response.with_header(header);
        }
    }
    request.respond(response).map_err(|e| e.to_string())
}
fn mime_type(path: &Path) -> &'static str {
    match path
        .extension()
        .and_then(|x| x.to_str())
        .unwrap_or("")
        .to_ascii_lowercase()
        .as_str()
    {
        "html" | "htm" => "text/html; charset=utf-8",
        "css" => "text/css; charset=utf-8",
        "js" | "mjs" => "text/javascript; charset=utf-8",
        "json" | "map" => "application/json; charset=utf-8",
        "svg" => "image/svg+xml",
        "png" => "image/png",
        "jpg" | "jpeg" => "image/jpeg",
        "gif" => "image/gif",
        "webp" => "image/webp",
        "ico" => "image/x-icon",
        "txt" => "text/plain; charset=utf-8",
        "xml" => "application/xml; charset=utf-8",
        "pdf" => "application/pdf",
        "woff" => "font/woff",
        "woff2" => "font/woff2",
        "wasm" => "application/wasm",
        _ => "application/octet-stream",
    }
}
fn static_file(mount: &StaticMount, path: &str) -> Option<(Vec<u8>, &'static str)> {
    let suffix = if mount.prefix == "/" {
        path.trim_start_matches('/')
    } else {
        path.strip_prefix(&mount.prefix)?.trim_start_matches('/')
    };
    let decoded = decode_component(suffix);
    let relative = Path::new(&decoded);
    if relative
        .components()
        .any(|c| !matches!(c, std::path::Component::Normal(_)))
    {
        return None;
    }
    let canonical = fs::canonicalize(mount.root.join(relative)).ok()?;
    if !canonical.starts_with(&mount.root) || !canonical.is_file() {
        return None;
    }
    let metadata = fs::metadata(&canonical).ok()?;
    if metadata.len() > MAX_STATIC_FILE as u64 {
        return None;
    }
    let bytes = fs::read(&canonical).ok()?;
    Some((bytes, mime_type(&canonical)))
}
fn bad_request(request: Request, status: u16, message: &str) {
    let body = format!("{}\n", message).into_bytes();
    let response = HttpResponse::from_data(body).with_status_code(StatusCode(status));
    let _ = request.respond(response);
}

pub(super) fn listen(interpreter: &mut Interpreter, args: &[Value], line: usize) -> KResult<Value> {
    if args.is_empty() || args.len() > 3 {
        return Err(err(
            line,
            "web_listen() expects app, [port] or app, host, port",
        ));
    }
    let Value::Web(handle) = &args[0] else {
        return Err(err(line, "web_listen() needs an app made with web_app()"));
    };
    let (host, port) = match args.len() {
        1 => ("127.0.0.1".to_owned(), 8080u16),
        2 => ("127.0.0.1".to_owned(), port_value(&args[1], line)?),
        _ => (show(&args[1], false), port_value(&args[2], line)?),
    };
    listen_with_transport(interpreter, handle, &host, port, None, line)
}

pub(super) fn listen_tls(
    interpreter: &mut Interpreter,
    args: &[Value],
    line: usize,
) -> KResult<Value> {
    if args.len() != 4 && args.len() != 5 {
        return Err(err(
            line,
            "web_listen_tls() expects app, port, certificate, key or app, host, port, certificate, key",
        ));
    }
    let Value::Web(handle) = &args[0] else {
        return Err(err(
            line,
            "web_listen_tls() needs an app made with web_app()",
        ));
    };
    let (host, port, cert_index, key_index) = if args.len() == 4 {
        ("127.0.0.1".to_owned(), port_value(&args[1], line)?, 2, 3)
    } else {
        (show(&args[1], false), port_value(&args[2], line)?, 3, 4)
    };
    let certificate = read_tls_file(interpreter, &args[cert_index], "certificate", line)?;
    let private_key = read_tls_file(interpreter, &args[key_index], "private key", line)?;
    validate_tls_certificate(&certificate, line)?;
    validate_tls_private_key(&private_key, line)?;
    let tls = SslConfig {
        certificate,
        private_key,
    };
    listen_with_transport(interpreter, handle, &host, port, Some(tls), line)
}

fn read_tls_file(
    interpreter: &Interpreter,
    value: &Value,
    label: &str,
    line: usize,
) -> KResult<Vec<u8>> {
    let Value::Str(path) = value else {
        return Err(err(line, format!("TLS {} path must be text", label)));
    };
    let path = Path::new(path);
    let resolved = if path.is_absolute() {
        path.to_path_buf()
    } else {
        interpreter.base.join(path)
    };
    fs::read(&resolved).map_err(|error| {
        err(
            line,
            format!(
                "could not read TLS {} '{}': {}",
                label,
                resolved.display(),
                error
            ),
        )
    })
}

fn validate_tls_certificate(certificate: &[u8], line: usize) -> KResult<()> {
    let mut pem = certificate;
    let certificates = rustls_pemfile::certs(&mut pem)
        .map_err(|_| err(line, "TLS certificate PEM is malformed"))?;
    if certificates.is_empty() {
        return Err(err(line, "TLS certificate PEM contains no certificates"));
    }
    Ok(())
}

fn validate_tls_private_key(private_key: &[u8], line: usize) -> KResult<()> {
    let mut pkcs8_pem = private_key;
    let pkcs8_keys = rustls_pemfile::pkcs8_private_keys(&mut pkcs8_pem).map_err(|_| {
        err(
            line,
            "TLS private key PEM is malformed or unsupported; use an unencrypted PKCS#8 or RSA PKCS#1 PEM key",
        )
    })?;
    if !pkcs8_keys.is_empty() {
        return Ok(());
    }

    let mut rsa_pem = private_key;
    let rsa_keys = rustls_pemfile::rsa_private_keys(&mut rsa_pem).map_err(|_| {
        err(
            line,
            "TLS private key PEM is malformed or unsupported; use an unencrypted PKCS#8 or RSA PKCS#1 PEM key",
        )
    })?;
    if rsa_keys.is_empty() {
        return Err(err(
            line,
            "TLS private key PEM contains no supported key; use an unencrypted PKCS#8 or RSA PKCS#1 PEM key",
        ));
    }
    Ok(())
}

fn listen_with_transport(
    interpreter: &mut Interpreter,
    handle: &WebHandle,
    host: &str,
    port: u16,
    tls: Option<SslConfig>,
    line: usize,
) -> KResult<Value> {
    if host.contains(':') && !(host.starts_with('[') && host.ends_with(']')) {
        return Err(err(line, "IPv6 host must be enclosed in brackets"));
    }
    let address = format!("{}:{}", host, port);
    {
        let mut state = handle.0.borrow_mut();
        if state.started {
            return Err(err(line, "this web app is already running"));
        }
        state.started = true;
        state.stop.store(false, Ordering::Relaxed);
    }
    let secure = tls.is_some();
    let server = match tls {
        Some(config) => HttpServer::https(&address, config),
        None => HttpServer::http(&address),
    };
    let server = match server {
        Ok(server) => server,
        Err(error) => {
            handle.0.borrow_mut().started = false;
            return Err(err(
                line,
                format!("could not listen on {}: {}", address, error),
            ));
        }
    };
    let scheme = if secure { "https" } else { "http" };
    println!("Kova web server listening at {}://{}", scheme, address);
    loop {
        if handle.0.borrow().stop.load(Ordering::Relaxed) {
            break;
        }
        let request = match server.recv_timeout(Duration::from_millis(100)) {
            Ok(Some(request)) => request,
            Ok(None) => continue,
            Err(error) => {
                handle.0.borrow_mut().started = false;
                return Err(err(line, format!("web server error: {}", error)));
            }
        };
        serve_request(interpreter, handle, request, line);
    }
    handle.0.borrow_mut().started = false;
    Ok(Value::Null)
}

fn port_value(value: &Value, line: usize) -> KResult<u16> {
    match value {
        Value::Num(n) if n.is_finite() && n.fract() == 0.0 && (1.0..=65535.0).contains(n) => {
            Ok(*n as u16)
        }
        _ => Err(err(line, "port must be a whole number from 1 to 65535")),
    }
}
fn serve_request(
    interpreter: &mut Interpreter,
    handle: &WebHandle,
    mut request: Request,
    line: usize,
) {
    let method = request.method().as_str().to_owned();
    let head = method == "HEAD";
    let route_method = if head { "GET" } else { method.as_str() };
    if !matches!(
        route_method,
        "GET" | "POST" | "PUT" | "PATCH" | "DELETE" | "OPTIONS"
    ) {
        bad_request(request, 405, "Method not allowed");
        return;
    }
    let (path, query) = normalized_path(request.url());
    if !path.starts_with('/') || path.contains('\0') {
        bad_request(request, 400, "Invalid request path");
        return;
    }
    let (routes, mounts) = {
        let state = handle.0.borrow();
        (state.routes.clone(), state.static_mounts.clone())
    };
    let mut matched_route = None;
    let mut path_matched = false;
    for route in routes.iter().filter(|r| r.method == route_method) {
        if let Some(params) = path_params(&route.path, &path) {
            matched_route = Some((route.handler.clone(), params));
            break;
        }
    }
    if matched_route.is_none() {
        path_matched = routes.iter().any(|r| path_params(&r.path, &path).is_some());
    }
    if let Some((handler, params)) = matched_route {
        let request_value =
            match request_value(&mut request, route_method, &path, query, params, line) {
                Ok((value, _)) => value,
                Err((status, message)) => {
                    bad_request(request, status, &message);
                    return;
                }
            };
        interpreter.steps = 0;
        let value = match interpreter.call_value(Value::Func(handler), vec![request_value], line) {
            Ok(value) => value,
            Err(error) => {
                eprintln!(
                    "[web] route handler failed:\n{}",
                    report(&error, &interpreter.source)
                );
                let _ = respond(
                    request,
                    500,
                    b"Internal Server Error\n".to_vec(),
                    "text/plain; charset=utf-8",
                    &empty_headers(),
                    head,
                );
                return;
            }
        };
        let (status, body, content_type, headers) = route_response(value);
        if body.len() > MAX_RESPONSE_BODY {
            let _ = respond(
                request,
                500,
                b"Response is too large\n".to_vec(),
                "text/plain; charset=utf-8",
                &empty_headers(),
                head,
            );
            return;
        }
        if let Err(e) = respond(
            request,
            status,
            body.into_bytes(),
            &content_type,
            &headers,
            head,
        ) {
            eprintln!("[web] could not send response: {}", e);
        }
        return;
    }
    if route_method == "GET" || route_method == "HEAD" {
        for mount in mounts.iter().rev() {
            let path_matches = if mount.prefix == "/" {
                true
            } else {
                path == mount.prefix
                    || path
                        .strip_prefix(&mount.prefix)
                        .is_some_and(|tail| tail.starts_with('/'))
            };
            if path_matches {
                if path == mount.prefix && mount.prefix != "/" {
                    let _ = respond(
                        request,
                        301,
                        Vec::new(),
                        "text/plain; charset=utf-8",
                        &string_dict([(
                            "location".into(),
                            Value::Str(format!("{}/", mount.prefix)),
                        )]),
                        head,
                    );
                    return;
                }
                let requested = if path == mount.prefix {
                    format!("{}/index.html", mount.prefix.trim_end_matches('/'))
                } else {
                    path.clone()
                };
                if let Some((bytes, content_type)) = static_file(mount, &requested) {
                    if let Err(e) =
                        respond(request, 200, bytes, content_type, &empty_headers(), head)
                    {
                        eprintln!("[web] could not send static file: {}", e);
                    }
                    return;
                }
            }
        }
    }
    if path_matched {
        let allow = routes
            .iter()
            .filter(|r| path_params(&r.path, &path).is_some())
            .map(|r| r.method.clone())
            .collect::<Vec<_>>()
            .join(", ");
        let _ = respond(
            request,
            405,
            b"Method Not Allowed\n".to_vec(),
            "text/plain; charset=utf-8",
            &string_dict([("allow".into(), Value::Str(allow))]),
            head,
        );
    } else {
        let _ = respond(
            request,
            404,
            b"Not Found\n".to_vec(),
            "text/plain; charset=utf-8",
            &empty_headers(),
            head,
        );
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn supports_options_for_preflight_routes() {
        assert!(supported_route_method("OPTIONS"));
        assert!(supported_route_method("GET"));
        assert!(!supported_route_method("TRACE"));
    }

    #[test]
    fn malformed_tls_pem_returns_errors_before_backend_startup() {
        assert!(validate_tls_certificate(b"", 1).is_err());
        assert!(validate_tls_certificate(
            b"-----BEGIN CERTIFICATE-----\nnot-base64!\n-----END CERTIFICATE-----\n",
            1
        )
        .is_err());
        assert!(validate_tls_private_key(b"", 1).is_err());
        assert!(validate_tls_private_key(
            b"-----BEGIN PRIVATE KEY-----\nnot-base64!\n-----END PRIVATE KEY-----\n",
            1
        )
        .is_err());
    }

    #[test]
    fn parses_query_and_form_pairs_with_decoding() {
        let parsed = parse_pairs("name=Kova+Lang&symbol=%26&empty=");
        assert_eq!(
            show(&value_field(&parsed, "name").unwrap(), false),
            "Kova Lang"
        );
        assert_eq!(show(&value_field(&parsed, "symbol").unwrap(), false), "&");
        assert_eq!(show(&value_field(&parsed, "empty").unwrap(), false), "");
    }

    #[test]
    fn dynamic_route_params_match_segments_and_decode_values() {
        let params =
            path_params("/users/:id/posts/:slug", "/users/42/posts/hello%20world").unwrap();
        assert_eq!(show(&value_field(&params, "id").unwrap(), false), "42");
        assert_eq!(
            show(&value_field(&params, "slug").unwrap(), false),
            "hello world"
        );
        assert!(path_params("/users/:id", "/users/42/posts").is_none());
    }

    #[test]
    fn response_helpers_return_validated_response_envelopes() {
        let response = make_response(
            "web_json",
            &[from_json(json!({"ready": true})), Value::Num(201.0)],
            1,
        )
        .unwrap();
        assert_eq!(number_field(&response, "status", 0), 201);
        assert_eq!(
            string_field(&response, "content_type").unwrap(),
            "application/json; charset=utf-8"
        );
        assert_eq!(string_field(&response, "body").unwrap(), "{\"ready\":true}");
        assert!(make_response("web_redirect", &[Value::Str("/bad\r\nheader".into())], 1).is_err());
    }

    #[test]
    fn static_mount_rejects_traversal_and_serves_mime_types() {
        let base = std::env::temp_dir().join(format!("kova-web-test-{}", std::process::id()));
        let _ = fs::remove_dir_all(&base);
        fs::create_dir_all(base.join("public")).unwrap();
        fs::write(base.join("public/index.html"), "<h1>hello</h1>").unwrap();
        let root = fs::canonicalize(base.join("public")).unwrap();
        let mount = StaticMount {
            prefix: "/".into(),
            root,
        };
        assert_eq!(
            static_file(&mount, "/index.html").unwrap().1,
            "text/html; charset=utf-8"
        );
        assert!(static_file(&mount, "/%2e%2e/secret").is_none());
        let _ = fs::remove_dir_all(base);
    }
}
