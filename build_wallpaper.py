#!/usr/bin/env python3
"""Build a 16:10 (3456x2160) developer-team terminal wallpaper.

Real HTML/CSS rendered in headless Chrome with the locally installed
JetBrains Mono, so every glyph comes from the font engine: crisp, correctly
shaped, perfectly legible text.

Layout engine
-------------
* A shared line height is derived from the tightest column.
* Each column fills the grid by sharing leftover height between its
  non-packed panels, proportionally to their row counts.
"""
import argparse
import base64
import html
import json
import os
from pathlib import Path
import random
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
VARIANTS_DIR = ROOT / "variants"
FONT_DIR = Path(os.getenv("WALLPAPER_FONT_DIR", "~/Library/Fonts")).expanduser()
MAC_CHROME = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")

W, H = 3456, 2160
PAD = 20
TOPBAR_H = 46
BOTBAR_H = 40
GAP = 10
COLS = [530, 530, 550, 620, 556, 580]

FS = 16           # body font size
TITLE_FS = 17
CHROME_PX = 60    # panel chrome: title bar + body padding + borders

# ---------------------------------------------------------------- palette
BG = "#05070A"
BORDER = "rgba(77,216,255,.13)"
GREEN = "#33FF66"
AMBER = "#FFC24B"
CYAN = "#4DD8FF"
GREY = "#A8B3BE"
DIM = "#6B7684"
RED = "#FF6B6B"
PINK = "#FF79C6"
BOLD = "#E8EEF4"


def b64(path):
    with open(path, "rb") as f:
        return base64.b64encode(f.read()).decode()


def esc(t):
    return html.escape(t, quote=False)


KW = {"if", "then", "else", "elif", "fi", "for", "do", "done", "while",
      "echo", "exit", "source", "return", "set", "export", "local", "case",
      "esac", "function", "in", "sudo", "read", "shift"}
CMDS = {"tar", "find", "mkdir", "rm", "cp", "mv", "cat", "grep", "awk", "sed",
        "date", "npm", "yarn", "pnpm", "git", "docker", "kubectl", "make",
        "python3", "pip", "brew", "apt", "curl", "wget", "rsync", "scp", "ssh",
        "tmux", "zsh", "bash", "kill", "ps", "df", "du", "free", "top", "htop",
        "open", "defaults", "mdfind", "pbcopy", "pbpaste", "sw_vers",
        "system_profiler", "screencapture", "say", "caffeinate", "lsof",
        "pkill", "ditto", "diskutil", "launchctl", "networkQuality", "mas",
        "qlmanage", "uptime", "uname", "systemctl", "journalctl", "snap",
        "chmod", "chown", "unzip", "crontab", "docker-compose"}

TOKEN_RE = re.compile(
    r"(#[^\n]*)|(\"[^\"]*\")|('[^']*')|(\$\{[^}]*\}|\$[A-Za-z_][A-Za-z0-9_]*)"
    r"|(\b\d+(?:\.\d+)?\b)|([A-Za-z_][A-Za-z0-9_.-]*)|(\s+)|(.)"
)


def sh_highlight(line):
    """Tiny bash-ish highlighter: comment / string / var / keyword / cmd.

    Whitespace is wrapped in its own span: inside a flex row a bare
    whitespace-only text node would be dropped by the layout engine.
    """
    out = []
    first_word = True
    for m in TOKEN_RE.finditer(line):
        comment, dq, sq, var, num, word, ws, other = m.groups()
        if comment:
            out.append(f'<span style="color:{DIM}">{esc(comment)}</span>')
        elif dq or sq:
            out.append(f'<span style="color:{AMBER}">{esc(dq or sq)}</span>')
        elif var:
            out.append(f'<span style="color:{CYAN}">{esc(var)}</span>')
        elif num:
            out.append(f'<span style="color:{PINK}">{esc(num)}</span>')
        elif word:
            if word in KW:
                out.append(f'<span style="color:{PINK}">{esc(word)}</span>')
            elif first_word and word in CMDS:
                out.append(f'<span style="color:{GREEN}">{esc(word)}</span>')
            else:
                out.append(f'<span style="color:{GREY}">{esc(word)}</span>')
            first_word = False
        elif ws:
            out.append(f'<span class="ws">{esc(ws)}</span>')
        else:
            out.append(esc(other))
            first_word = False
    return "".join(out)


CHAR_W = 10.0  # JetBrains Mono advance width at FS=16 (measured: 0.625 em)
KEY_GAP = 20   # gutter between the command column and its description


def kv_width(pairs):
    """Pixel width a two-column command/description block needs."""
    key_w = max(len(k) for k, _ in pairs)
    desc_w = max(len(v) for _, v in pairs)
    return key_w * CHAR_W + KEY_GAP + desc_w * CHAR_W


def rows_kv(pairs, key_color=GREEN, desc_color=GREY):
    key_w = max(len(k) for k, _ in pairs)
    out = []
    for k, v in pairs:
        out.append(
            '<div class="row"><span class="k" style="width:{w}px;color:{c}">{t}</span>'
            '<span class="v" style="color:{dc}">{d}</span></div>'.format(
                w=round(key_w * CHAR_W + KEY_GAP, 1), c=key_color, t=esc(k),
                dc=desc_color, d=esc(v)))
    return "".join(out)


def rows_plain(lines, color=GREY):
    return "".join(f'<div class="row" style="color:{color}">{esc(t)}</div>' for t in lines)


def rows_code(lines):
    return "".join(f'<div class="row">{sh_highlight(t)}</div>' for t in lines)


