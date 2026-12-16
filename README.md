# Kova

**Made By Nibir Baruah**

GitHub: <https://github.com/ilokeppop/Kova>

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

The built-in library includes common text and numeric helpers, list/dictionary operations, `map`, `filter`, `reduce`, file I/O, JSON, environment access, regular expressions, and time utilities. See `src/main.rs` for the current built-in function set.

> **Compatibility note:** this is the native Rust port. Network request helpers and Discord/Telegram bot integrations from the earlier Python release have not been ported, and some less-common legacy built-ins may not yet be available. The previous `kova.py` implementation remains available in this repository's Git history; programs relying on those APIs can use that revision or be adapted.

## Examples

- `examples/hello.kova` — first program
- `examples/features.kova` — collections, functions, and interpolation
- `examples/guess.kova` — loops and input
- `examples/files.kova` — file access
- `examples/modules.kova` and `examples/mathlib.kova` — imports and functions

Run one with `kova examples/hello.kova` or `cargo run --release -- examples/hello.kova`.

## Watermark and project information

The author watermark is intentionally retained as **Made By Nibir Baruah**. It appears in the command banner, `--version`, `--about`, and `about()`; the Rust release version is `2.0.0`.
