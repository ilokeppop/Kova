# Kova

**Made By Nibir Baruah**

GitHub: <https://github.com/ilokeppop/Kova>

A tiny programming language built from scratch. One Python file, no dependencies.

**New in 1.3: build Discord and Telegram bots in a few lines** (see [Making bots](#making-discord-and-telegram-bots)).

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

## Get Kova from GitHub (GitHub CLI)

The easiest way to download Kova, and to get updates later, is the
[GitHub CLI](https://cli.github.com/) (`gh`).

### 1. Install `gh` and `git`

| System | Commands |
|--------|----------|
| Debian / Ubuntu | `sudo apt install gh git` |
| Fedora | `sudo dnf install gh git` |
| Arch | `sudo pacman -S github-cli git` |
| macOS | `brew install gh git` |
| Windows | `winget install --id GitHub.cli` and `winget install --id Git.Git` |

On Windows, close and reopen the terminal afterwards so `gh` is found.
(If `apt` has no `gh` package, follow the
[official Linux install guide](https://github.com/cli/cli/blob/trunk/docs/install_linux.md).)

### 2. Log in (optional)

Downloading a public repository works without logging in. You only need this to
push changes or open pull requests:

```bash
gh auth login
```

Choose *GitHub.com*, *HTTPS*, and follow the browser prompt.

### 3. Download Kova

```bash
gh repo clone ilokeppop/Kova
cd Kova
```

If you see a folder called `kova-lang` inside, run `cd kova-lang` as well.
You are now in the folder that contains `kova.py`, so continue with
**Install on Linux** or **Install on Windows** below.

### Update later

```bash
cd Kova
git pull
```

Then run the installer again (`./install.sh` on Linux, `install.bat` on Windows).
If you only run Kova straight from the folder (Option C), `git pull` is all you need.

### Other handy `gh` commands

```bash
gh repo view ilokeppop/Kova --web          # open the repo in your browser
gh release list -R ilokeppop/Kova          # list releases (if any)
gh release download -R ilokeppop/Kova      # download the latest release files
gh repo fork ilokeppop/Kova --clone        # make your own copy to experiment with
gh issue create -R ilokeppop/Kova          # report a bug or idea
```

Prefer a one-line install without keeping the source? If `pyproject.toml` is at the top
of the repository, this works too: `pipx install git+https://github.com/ilokeppop/Kova.git`

---

## Install on Linux

Open a terminal in the folder that contains `kova.py` (the `Kova` folder from the GitHub step above).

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
| Web + data | `http_get` `http_post` `http` `json_parse` `json_stringify` `load_json` `save_json` `env` `load_env` `url_encode` `now` |
| Patterns | `re_match` `re_find_all` `re_replace` `choice` `shuffle` |
| Bots | `telegram` `discord` `bot_on` `bot_every` `bot_run` `bot_stop` `bot_info` `send` `reply` `send_embed` `reply_embed` `typing` `react` `delete_message` `discord_webhook` |
| Other | `type` `ask` `time` `sleep` `exit` `assert` `about` |

Built-in constants: `PI`, `E`.

## Making Discord and Telegram bots

Kova has bots built in. No extra packages, nothing to `pip install`.
Both platforms work the same way, so most code runs on either.

### 1. Get a token

**Telegram:** chat with [@BotFather](https://t.me/BotFather), send `/newbot`, copy the token.

**Discord:**

1. Open <https://discord.com/developers/applications> and click **New Application**, then the **Bot** tab.
2. Click **Reset Token** and copy it.
3. Switch **ON "Message Content Intent"** (otherwise Discord hides what people type).
4. **OAuth2 -> URL Generator**: tick scope `bot` and the permissions *Send Messages*, *Read Message History*, *Add Reactions*. Open the generated link to invite the bot to your server.

### 2. Keep the token secret

Put it in a file called `.env` next to your program (copy `examples/.env.example`):

```text
TELEGRAM_BOT_TOKEN=123456:your-token
DISCORD_TOKEN=your-token
```

and load it with `load_env()`. Never paste tokens into code you share, and never upload `.env`.
If a token leaks, reset it in the Discord portal / with @BotFather.

### 3. Write the bot

```text
load_env()
let bot = telegram()            # or: discord()

on bot "ready" as info
  print "Online as", info.name
end

on bot "!ping" as m             # "/ping" works too: commands accept ! or /
  reply(m, "Pong!")
end

on bot "!add" as m
  reply(m, f"{num(m.args[0]) + num(m.args[1])}")
end

bot_run(bot)                    # runs until you press Ctrl+C
```

Run it: `kova mybot.kova`. Full examples: `examples/telegram_bot.kova` and `examples/discord_bot.kova`.

### Events

| Event | Runs when | Handler gets |
|-------|-----------|--------------|
| `"ready"` | the bot is online | `info` (`name`, `id`, `platform`) |
| `"message"` | any message arrives | the message |
| `"!name"` or `"/name"` | someone sends that command | the message |
| `"command"` | any command arrives | the message |

Messages written by bots are ignored, so bots can't get into loops.
`on bot "message"` and a matching command handler both run for the same message.

You can also register handlers with functions: `bot_on(bot, "!ping", my_function)`.

### The message

Every handler receives a dictionary, the same on both platforms:

| Field | Meaning |
|-------|---------|
| `m.text` | the full text |
| `m.command` | command name without `!` or `/` (or `null`) |
| `m.args` | list of words after the command |
| `m.arg_text` | everything after the command, as one text |
| `m.author`, `m.username`, `m.author_id` | who wrote it |
| `m.mention` | text that pings the author |
| `m.chat` | the chat or channel id (use it with `send`) |
| `m.guild` | Discord server id (`null` on Telegram) |
| `m.is_dm` | `true` in a private chat |
| `m.mentioned` | `true` if the message mentions your bot |
| `m.platform` | `"telegram"` or `"discord"` |

### Sending and reacting

```text
reply(m, "text")                      # reply to a message
send(bot, m.chat, "text")             # send to any chat/channel id
reply_embed(m, {"title": "Hi", "description": "Hello!", "color": "#5865F2",
                "fields": [["Name", "Value"]], "footer": "Kova", "image": "https://..."})
typing(m)                             # show "typing..."
react(m, "👍")
delete_message(m)
discord_webhook(url, "text")          # post through a Discord webhook (no bot needed)
```

Long messages are split automatically (Discord 2000 characters, Telegram 4096).
On Telegram an embed is shown as formatted text (or a photo with a caption).

### Timers

```text
every bot 3600            # every hour
  print "still alive", now()
end
```

### Good to know

- A mistake inside a handler prints an error with the line number, and the bot **keeps running**.
- Dropped connections are repaired automatically (Discord resumes where it left off).
- Handlers run one at a time, so variables are safe to share. Use `save_json` / `load_json` to remember data between runs.
- `exit()` stops the whole program.
- Running 24/7 on Linux: `nohup kova mybot.kova > bot.log 2>&1 &`, or a `systemd` service.
  On Windows: run it in a terminal window, or use Task Scheduler ("Start a program": `kova`, argument `mybot.kova`).
- Common errors: *"Discord refused the intents"* means Message Content Intent is off (step 3);
  *"another copy of this bot is already running"* means a second Telegram instance uses the same token.

### Web requests and JSON

```text
let r = http_get("https://api.example.com/data", {"Authorization": "Bearer abc"})
print r.status, r.ok, r.json          # r.body is the raw text
let p = http_post("https://api.example.com/items", {"name": "pen"})
print json_stringify(r.json, true)    # pretty JSON text
```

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

Lists, dictionaries and calls can be split over several lines (trailing commas are fine):

```text
let user = {
  "name": "Ana",
  "tags": [1, 2, 3],
}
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
| `examples/` | Sample programs: hello, guessing game, imports, files, web/JSON, a Telegram bot, a Discord bot |

---

**Kova** - Made By Nibir Baruah