def sparkline(values, w, h, color, seed=0):
    rnd = random.Random(seed)
    vals = [v * 0.55 + rnd.random() * 0.45 for v in values]
    mx = max(vals) or 1
    step = w / (len(vals) - 1)
    pts = " ".join(f"{i*step:.1f},{h - (v/mx)*(h-3) - 1.5:.1f}" for i, v in enumerate(vals))
    area = f"0,{h} " + pts + f" {w},{h}"
    return (
        f'<svg class="spark" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
        f'<polygon points="{area}" fill="{color}" opacity=".10"/>'
        f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="1.6"/></svg>'
    )


def bars(values, colors):
    out = []
    for i, (label, pct, text) in enumerate(values):
        out.append(
            f'<div class="bar-row"><span class="bl" style="color:{GREY}">{esc(label)}</span>'
            f'<span class="bt"><i style="width:{pct}%;background:{colors[i % len(colors)]}"></i></span>'
            f'<span class="bv" style="color:{BOLD}">{esc(text)}</span></div>'
        )
    return "".join(out)


# ---------------------------------------------------------------- content
TREE = [
    ("~/Developer/dotfiles", CYAN),
    ("├── .config/", GREY), ("│   └── neovim/", GREY), ("│       └── init.lua", GREY),
    ("├── .zshrc", GREY), ("├── .tmux.conf", GREY), ("├── .gitconfig", GREY),
    ("├── .nvim/", GREY), ("├── .vimrc", GREY), ("├── .aliases", GREY),
    ("├── .functions", GREY), ("├── .p10k.zsh", GREY), ("├── .tmux/", GREY),
    ("├── scripts/", GREY), ("│   ├── monitor.sh", DIM), ("│   ├── backup.sh", DIM),
    ("│   └── deploy.sh", DIM), ("└── README.md", GREY),
]

ZSHRC = [
    'export EDITOR="nvim"',
    'export VISUAL="nvim"',
    'export PATH="$HOME/.local/bin:$PATH"',
    'export PATH="/opt/homebrew/bin:$PATH"',
    'export FZF_DEFAULT_OPTS="--height 40%"',
    'ZSH_THEME="powerlevel10k"',
    'POWERLEVEL9K_MODE="nerdfont-complete"',
    'POWERLEVEL9K_LEFT_PROMPT=(dir vcs newline)',
    'POWERLEVEL9K_RIGHT_PROMPT=(status time)',
    'plugins=(',
    '  zsh-autosuggestions',
    '  zsh-syntax-highlighting',
    ')',
    'zstyle \':completion:*\' menu select',
    'source $ZSH/oh-my-zsh.sh',
    'source ~/.p10k.zsh',
    'setopt AUTO_CD',
]

GITCONFIG = [
    "[user]",
    "  name = Developer",
    "  email = dev@example.com",
    "[alias]",
    "  st = status",
    "  co = checkout",
    "  br = branch",
    "  lg = log --oneline --graph --all",
    "[init]",
    "  defaultBranch = main",
    "[core]",
    "  editor = nvim",
    "[color]",
    "  ui = auto",
    "[merge]",
    "  conflictstyle = diff3",
]

TMUX = [
    "# ~/.tmux.conf",
    "set -g history-limit 50000",
    "set -g mouse on",
    "set -g base-index 1",
    "setw -g pane-base-index 1",
    "set -g prefix C-a",
    "setw -g mode-keys vi",
    "bind | split-window -h -c '#{pane_current_path}'",
    "bind - split-window -v -c '#{pane_current_path}'",
    "bind h select-pane -L",
    "bind l select-pane -R",
    "bind n split-window -d -t '#{pane_id}'",
    "set -sg escape-time 0",
    "setw -g aggressive-resize on",
]

LINUX = [
    ("ls -la", "list all files"),
    ("cd /path/to/dir", "change directory"),
    ("pwd", "print working directory"),
    ("cat file.txt", "show file content"),
    ("less file.txt", "view file with pager"),
    ("grep -r \"text\"", "search text in files"),
    ("find . -name \"*.log\"", "find file by name"),
    ("ps aux", "list running processes"),
    ("top", "real-time process monitor"),
    ("htop", "interactive process viewer"),
    ("df -h", "disk space usage"),
    ("du -sh *", "folder sizes"),
    ("free -h", "memory usage"),
    ("uptime", "system uptime"),
    ("uname -a", "kernel info"),
    ("systemctl status svc", "service status"),
    ("journalctl -u svc -f", "follow service logs"),
    ("apt update", "refresh package index"),
    ("apt install pkg", "install package (Linux)"),
    ("sudo apt upgrade", "upgrade packages"),
    ("chmod +x script.sh", "make executable"),
    ("chown user:group file", "change owner"),
    ("kill -9 <pid>", "force kill process"),
    ("tar -czf a.tgz dir", "create archive"),
    ("unzip -l a.zip", "list archive"),
    ("rsync -av src/ dst/", "sync folders"),
    ("ssh user@host", "remote shell"),
    ("scp file host:", "copy over ssh"),
    ("curl -O url", "download file"),
    ("crontab -e", "edit cron jobs"),
]

