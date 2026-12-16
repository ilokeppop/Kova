# Kova

**Made By Nibir Baruah**

A tiny programming language built from scratch. One Python file, no dependencies.

Variables, constants, math, text with `f"...{x}..."` interpolation, lists, dictionaries,
`if / elif / else`, `while`, `for`, `repeat`, functions that are real values (`fn(x) -> x * 2`),
`map / filter / reduce`, `try / catch / throw`, `import`, file reading/writing, and friendly
error messages with "did you mean?" hints and a **Problems** list that shows *all* your
syntax mistakes at once.

---

## Requirements

- **Python 3.8 or newer** (nothing else to install)

Check yours:

| System  | Command              |
|---------|----------------------|
| Linux   | `python3 --version`  |
| Windows | `py -3 --version` (or `python --version`) |

---

## Install on Linux

Open a terminal in the folder that contains `kova.py`.

### Option A: install script (easiest)

```bash
chmod +x install.sh
./install.sh
```

This copies Kova to `~/.local/bin/kova`. If the script says that folder is not on
your PATH, add this line to `~/.bashrc` (or `~/.zshrc`) and open a new terminal:

```bash
export PATH="$HOME/.local/bin:$PATH"
```

To install for all users instead: `sudo ./install.sh /usr/local/bin`

### Option B: pip / pipx

```bash
# pipx handles PATH for you (Debian/Ubuntu: sudo apt install pipx)
pipx install .
pipx ensurepath
```

or, with plain pip: `python3 -m pip install --user .`
(on newer distros that block this, use pipx or a virtual environment).

### Option C: no install

```bash
python3 kova.py examples/hello.kova
```

### Check it worked

```bash
kova --version
kova examples/hello.kova
```

### Uninstall

```bash
rm ~/.local/bin/kova          # Option A
pipx uninstall kova-lang      # Option B
```

---

## Install on Windows

### Step 1: get Python (skip if you have it)

Download it from <https://www.python.org/downloads/> and **tick "Add python.exe to PATH"**
in the installer, or run in PowerShell:

```powershell
winget install Python.Python.3.12
```

### Option A: install.bat (easiest)

Put `kova.py` and `install.bat` in the same folder, then double-click
`install.bat` (or run it from Command Prompt). It copies Kova to
`%LOCALAPPDATA%\Kova` and adds that folder to your user PATH.

Open a **new** Command Prompt or PowerShell window and check:

```bat
kova --version
kova examples\hello.kova
```

### Option B: pip / pipx

In the folder that contains `pyproject.toml`:

```bat
py -m pip install pipx
py -m pipx ensurepath
pipx install .
```

or `py -m pip install --user .` (you may need to add Python's `Scripts` folder
to PATH; `pipx ensurepath` does this for you).

### Option C: no install

```bat
py kova.py examples\hello.kova
```

### Uninstall

Delete the folder `%LOCALAPPDATA%\Kova`, then remove it from your PATH
(Start menu, search "Edit environment variables for your account", select `Path`, Edit).
For Option B: `pipx uninstall kova-lang`.

---

## Running programs

```text
kova FILE.kova          run a program
kova --check FILE.kova  list problems without running
kova --repl             interactive mode (type 1 + 2 and press Enter)
kova                    run the built-in demo
kova --version          show the version
kova --about            about this language
```

