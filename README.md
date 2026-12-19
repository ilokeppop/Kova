<p align="center">
  <a href="https://kovacode.vercel.app"><img src="assets/kova-mark.svg" width="88" alt="Kova logo"></a>
</p>

<h1 align="center">Kova</h1>

<p align="center"><strong>Made By Nibir Baruah</strong></p>

<p align="center">
  <a href="https://kovacode.vercel.app"><img src="https://img.shields.io/badge/Website-kovacode.vercel.app-b7f36b?style=for-the-badge&logo=vercel&logoColor=090c09" alt="Kova website: kovacode.vercel.app"></a>
  <a href="https://github.com/ilokeppop/Kova"><img src="https://img.shields.io/badge/Source-GitHub-24292f?style=for-the-badge&logo=github" alt="Kova source on GitHub"></a>
</p>

> **Official website:** [kovacode.vercel.app](https://kovacode.vercel.app)

Kova is a small programming language with a native Rust interpreter. The original Python interpreter has been replaced by a compiled Rust executable; build once in release mode and run `.kova` programs directly.

In a local smoke benchmark (five process runs, each executing the same 100,000-iteration Kova `while` loop), the Rust release executable had a 23.5 ms median versus 514.5 ms for the previous Python 1.3.0 interpreter, about 22× faster on that workload. This is a small interpreter-loop comparison, not a general benchmark across every Kova program.

## Requirements

- Rust and Cargo (the stable toolchain). Install them with [rustup](https://rustup.rs/).
- A C build toolchain may be required by dependencies on some platforms.

Check the installation:

```sh
rustc --version
cargo --version
```

## Get the source

Install Git and clone the repository:

```sh
git clone https://github.com/ilokeppop/Kova.git
cd Kova
```

Or download and extract the repository ZIP from GitHub, then open a terminal in the extracted `Kova` folder.

## Build and install

### Run directly from the repository

```sh
cargo run --release -- examples/hello.kova
cargo run --release -- --version
```

### Install the `kova` command

From the repository root, install the optimized executable into Cargo's binary directory:

```sh
cargo install --path . --locked
```

Cargo normally installs `kova` to `~/.cargo/bin` on Linux/macOS or `%USERPROFILE%\\.cargo\\bin` on Windows. If your shell cannot find it, add that folder to `PATH`, then open a new terminal.

You can also build without installing:

```sh
cargo build --release
```

The executable is `target/release/kova` on Linux/macOS and `target\\release\\kova.exe` on Windows. For a local install that uses the provided helper, run `./install.sh` on Linux/macOS or `install.bat` on Windows from the repository root.

### Update or uninstall

Update a source checkout and reinstall:

```sh
git pull
cargo install --path . --locked --force
```

Remove an installation made by Cargo with:

```sh
cargo uninstall kova-lang
```

## Run Kova

```text
kova FILE.kova          run a program
kova --check FILE.kova  check syntax without running it
kova --repl             start the interactive prompt
kova                    run the built-in demo
kova --version          print version and author watermark
kova --about            print project information
kova --help             show command usage
```

Using Cargo without installing:

```sh
cargo run --release -- examples/hello.kova
cargo run --release -- --check examples/hello.kova
```

Save programs with the `.kova` extension. Imports are resolved relative to the running program's directory; when an extension is omitted, `.kova` is tried.

## Language overview

```text
# Variables and output
let name = "Ana"
const TAX = 0.2
print "Hello,", name

# Conditions and loops
if TAX > 0 then
  print f"tax is {TAX}"
else
  print "no tax"
end

for i in range(1, 4) do
  print i
end

# Functions, lists, dictionaries and closures
func square(n)
  return n * n
end
let values = [1, 2, 3]
let person = {"name": "Ana", "age": 30}
print map(fn(x) -> x * x, values)
print person.name, square(5)

# Errors
try
  throw "something went wrong"
catch problem
  print problem
end
```

Implemented syntax includes variables and constants; numbers, text, booleans, null, lists and dictionaries; arithmetic, comparisons, membership and boolean operators; `if / elif / else`, `while`, `for`, `repeat`, `break` and `continue`; named functions and expression lambdas; `try / catch / throw`; imports; f-text interpolation; and syntax-check, REPL, and demo modes.

The built-in library includes common text and numeric helpers, list/dictionary operations, `map`, `filter`, `reduce`, file I/O, JSON, environment access, regular expressions, time utilities, outbound HTTP and HTTPS-only API requests, a native web server, and Discord/Telegram bot APIs.

## HTTP requests

`http_get(url, headers?)`, `http_post(url, body?, headers?)`, and `http(method, url, body?, headers?)` accept HTTP or HTTPS URLs. The HTTPS-only counterparts `https_get(url, headers?)`, `https_post(url, body?, headers?)`, and `https(method, url, body?, headers?)` require a valid `https://` URL and reject plaintext HTTP before connecting. They use the system/web PKI roots through Kova's Rustls-backed client and validate the server certificate; they do not provide an option to disable certificate verification.

All request helpers return a dictionary with `status`, `ok`, `body`, `json`, and lower-case `headers` fields. Dictionary/list request bodies are sent as JSON; other bodies are sent as text. HTTP error responses (such as 404) are returned normally, while connection and timeout errors raise a Kova runtime error. `discord_webhook(url, text)` posts a Discord webhook message and returns its HTTP status.

```text
let response = http_get("https://api.example.com/status")
if response.ok then
  print response.json
else
  print "HTTP status:", response.status, response.body
end

let created = http_post("https://api.example.com/items", {"name": "Kova"})

# HTTPS-only client: fails immediately if the URL uses http://
let secure_response = https_get("https://api.example.com/status", {"accept": "application/json"})
let secure_created = https_post("https://api.example.com/items", {"name": "Kova"})
```

## Build websites with Kova

Kova can serve small websites and JSON APIs directly. Create an app with `web_app()`, register GET/POST/PUT/PATCH/DELETE/OPTIONS handlers using `web_get`, `web_post`, `web_put`, `web_patch`, `web_delete`, `web_options`, or the generic `web_route(app, method, path, handler)`, then start it with `web_listen(app, port)`, `web_listen(app, host, port)`, or the TLS-enabled `web_listen_tls(app, port, certificate, key)` / `web_listen_tls(app, host, port, certificate, key)`. Route callbacks take one request dictionary and may return HTML/text, a JSON-compatible value, or a response made with a helper.

Request dictionaries contain `method`, `path`, `secure`, `query`, `params`, `headers`, `body`, `json`, and `form`. `secure` is true when the connection to Kova itself uses TLS; it is not inferred from reverse-proxy headers. Paths support named segments such as `/users/:id`; query strings and URL-encoded forms are decoded. Use `web_html(body, status?)`, `web_text(body, status?)`, `web_json(value, status?)`, `web_response(body, status?, content_type?, headers?)`, and `web_redirect(url, status?)` to control responses. A plain returned string is HTML; a returned list or dictionary is JSON. `html_escape(value)` escapes text before interpolating user input into HTML.

Mount a directory with `web_static(app, "/assets", "public")`. Kova checks canonical paths to block traversal outside the configured folder and serves common web MIME types. The server is synchronous and handles one request at a time; request bodies are limited to 1 MiB and static/response bodies to 10 MiB. `web_stop(app)` can stop the listener from a route handler.

For a cross-origin browser API, register `web_options` to answer preflight requests and return the appropriate `Access-Control-Allow-*` headers with `web_response`. Also include `Access-Control-Allow-Origin` on the actual API response. Match allowed origins to your frontend; avoid reflecting arbitrary `Origin` values.

### Native HTTPS

`web_listen_tls` reads a PEM certificate chain and matching PEM private key, then serves the same Kova routes over TLS. Rustls accepts unencrypted PKCS#8 (`BEGIN PRIVATE KEY`) or RSA PKCS#1 (`BEGIN RSA PRIVATE KEY`) PEM keys; encrypted or unsupported keys are rejected as Kova runtime errors. Relative certificate and key paths are resolved from the `.kova` program's directory; absolute paths are also accepted. Kova does not issue or renew certificates, so production sites need a trusted certificate and a renewal plan. Keep private keys out of source control and restrict their filesystem permissions. A reverse proxy remains a good choice for certificate automation, concurrency, and other production operations.

For a local-only test certificate, create `localhost-cert.pem` and `localhost-key.pem` with OpenSSL:

```sh
openssl req -x509 -newkey rsa:2048 -nodes -keyout examples/localhost-key.pem -out examples/localhost-cert.pem -days 2 -subj "/CN=localhost" -addext "subjectAltName=DNS:localhost,IP:127.0.0.1"
cargo run --release -- examples/https_site.kova
curl --cacert examples/localhost-cert.pem https://localhost:8443/
```

The `examples/https_site.kova` listener expects those certificate files beside the example. The generated self-signed certificate is for local testing only; use a certificate trusted by clients for public HTTPS.

```text
let app = web_app()

func home(request)
  let name = "visitor"
  if "name" in request.query then
    name = html_escape(request.query.name)
  end
  return web_html("<h1>Hello, " + name + "</h1>")
end

func create(request)
  return web_json({"created": true, "data": request.json}, 201)
end

web_get(app, "/", home)
web_get(app, "/users/:id", fn(request) -> web_json({"id": request.params.id}))
web_post(app, "/api/items", create)
web_static(app, "/assets", "public")
web_listen(app, "127.0.0.1", 8080)
```

Try the complete example from the repository root with `cargo run --release -- examples/site.kova`, then open `http://127.0.0.1:8080`. The example also serves `examples/site/public/site.css` and exposes a JSON echo endpoint at `POST /api/echo`.

## Discord and Telegram bots

Set `TELEGRAM_BOT_TOKEN` or `DISCORD_TOKEN` in the environment, or pass a token to `telegram(token)` / `discord(token, intents?)`. The alternate environment names `TELEGRAM_TOKEN` and `DISCORD_BOT_TOKEN` are also accepted. Bot requests use Telegram long polling and Discord Gateway v10; the interpreter remains inside `bot_run(bot)` until `bot_stop(bot)` is called or the process is interrupted. Optional endpoint overrides are `KOVA_TELEGRAM_API`, `KOVA_DISCORD_API`, and `KOVA_DISCORD_GATEWAY` (useful for compatible gateways and local mock testing).

```text
let bot = telegram()

on bot "ready" as info
  print "Connected to Telegram as", info.name
end

on bot "!ping" as message
  reply(message, "pong")
end

every bot 3600
  print "Bot is still running"
end

bot_run(bot)
```

Supported event keys are `"ready"`, `"message"`, `"command"`, and command-specific keys such as `"!ping"` or `"/start"`; `bot_on(bot, event, fn)` and `bot_every(bot, seconds, fn)` provide equivalent function-based registration. A message handler receives a dictionary containing the text, parsed command and arguments, platform, message/chat/author identifiers, mention flags, and its `bot` handle. Messaging helpers are `send(bot, chat, text)`, `send_embed(bot, chat, embed)`, `reply(message, text)`, `reply_embed(message, embed)`, `typing(message)`, `react(message, emoji)`, and `delete_message(message)`. Embeds accept a description string or a dictionary with title, description, fields, footer, image, URL, and (on Discord) color.

Some less-common legacy built-ins may not yet be available. The earlier Python implementation remains available in this repository's Git history for reference.

## Examples

- `examples/hello.kova` — first program
- `examples/features.kova` — collections, functions, and interpolation
- `examples/guess.kova` — loops and input
- `examples/files.kova` — file access
- `examples/modules.kova` and `examples/mathlib.kova` — imports and functions
- `examples/site.kova` and `examples/site/public/site.css` — routes, JSON, and static files
- `examples/https_site.kova` — native HTTPS server using local PEM certificate/key files
- `examples/https_api.kova` — verified HTTPS API request with `https_get`

Run one with `kova examples/hello.kova` or `cargo run --release -- examples/hello.kova`.

## Watermark and project information

The author watermark is intentionally retained as **Made By Nibir Baruah**. It appears in the command banner, `--version`, `--about`, and `about()`; the current Rust version is `2.4.0`. The Kova website is [kovacode.vercel.app](https://kovacode.vercel.app).