MACOS = [
    ("brew install pkg", "install package (macOS)"),
    ("brew upgrade", "upgrade packages"),
    ("brew list", "list installed packages"),
    ("brew services list", "list brew services"),
    ("brew doctor", "check brew health"),
    ("open -a Safari", "open app (macOS)"),
    ("open .", "open current folder"),
    ("defaults read", "read macOS prefs"),
    ("defaults write key val", "change macOS pref"),
    ("mdfind \"name\"", "spotlight search"),
    ("osascript -e", "run AppleScript"),
    ("pbcopy < file.txt", "copy to clipboard"),
    ("pbpaste", "paste from clipboard"),
    ("pmset -g batt", "battery status"),
    ("sw_vers", "macOS version"),
    ("system_profiler", "hardware info"),
    ("screencapture -x s.png", "take screenshot"),
    ("say \"text\"", "speak text"),
    ("caffeinate -i", "prevent sleep"),
    ("tmux new -s dev", "start named session"),
    ("tmux attach -t dev", "rejoin session"),
    ("pkill -f name", "kill by name"),
    ("lsof -i :3000", "find port owner"),
    ("ditto src/ dst/", "copy directory"),
    ("launchctl list", "list services"),
    ("networkQuality", "test network speed"),
]

ONELINERS = [
    ("echo $PATH", "print PATH entries"),
    ("history | grep foo", "search history"),
    ("du -sh * | sort -hr", "largest entries first"),
    ("ps aux --sort=-%cpu", "top by cpu usage"),
    ("lsof -i -P -n | grep LISTEN", "listening ports"),
    ("diff -u a.txt b.txt", "compare two files"),
    ("jq '.items[0]' data.json", "read json field"),
    ("find . -type f -mtime +7", "older files"),
]

SHORTCUTS = [
    ("Ctrl + C", "cancel current line"),
    ("Ctrl + A", "start of line"),
    ("Ctrl + E", "end of line"),
    ("Ctrl + K", "kill to end of line"),
    ("Ctrl + U", "clear the line"),
    ("Ctrl + W", "delete previous word"),
    ("Ctrl + R", "search command history"),
    ("Ctrl + Y", "paste the buffer"),
    ("Ctrl + T", "transpose two words"),
    ("Ctrl + L", "clear the terminal"),
    ("Ctrl + Z", "suspend the process"),
    ("Ctrl + D", "exit the shell"),
    ("Alt + .", "insert last argument"),
    ("Alt + B", "move word left"),
    ("Alt + F", "move word right"),
    ("Cmd + K", "clear terminal (macOS)"),
    ("Cmd + T", "new terminal tab"),
    ("Cmd + W", "close terminal tab"),
    ("Ctrl + Shift + T", "reopen closed tab"),
    ("Ctrl + Shift + C", "copy terminal text"),
    ("Ctrl + Shift + V", "paste terminal text"),
]

MAC_SHORTCUTS = [
    ("Cmd + Space", "open Spotlight"),
    ("Cmd + Tab", "switch apps"),
    ("Cmd + `", "switch app windows"),
    ("Cmd + Opt + Esc", "open Force Quit"),
    ("Ctrl + Cmd + Q", "lock screen"),
    ("Cmd + Shift + 4", "capture an area"),
    ("Cmd + Shift + 5", "capture controls"),
    ("Cmd + Shift + G", "Finder: go to folder"),
    ("Cmd + Shift + .", "Finder: hidden files"),
    ("Cmd + Opt + C", "Finder: copy path"),
    ("Cmd + Opt + V", "Finder: move copied files"),
    ("Cmd + Shift + N", "Finder: new folder"),
    ("Space", "Finder: Quick Look"),
    ("Cmd + 2", "Finder: list view"),
    ("Cmd + J", "Finder: view options"),
]

PM2 = [
    ("pm2 start app.js --name api", "start app"),
    ("pm2 start ecosystem.config.js", "start config"),
    ("pm2 list", "list processes"),
    ("pm2 describe api", "inspect app"),
    ("pm2 logs api", "follow app logs"),
    ("pm2 logs api --err", "follow stderr"),
    ("pm2 monit", "monitor usage"),
    ("pm2 restart api", "restart app"),
    ("pm2 reload api", "reload app"),
    ("pm2 stop api", "stop app"),
    ("pm2 delete api", "remove from PM2"),
    ("pm2 startup", "set up autostart"),
    ("pm2 save", "save app list"),
    ("pm2 resurrect", "restore app list"),
    ("pm2 jlist", "list apps as JSON"),
]

TMUX_KEYS = [
    ("tmux new -As dev", "create or attach"),
    ("tmux ls", "list sessions"),
    ("tmux attach -t dev", "attach to dev"),
    ("Ctrl + A, d", "detach session"),
    ("Ctrl + A, s", "choose session"),
    ("Ctrl + A, c", "new window"),
    ("Ctrl + A, w", "choose window"),
    ("Ctrl + A, ,", "rename window"),
    ("Ctrl + A, |", "split side by side"),
    ("Ctrl + A, -", "split top/bottom"),
    ("Ctrl + A, h/l", "focus left/right"),
    ("Ctrl + A, o", "focus next pane"),
    ("Ctrl + A, z", "toggle pane zoom"),
    ("Ctrl + A, [", "enter copy mode"),
    ("Ctrl + A, ?", "list key bindings"),
]

ALIASES = [
    ("ll", "ls -alF"),
    ("la", "ls -A"),
    ("l", "ls -CF"),
    ("..", "cd .."),
    ("...", "cd ../.."),
    ("cls", "clear"),
    ("hist", "history | grep"),
    ("gst", "git status"),
    ("ga", "git add"),
    ("gc", "git commit -m"),
    ("gp", "git push"),
    ("gpl", "git pull"),
    ("gl", "git log --oneline --graph"),
    ("gd", "git diff"),
    ("gsta", "git stash"),
    ("dc", "docker compose"),
    ("dcu", "docker compose up -d"),
    ("dcb", "docker compose build"),
    ("k", "kubectl"),
    ("tf", "terraform"),
    ("tfl", "terraform plan"),
]

