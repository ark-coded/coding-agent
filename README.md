# ark

A small CLI coding agent I built on top of Groq (`openai/gpt-oss-120b`). It reads and writes files, asks before doing risky stuff, and keeps project notes in `AGENT.md` so you don't have to repeat context every session. Auto fetches for updates and asks you if you want to update or not (can be ran without updating too).

## What it does

* Runs a tool-calling loop (capped at 20 steps) using `AsyncGroq`.
* Reads files with line numbers/offsets and writes files (creating parent folders if needed).
* Pauses with `human_confirm` before destructive actions, config/secret edits, or side-effecting commands.
* Saves facts and conventions to `AGENT.md` in whatever folder you're working in.
* Prompts for `GROQ_API_KEY` on first run if it isn't set yet, and saves it to `%APPDATA%\ark\.env` (or `~/.config/ark/.env` on macOS/Linux).
* Tells you instructions to update if you agree to update to the latest version.

## Files in this folder

```text
agent/
├── agent.py
├── pyproject.toml
├── install.ps1
├── install.sh
├── .example.env
├── .gitignore
└── README.md
```

## Install

### Windows (PowerShell)

```powershell
git clone github.com/ark-coded/coding-agent.git
cd coding-agent
.\install.ps1
```

If you want it in a specific venv instead of default Python:

```powershell
.\install.ps1 -PythonExe "C:\path\to\.venv\Scripts\python.exe"
```

### macOS / Linux

```bash
git clone github.com/ark-coded/coding-agent
cd coding-agent
chmod +x install.sh
./install.sh
```

### If Windows says `'ark' is not recognized`

`pip` often drops `ark.exe` into your user `Scripts` folder instead of system `PATH`.

1. Find the folder:

   ```powershell
   python -c "import sysconfig; print(sysconfig.get_path('scripts', 'nt_user'))"
   ```
2. Add it to your User `PATH` (write the path that comes from the above command in place of <SCRIPTS_DIR> and then just copy paste line by line):

   ```powershell
   $scripts = "<SCRIPTS_DIR>"
   $userPath = [Environment]::GetEnvironmentVariable("Path", "User")
   if ($userPath -notlike "*$scripts*") {
       [Environment]::SetEnvironmentVariable("Path", "$userPath;$scripts", "User")
   }
   ```
3. Open a fresh terminal and run `where.exe ark`, then `ark`.

## Usage

`cd` into a project and run:

```text
ark
```

Type `exit` or hit `Ctrl+C` to leave.

## Quick fixes

* **401 invalid API key:** An old or placeholder `GROQ_API_KEY` in your shell or Windows env vars is probably winning. Check `$env:GROQ_API_KEY` and clear it if needed.
* **Running the wrong `ark`:** Check `where.exe ark` (or `which ark`) to make sure you aren't hitting an old shim.