(If you didn't install, replace `kova` with `python3 kova.py` on Linux or `py kova.py` on Windows.)

Save programs with the `.kova` extension.

---

## The language in 2 minutes

```text
# this is a comment
let name = "Ana"                 # make a variable
name = "Bo"                      # change it
let n = 5
n += 1                           # also -=  *=  /=
print "Hi,", name, n * 2         # print (commas add spaces)
input age "Your age? "           # read input (numbers are detected)

if n > 5 then                    # if / elif / else
  print "big"
elif n == 5 then
  print "five"
else
  print "small"
end
if n > 1 then print "one-liner" end

while n > 0 do                   # loops
  n -= 2
end

for i in range(1, 4) do          # for works on lists, text, dictionaries
  if i == 2 then continue end    # continue / break
  print i
end

func add(a, b)                   # functions
  return a + b
end
print add(2, 3)

let nums = [3, 1, 2]             # lists
nums[0] = 9
push(nums, 7)
print sort(nums), nums[-1], len(nums)

let p = {"name": "Ana", "age": 30}   # dictionaries
p["age"] += 1
print p["name"], keys(p), has(p, "age")

try                              # error handling
  throw "something broke"
catch err
  print "caught:", err
end

import "mathlib.kova"            # load another file (see examples/)

# --- new in 1.2 ---
const GREETING = "Hi"            # constants can't be changed (PI and E are built in)
print f"{GREETING}, {name}! 2^10 = {2 ^ 10}"   # f-text: any expression inside { }
print 17 // 5, 17 % 5, 2 ^ 3    # whole-number division, remainder, power

repeat 3 do                      # run a block N times
  print "hello"
end

let double = fn(x) -> x * 2      # functions are values
print map(double, [1, 2, 3])                      # [2, 4, 6]
print filter(fn(x) -> x > 1, [1, 2, 3])           # [2, 3]
print reduce(fn(a, b) -> a + b, [1, 2, 3], 0)     # 6

let car = {"brand": "Volvo", "year": 2020}
car.year += 1                    # dot access works like car["year"]
print car.brand, car.year
let ops = {"add": fn(a, b) -> a + b}
print ops.add(2, 3)              # call a function stored in a dictionary
```

Operators: `+ - * / // % ^`, `== != < > <= >=`, `and or not`, `in`.
Values: numbers, text (`"double"` or `'single'` quotes), `true`/`false`, `null`, lists,
dictionaries, functions.
Text can be joined with `+`, repeated with `*`, indexed with `s[0]`, and
supports `\n` and `\t`.

### Built-in functions

| Group | Functions |
|-------|-----------|
| Text | `len` `str` `upper` `lower` `title` `trim` `split` `join` `replace` `slice` `index_of` `count` `starts_with` `ends_with` `pad_left` `pad_right` `chr` `ord` |
| Numbers | `num` `int` `abs` `round` `floor` `ceil` `sqrt` `pow` `sin` `cos` `tan` `log` `exp` `clamp` `min` `max` `sum` `random(a, b)` |
| Lists | `range` `push` `pop` `insert` `sort` `sort_by` `reverse` `unique` `contains` `enumerate` `zip` `any` `all` `copy` `slice` `index_of` `count` |
| Functions | `map` `filter` `reduce` `sort_by` |
| Dictionaries | `keys` `values` `items` `has` `remove` `copy` |
| Files | `read_file` `write_file` `append_file` `file_exists` |
| Other | `type` `ask` `time` `sleep` `exit` `assert` `about` |

Built-in constants: `PI`, `E`.

---

## Errors and Problems

Syntax mistakes are collected **before** the program runs and shown together:

```text
Problems (3):
  line 2: Syntax error: Expected a variable name but found '='
      2 | let = 3
  line 3: Syntax error: Text is missing its closing quote
      3 | print "hi
  line 9: Syntax error: 'if' block is never closed (missing 'end')
      9 | if x > 2 then
```

Runtime errors stop the program with the line number and the offending line
(and the file name if the error happened inside an imported file):

```text
  line 4: Runtime error: Can't divide by zero
      4 | print a / b
```

Typos get a hint:

```text
  line 2: Runtime error: Unknown variable 'scroes' - did you mean 'scores'?
```

Infinite loops and endless recursion are stopped automatically.

---

## Troubleshooting

| Problem | Fix |
|---------|-----|
| `kova: command not found` (Linux) | Add `~/.local/bin` to PATH (see Option A), then open a new terminal. |
| `'kova' is not recognized` (Windows) | Close and reopen the terminal after installing; make sure Python is installed. |
| `python` opens the Microsoft Store (Windows) | Install Python from python.org, or use `py` instead of `python`. |
| `externally-managed-environment` (Linux pip) | Use `pipx install .` or Option A. |
| Weird characters in output (Windows) | Use Windows Terminal, or run `chcp 65001` first. |

## Upgrading from Mini

Kova is the new name of Mini. Programs use the `.kova` extension and the command is `kova`.
If you installed Mini before, delete the old `mini` command (see Uninstall) and install Kova.
The language is backwards compatible, so old programs only need the file extension changed.

## Files

| File | What it is |
|------|------------|
| `kova.py` | The whole language (lexer, parser, interpreter, REPL) |
| `install.sh` / `install.bat` | One-step installers for Linux and Windows |
| `pyproject.toml` | Lets you `pip install .` / `pipx install .` |
| `examples/` | Sample programs: hello, guessing game, imports, files |

---

**Kova** - Made By Nibir Baruah