DOCKER = [
    ("docker ps -a", "list all containers"),
    ("docker compose up -d", "start the stack"),
    ("docker compose logs -f", "follow service logs"),
    ("docker exec -it web sh", "shell inside a container"),
    ("docker stats --no-stream", "live container usage"),
    ("docker images", "list local images"),
    ("docker system df", "disk usage of docker"),
    ("docker builder prune", "remove build cache"),
    ("docker compose down -v", "stop and wipe volumes"),
]

PORTS = [
    ("lsof -i -P -n | grep LISTEN", "listening sockets"),
    ("netstat -an | grep LISTEN", "listening sockets"),
    ("nc -z localhost 3000", "check a port"),
    ("curl -s localhost:3000/health", "hit a local endpoint"),
    ("who", "who is logged in"),
    ("uptime", "load average"),
    ("ps -U $(whoami)", "my processes"),
    ("watch -n 1 'df -h'", "refresh every second"),
    ("lsof -p PID", "open process files"),
    ("pgrep -fl python", "find matching processes"),
]

GITFLOW = [
    ("git fetch --all --prune", "sync all remotes"),
    ("git switch -c feature/LOGIN-42", "branch from ticket"),
    ("git switch main", "back to main"),
    ("git pull --rebase", "update on top of main"),
    ("git rebase origin/main", "rebase onto main"),
    ("git commit -m \"fix: refresh token\"", "conventional commit"),
    ("git push -u origin HEAD", "set upstream"),
    ("git push --force-with-lease", "guarded force push"),
    ("gh pr create --fill", "open a pull request"),
    ("gh pr checkout 42", "checkout a PR"),
    ("gh pr review --approve", "approve a PR"),
    ("gh pr merge --squash", "merge a PR"),
    ("git tag -a v1.2.0 -m \"release\"", "tag a release"),
    ("git log --oneline --graph --all", "visual history"),
    ("git stash push -m \"wip\"", "stash local changes"),
    ("git diff --cached", "review staged changes"),
    ("git show --stat HEAD", "inspect last commit"),
    ("git branch -vv", "show tracking branches"),
    ("gh pr checks", "check PR status"),
]

TEAMRULES = [
    "Standup: yesterday / today / blockers",
    "One ticket = one branch",
    "Rebase before opening a PR",
    "Read the diff twice before review",
    "Never force-push to main",
    "Conventional commits: feat, fix, chore",
    "Hotfix: tag, release, postmortem",
    "Keep pull requests under 400 lines",
    "Ask before touching CI config",
    "Update the changelog on Friday",
    "Review within 24h, ping after that",
    "Document the why in the PR body",
]

CICD = [
    ("make dev", "run the dev server"),
    ("make test", "run the test suite"),
    ("make lint", "run linters"),
    ("make build", "production build"),
    ("make deploy", "deploy to staging"),
    ("npm run build && npm test", "build and test"),
    ("gh workflow run deploy.yml", "run a CI workflow"),
    ("gh run list --limit 5", "list recent runs"),
    ("gh run view ID --log-failed", "read failed job logs"),
    ("git diff --check", "find whitespace errors"),
]

SCRIPTS = [
    ("scripts/monitor.sh", [
        '#!/bin/bash',
        'DATE=$(date "+%Y-%m-%d %H:%M:%S")',
        'UPTIME=$(uptime)',
        'CPU_USAGE=$(top -l 1 | grep "CPU usage")',
        'MEM_USAGE=$(memory_pressure | tail -1)',
        'DISK_USAGE=$(df -h / | awk \'NR==2 {print $5}\')',
        'printf "%s\\n" "$DATE" "$UPTIME" "$CPU_USAGE"',
        'printf "Memory: %s\\n" "$MEM_USAGE"',
        'printf "Disk: %s\\n" "$DISK_USAGE"',
    ]),
    ("scripts/backup.sh", [
        'BACKUP_DIR="$HOME/backups"',
        'mkdir -p "$BACKUP_DIR"',
        'archive="$BACKUP_DIR/backup_$(date +%F).tar.gz"',
        'tar -czf "$archive" -C "$HOME" Documents || exit 1',
        'find "$BACKUP_DIR" -name "backup_*.tar.gz" \\',
        '  -mtime +7 -delete',
        'echo "Backup created: $archive"',
    ]),
    ("scripts/deploy.sh", [
        '#!/bin/bash',
        'echo "Starting deployment..."',
        'npm run build',
        'if [ $? -ne 0 ]; then',
        '  echo "Build failed"; exit 1',
        'fi',
        'rsync -avz dist/ user@server:/var/www/app/',
        'echo "Deployment completed!"',
    ]),
]

SYSTEM_INFO = [
    ("OS", "macOS 15.5 24F74 arm64"),
    ("Host", "MacBookPro18,4"),
    ("Kernel", "Darwin 24.5.0"),
    ("Uptime", "5 hours, 42 mins"),
    ("Shell", "zsh 5.9"),
    ("Resolution", "3456x2160"),
    ("WM", "Rectangle"),
    ("Terminal", "iTerm2"),
    ("Font", "JetBrainsMono Nerd Font"),
    ("CPU", "Apple M5 Pro"),
    ("Memory", "6147MiB / 16384MiB"),
    ("Disk", "966G free"),
]

CPU_ROWS = [
    ("CPU1", 8, CYAN), ("CPU2", 7, GREEN), ("CPU3", 5, AMBER), ("CPU4", 4, DIM),
    ("CPU5", 10, GREEN), ("CPU6", 6, CYAN), ("CPU7", 4, AMBER), ("CPU8", 5, PINK),
]

MEMORY = [("Main", 38, "6.2G/16G"), ("Swap", 1, "0.2G/20G"), ("Compressed", 4, "0.4G/16G")]
DISK = [("/dev/disk1 /", 37, "96G"), ("/dev/disk2 /Users", 28, "245G"), ("/dev/disk3 /Data", 15, "785G")]

NETWORK = [
    ("Total RX", "2.45 GB", CYAN),
    ("RX/s", "123.4 KB/s", CYAN),
    ("Total TX", "892.1 MB", AMBER),
    ("TX/s", "45.6 KB/s", AMBER),
]

PROCESSES = [
    ("1", "code", "4.1%"), ("2", "iTerm2", "2.8%"), ("3", "Docker", "2.2%"),
    ("4", "Spotify", "1.9%"), ("5", "Slack", "1.4%"), ("6", "Google Chrome", "1.1%"),
    ("7", "Finder", "0.6%"), ("8", "mds_stores", "0.4%"),
]

CONTAINERS = [
    ("docker compose ps", "show service state"),
    ("docker compose config -q", "validate Compose config"),
    ("docker compose logs api", "read API logs"),
    ("docker inspect web", "show container details"),
    ("docker port web", "list published ports"),
    ("docker volume ls", "list data volumes"),
    ("docker network ls", "list Docker networks"),
    ("docker compose top", "show service processes"),
]

DIAGNOSTICS = [
    ("curl -fsS localhost:8080/health", "check API health"),
    ("curl -I localhost:8080", "view HTTP headers"),
    ("dig +short example.com", "look up DNS"),
    ("lsof -nP -iTCP:8080", "find port owner"),
    ("netstat -rn", "show route table"),
    ("scutil --dns", "show macOS DNS"),
    ("vm_stat", "view macOS memory"),
    ("df -h /", "check free space"),
    ("du -sh .", "size current folder"),
    ("ps -p PID -o %cpu,%mem,comm", "inspect a process"),
    ("tail -n 50 app.log", "read recent log lines"),
]


# ---------------------------------------------------------------- panels
class Panel:
    def __init__(self, title, html_body, rows, accent=CYAN, pack=False, extra=0,
                 min_width=0):
        self.title = title
        self.body = html_body
        self.rows = rows          # text rows counted for height
        self.extra = extra        # extra px (charts)
        self.accent = accent
        self.pack = pack
        self.min_width = min_width  # px the content needs horizontally

    def min_height(self, lh):
        return CHROME_PX + self.rows * lh + self.extra

    def render(self, height):
        cls = "pbody pack" if self.pack else "pbody"
        return (
            f'<section class="panel" style="height:{height:.3f}px">'
            f'<header class="ptitle"><span class="dots"><i style="background:#E05B5B"></i>'
            f'<i style="background:#E0B15B"></i><i style="background:#5BE07A"></i></span>'
            f'<span class="t" style="color:{self.accent}">{esc(self.title)}</span></header>'
            f'<div class="{cls}">{self.body}</div></section>'
        )


def build_columns():
    rnd = random.Random(7)

    tree_rows = "".join(
        f'<div class="row" style="color:{c}">{esc(t)}</div>' for t, c in TREE)
    c1 = [
        Panel("dotfiles", tree_rows, len(TREE), CYAN),
        Panel("~/.zshrc", rows_code(ZSHRC), len(ZSHRC), AMBER, min_width=max(len(l) for l in ZSHRC)*CHAR_W),
        Panel("~/.gitconfig", rows_code(GITCONFIG), len(GITCONFIG), CYAN, min_width=max(len(l) for l in GITCONFIG)*CHAR_W),
        Panel("~/.tmux.conf", rows_code(TMUX), len(TMUX), AMBER, min_width=max(len(l) for l in TMUX)*CHAR_W),
    ]

    c2 = [
        Panel("Linux Essentials", rows_kv(LINUX), len(LINUX), GREEN, min_width=kv_width(LINUX)),
        Panel("macOS Essentials", rows_kv(MACOS), len(MACOS), CYAN, min_width=kv_width(MACOS)),
        Panel("Quick One-Liners", rows_kv(ONELINERS), len(ONELINERS), AMBER, min_width=kv_width(ONELINERS)),
    ]

    c3 = [
        Panel("Terminal Shortcuts", rows_kv(SHORTCUTS, key_color=AMBER), len(SHORTCUTS), CYAN, min_width=kv_width(SHORTCUTS)),
        Panel("Useful Aliases", rows_kv(ALIASES, desc_color="#C7D2DC"), len(ALIASES), GREEN, min_width=kv_width(ALIASES)),
        Panel("Docker & Containers", rows_kv(DOCKER), len(DOCKER), AMBER, min_width=kv_width(DOCKER)),
        Panel("CI / CD", rows_kv(CICD), len(CICD), CYAN, min_width=kv_width(CICD)),
    ]

    scripts_html = ""
    script_rows = 0
    for name, lines in SCRIPTS:
        scripts_html += (f'<div class="script"><div class="sname" style="color:{AMBER}">'
                         f'{esc(name)}</div>{rows_code(lines)}</div>')
        script_rows += 1 + len(lines)
    c4 = [
        Panel("Team Git Workflow", rows_kv(GITFLOW), len(GITFLOW), GREEN, min_width=kv_width(GITFLOW)),
        Panel("Team Rules", rows_plain(TEAMRULES, BOLD), len(TEAMRULES), AMBER, min_width=max(len(l) for l in TEAMRULES)*CHAR_W),
        Panel("scripts/", scripts_html, script_rows, GREEN, pack=True, extra=24, min_width=max(len(l) for _, ls in SCRIPTS for l in ls)*CHAR_W),
    ]

    info = "".join(
        f'<div class="row"><span class="k" style="width:150px;color:{DIM}">{esc(k)}</span>'
        f'<span class="v" style="color:{GREY}">{esc(v)}</span></div>'
        for k, v in SYSTEM_INFO)

    cpu = ""
    for i, (label, pct, color) in enumerate(CPU_ROWS):
        vals = [rnd.uniform(0.1, 1.0) for _ in range(34)]
        vals[-1] = pct / 12.0
        cpu += (f'<div class="row cpu"><span class="k" style="width:66px;color:{GREY}">{esc(label)}</span>'
                f'<span class="v" style="width:58px;color:{color}">{pct}%</span>'
                f'{sparkline(vals, 300, 18, color, seed=i * 13 + 3)}</div>')

    net = "".join(
        f'<div class="row"><span class="k" style="width:150px;color:{DIM}">{esc(k)}</span>'
        f'<span class="v" style="color:{c}">{esc(v)}</span></div>' for k, v, c in NETWORK)
    net += sparkline([rnd.uniform(0.05, 1.0) for _ in range(48)], 380, 44, GREEN, seed=99)

    proc = ""
    for rank, name, cpu_p in PROCESSES:
        proc += (f'<div class="row"><span class="k" style="width:46px;color:{DIM}">{esc(rank)}</span>'
                 f'<span class="v" style="width:230px;color:{GREY}">{esc(name)}</span>'
                 f'<span style="color:{AMBER}">{esc(cpu_p)}</span></div>')

    c5 = [
        Panel("PM2 · Node.js processes", rows_kv(PM2), len(PM2), GREEN, min_width=kv_width(PM2)),
        Panel("macOS Shortcuts", rows_kv(MAC_SHORTCUTS, key_color=AMBER), len(MAC_SHORTCUTS), CYAN, min_width=kv_width(MAC_SHORTCUTS)),
        Panel("tmux · Ctrl+A prefix", rows_kv(TMUX_KEYS, key_color=AMBER), len(TMUX_KEYS), AMBER, min_width=kv_width(TMUX_KEYS)),
        Panel("Docker Diagnostics", rows_kv(CONTAINERS), len(CONTAINERS), GREEN, min_width=kv_width(CONTAINERS)),
    ]

    c6 = [
        Panel("System · Demo snapshot", info, len(SYSTEM_INFO), CYAN),
        Panel("CPU Usage", cpu, len(CPU_ROWS), AMBER),
        Panel("Memory Usage", bars(MEMORY, [GREEN, AMBER, CYAN]), len(MEMORY), GREEN),
        Panel("Disk Usage", bars(DISK, [GREEN, CYAN, AMBER]), len(DISK), CYAN),
        Panel("Network Usage", net, len(NETWORK), AMBER, extra=44),
        Panel("Processes", proc, len(PROCESSES), GREEN),
        Panel("Ports & Processes", rows_kv(PORTS), len(PORTS), CYAN, min_width=kv_width(PORTS)),
        Panel("Local Troubleshooting", rows_kv(DIAGNOSTICS), len(DIAGNOSTICS), CYAN, min_width=kv_width(DIAGNOSTICS)),
    ]

    return [c1, c2, c3, c4, c5, c6]


def load_variant(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object.")
    title = data.get("title")
    panels = data.get("panels")
    reference = data.get("platform_reference")
    if not isinstance(title, str) or not title.strip() or not title.isprintable():
        raise ValueError("Expected a non-empty wallpaper title.")
    if reference not in ("linux", "macos"):
        raise ValueError("Expected platform_reference to be linux or macos.")
    if not isinstance(panels, list) or len(panels) != 6:
        raise ValueError("Expected six thematic panels.")

    themed = []
    for index, panel in enumerate(panels):
        if not isinstance(panel, dict):
            raise ValueError(f"Panel {index + 1}: expected an object.")
        heading = panel.get("title")
        groups = panel.get("groups")
        if not isinstance(heading, str) or not heading.strip() or not heading.isprintable():
            raise ValueError(f"Panel {index + 1}: expected a title.")
        if not isinstance(groups, list) or not groups:
            raise ValueError(f"{heading}: expected a list of groups.")

        accent = (CYAN, AMBER)[index % 2]
        body = []
        row_count = 0
        width = 0
        for group in groups:
            if not isinstance(group, dict):
                raise ValueError(f"{heading}: expected a group object.")
            name = group.get("title")
            rows = group.get("rows")
            if not isinstance(name, str) or not name.strip() or not name.isprintable():
                raise ValueError(f"{heading}: expected a group title.")
            if not isinstance(rows, list) or not rows or any(
                not isinstance(pair, list) or len(pair) != 2
                or any(not isinstance(value, str) or not value.strip() or not value.isprintable() for value in pair)
                for pair in rows
            ):
                raise ValueError(f"{name}: expected non-empty [key, description] rows on single lines.")
            body.append(f'<div>{rows_plain([name], BOLD)}{rows_kv(rows)}</div>')
            row_count += 1 + len(rows)
            width = max(width, len(name) * CHAR_W, kv_width(rows))
        themed.append(Panel(heading, "".join(body), row_count, accent, min_width=width))

    # Keep the terminal dashboard and replace three parts of its reference grid.
    columns = build_columns()
    platform_panel = columns[1][0 if reference == "linux" else 1]
    columns[1] = themed[:2] + [platform_panel]
    columns[3] = themed[2:4] + columns[3][:2]
    columns[4] = themed[4:] + columns[4][2:]
    return title, columns


def build(variant=None, *, transparent=False, column_widths=None):
    grid_height = H - PAD * 2 - TOPBAR_H - BOTBAR_H - GAP
    column_height = grid_height - GAP
    title, cols = variant if variant is not None else ("", build_columns())
    column_widths = COLS if column_widths is None else column_widths
    if len(column_widths) != len(cols) or sum(column_widths) + GAP * (len(cols) - 1) != W - PAD * 2:
        raise ValueError("Column widths and gaps must fill the wallpaper.")

    def col_height(panels, lh):
        return sum(p.min_height(lh) for p in panels) + GAP * (len(panels) - 1)

    lh = min(
        (column_height - col_height(panels, 0)) // sum(p.rows for p in panels)
        for panels in cols
    )
    if lh < FS + 4:
        raise ValueError("Too many rows for the wallpaper. Shorten or move a panel.")

    inner_pad = 26  # panel padding (12+12) + borders
    columns_html = []
    for width, panels in zip(column_widths, cols):
        extra = column_height - col_height(panels, lh)
        stretch_rows = sum(p.rows for p in panels if not p.pack)
        html_parts = []
        for p in panels:
            need = p.min_width + inner_pad
            if need > width:
                raise ValueError(f"{p.title}: needs {need:.0f}px, column is {width}px.")
            height = p.min_height(lh)
            if not p.pack:
                height += extra * p.rows / stretch_rows
            html_parts.append(p.render(height))
        columns_html.append(
            f'<div class="col" style="width:{width}px">'
            f'<div class="colinner">{"".join(html_parts)}</div></div>')

    tabs = "".join(
        f'<span class="tab{" active" if i == 1 else ""}">{i}</span>' for i in range(1, 10))
    topbar = (
        '<div class="topbar">'
        f'<div class="tabs">{tabs}</div>'
        f'<div class="path">{esc(title) if variant is not None else "~/Developer/dotfiles"}</div>'
        '<div class="right"><span class="ok">100%</span><span class="sep"></span>'
        '<span>Wi-Fi</span><span class="sep"></span><span>Thu, May 15&nbsp;&nbsp;23:47</span></div>'
        '</div>'
    )

    botbar = (
        '<div class="botbar">'
        '<div class="left"><span class="norm">NORMAL</span>'
        '<span class="sep"></span><span>main</span><span class="sep"></span>'
        '<span class="dim">dotfiles</span></div>'
        '<div class="right"><span>zsh</span><span class="sep"></span>'
        '<span>23:47</span><span class="sep"></span><span>15 May 2026</span></div>'
        '</div>'
    )

    fonts = [(400, "Regular"), (500, "Medium"), (700, "Bold")]
    font_css = "\n".join(
        "@font-face{font-family:'JBM';"
        f"src:url(data:font/ttf;base64,{b64(FONT_DIR / f'JetBrainsMono-{style}.ttf')}) "
        f"format('truetype');font-weight:{weight};font-style:normal}}"
        for weight, style in fonts
    )
    css = f"""
{font_css}
*{{margin:0;padding:0;box-sizing:border-box}}
html,body{{width:{W}px;height:{H}px;overflow:hidden}}
body{{background:{BG};font-family:'JBM',monospace;font-size:{FS}px;color:{GREY};
 -webkit-font-smoothing:antialiased;text-rendering:geometricPrecision}}
.wrap{{position:relative;width:{W}px;height:{H}px;padding:{PAD}px;overflow:hidden;
 background:
  radial-gradient(1100px 620px at 88% -8%, rgba(77,216,255,.09), transparent 70%),
  radial-gradient(900px 560px at 4% 104%, rgba(51,255,102,.06), transparent 72%),
  linear-gradient(180deg,#070A0F 0%,#04060A 100%)}}
.wrap:after{{content:'';position:absolute;inset:0;pointer-events:none;
 background:repeating-linear-gradient(0deg,rgba(255,255,255,.012) 0 1px,transparent 1px 3px)}}
.topbar{{height:{TOPBAR_H}px;display:flex;align-items:center;justify-content:space-between}}
.tabs{{display:flex;gap:16px}}
.tab{{color:{DIM};font-weight:700;font-size:15px}}
.tab.active{{color:{GREEN}}}
.path{{color:{AMBER};font-weight:700;font-size:{FS+1}px;letter-spacing:.3px}}
.right{{display:flex;align-items:center;gap:14px;color:{GREY};font-size:{FS-1}px}}
.right .ok{{color:{GREEN}}}
.sep{{display:inline-block;width:1px;height:16px;background:rgba(168,179,190,.28)}}
.grid{{display:flex;gap:{GAP}px;height:{grid_height}px;padding-top:{GAP}px}}
.col{{display:flex;flex-direction:column}}
.colinner{{display:flex;flex-direction:column;gap:{GAP}px;height:100%}}
.panel{{border:1px solid {BORDER};border-radius:7px;overflow:hidden;display:flex;flex-direction:column;
 background:linear-gradient(180deg,rgba(12,17,23,.88),rgba(6,9,13,.78));
 box-shadow:inset 0 1px 0 rgba(255,255,255,.03)}}
.ptitle{{display:flex;align-items:center;gap:10px;padding:8px 12px 7px;line-height:22px;
 border-bottom:1px solid rgba(77,216,255,.10);background:rgba(77,216,255,.035)}}
.dots{{display:flex;gap:5px}}
.dots i{{width:7px;height:7px;border-radius:50%;display:block;opacity:.55}}
.ptitle .t{{font-weight:700;font-size:{TITLE_FS}px;letter-spacing:.4px}}
.pbody{{padding:9px 12px 11px;font-size:{FS}px;line-height:{lh}px;flex:1 1 auto;
 display:flex;flex-direction:column;justify-content:space-between}}
.pbody.pack{{justify-content:flex-start}}
.row{{white-space:pre;line-height:{lh}px;display:flex;align-items:center;flex:0 0 auto}}
.k{{display:inline-block;flex:0 0 auto;white-space:pre;font-weight:500}}
.v{{display:inline-block;white-space:pre;overflow:hidden}}
.script{{margin-bottom:8px;display:flex;flex-direction:column}}
.sname{{font-weight:700;font-size:{FS-1}px;line-height:{lh}px}}
.cpu{{gap:4px}}
.spark{{display:block}}
.bar-row{{display:flex;align-items:center;line-height:{lh}px;gap:10px}}
.bl{{width:190px;flex:0 0 auto}}
.bt{{flex:1 1 auto;height:9px;background:rgba(255,255,255,.06);border-radius:5px;overflow:hidden}}
.bt i{{display:block;height:100%;border-radius:5px}}
.bv{{width:120px;text-align:right;flex:0 0 auto;font-weight:500}}
.botbar{{height:{BOTBAR_H}px;display:flex;align-items:center;justify-content:space-between;
 border-top:1px solid rgba(77,216,255,.16);margin-top:{GAP}px}}
.botbar .left,.botbar .right{{display:flex;align-items:center;gap:14px;font-size:{FS-1}px;color:{GREY}}}
.norm{{color:{GREEN};font-weight:700;letter-spacing:.8px}}
.dim{{color:{DIM}}}
"""
    if transparent:
        css += """
body,.wrap{background:transparent}
.wrap:after{background:none}
.panel{background:rgba(5,7,10,.08);border-color:rgba(77,216,255,.32);box-shadow:none}
.ptitle,.topbar,.botbar{background:rgba(12,17,23,.42)}
.ptitle,.botbar{border-color:rgba(77,216,255,.32)}
"""

    return (f'<!doctype html><html><head><meta charset="utf-8"><style>{css}</style></head>'
            f'<body><div class="wrap">{topbar}<div class="grid">{"".join(columns_html)}</div>'
            f'{botbar}</div></body></html>')


def render_wallpaper(chrome, html, output_dir, name, original=False, *, transparent=False):
    from PIL import Image

    output_dir.mkdir(exist_ok=True)
    with TemporaryDirectory(prefix="wallpaper-", dir=output_dir) as temp_dir:
        html_path = (output_dir if original else Path(temp_dir)) / "wallpaper.html"
        html_path.write_text(html, encoding="utf-8")
        png = Path(temp_dir) / f"{name}.png"
        cmd = [
            chrome, "--headless", "--disable-gpu", "--hide-scrollbars",
            "--force-device-scale-factor=1", "--force-color-profile=srgb",
            "--disable-lcd-text", "--virtual-time-budget=2000", "--no-first-run",
            *(["--default-background-color=00000000"] if transparent else []),
            f"--user-data-dir={temp_dir}/profile",
            f"--window-size={W},{H}", f"--screenshot={png}", html_path.as_uri(),
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        if result.returncode or not png.is_file():
            raise SystemExit(f"Chrome screenshot failed ({result.returncode}):\n{result.stderr}")
        with Image.open(png) as image:
            if image.size != (W, H):
                raise ValueError(f"Chrome returned {image.size}, expected {(W, H)}.")
            if transparent and ("A" not in image.getbands() or image.getchannel("A").getextrema() != (0, 255)):
                raise ValueError("Chrome did not render a transparent PNG.")
            if original:
                jpg = png.with_suffix(".jpg")
                image.convert("RGB").save(jpg, quality=94, subsampling=0)
                jpg.replace(output_dir / jpg.name)
                print(f"{jpg.name}: {W}×{H}")
        png.replace(output_dir / png.name)
        print(f"{(output_dir / png.name).relative_to(ROOT)}: {W}×{H}")


def main():
    variants = {path.stem: path for path in sorted(VARIANTS_DIR.glob("*.json"))}
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--variant", choices=variants, help="Generate one themed PNG.")
    group.add_argument("--all-variants", action="store_true", help="Generate every themed PNG.")
    parser.add_argument("--transparent", action="store_true", help="Generate transparent PNGs with a -transparent suffix.")
    args = parser.parse_args()

    chrome = os.getenv("WALLPAPER_CHROME") or next(
        (path for name in ("google-chrome", "chromium", "chromium-browser")
         if (path := shutil.which(name))),
        MAC_CHROME if MAC_CHROME.is_file() else None,
    )
    if not chrome:
        raise SystemExit("Chrome or Chromium is required. Set WALLPAPER_CHROME to its path.")

    if not args.variant and not args.all_variants:
        if args.transparent:
            render_wallpaper(
                chrome, build(transparent=True), VARIANTS_DIR, "dev-team-wallpaper-transparent", transparent=True,
            )
        else:
            render_wallpaper(chrome, build(), VARIANTS_DIR, "dev-team-wallpaper", original=True)
        return

    names = [args.variant] if args.variant else variants
    for name in names:
        path = variants[name]
        try:
            html = build(load_variant(path), transparent=args.transparent)
            output_name = f"{name}-transparent" if args.transparent else name
            render_wallpaper(chrome, html, VARIANTS_DIR, output_name, transparent=args.transparent)
        except (OSError, ValueError) as error:
            parser.exit(1, f"{path.name}: {error}\n")


if __name__ == "__main__":
    main()
