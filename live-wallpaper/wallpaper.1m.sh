#!/bin/zsh
# <swiftbar.runInBash>false</swiftbar.runInBash>
# <swiftbar.refreshOnOpen>true</swiftbar.refreshOnOpen>

script=${0:A}
project=${script:h:h}
server="$project/live-wallpaper/server.mjs"
label=local.code-wallpaper.live
domain="gui/$(/usr/bin/id -u)"
service="$domain/$label"
agent="$HOME/Library/LaunchAgents/$label.plist"

listener() {
    /usr/sbin/lsof -nP -t -iTCP:8765 -sTCP:LISTEN 2>/dev/null
}

is_wallpaper() {
    local pid="$1" command_line
    [[ "$pid" =~ '^[0-9]+$' ]] || return 1
    command_line=$(/bin/ps -p "$pid" -o command=) || return 1
    case "$command_line" in
        node\ "$server"|*/node\ "$server") return 0 ;;
        node\ live-wallpaper/server.mjs|*/node\ live-wallpaper/server.mjs)
            /usr/sbin/lsof -a -p "$pid" -d cwd -Fn 2>/dev/null |
                /usr/bin/grep -Fxq "n$project"
            ;;
        *) return 1 ;;
    esac
}

loaded() {
    /bin/launchctl print "$service" >/dev/null 2>&1
}

create_agent() {
    [[ -f "$agent" ]] && return 0
    local node_bin
    for node_bin in "$HOME/.local/bin/node" /opt/homebrew/bin/node /usr/local/bin/node; do
        [[ -x "$node_bin" ]] && break
    done
    [[ -x "$node_bin" ]] || node_bin=$(command -v node)
    [[ -x "$node_bin" && -f "$server" ]] || return 1
    /bin/mkdir -p "${agent:h}" || return 1
    /usr/bin/python3 - "$agent" "$label" "$node_bin" "$server" <<'PY'
import plistlib
import sys

path, label, node, server = sys.argv[1:]
try:
    with open(path, "xb") as output:
        plistlib.dump({
            "Label": label,
            "ProgramArguments": [node, server],
            "EnvironmentVariables": {"WALLPAPER_PYTHON": "/usr/bin/python3"},
            "KeepAlive": True,
        }, output)
except FileExistsError:
    pass
PY
}

start() {
    local pid
    pid=$(listener)
    if [[ -n "$pid" ]]; then
        is_wallpaper "$pid"
        return $?
    fi
    if loaded; then
        /bin/launchctl kickstart -k "$service"
    else
        create_agent && /bin/launchctl bootstrap "$domain" "$agent"
    fi
}

stop() {
    local pid
    if loaded; then
        /bin/launchctl bootout "$service" || return 1
    fi
    pid=$(listener)
    is_wallpaper "$pid" && kill -TERM "$pid"
    for attempt in {1..20}; do
        pid=$(listener)
        [[ -z "$pid" ]] && return 0
        is_wallpaper "$pid" || return 1
        /bin/sleep 0.1
    done
    return 1
}

if (( $# )); then
    case "$1" in
        start) start ;;
        restart) stop && start ;;
        stop) stop ;;
        *) exit 2 ;;
    esac
    result=$?
    if (( result )); then
        /usr/bin/open -g 'swiftbar://notify?title=Code%20Wallpaper&body=Action%20failed.%20Check%20port%208765%20and%20LaunchAgent.'
    elif [[ "$1" != stop ]]; then
        for attempt in {1..20}; do
            is_wallpaper "$(listener)" && break
            /bin/sleep 0.1
        done
    fi
    exit "$result"
fi

pid=$(listener)
if is_wallpaper "$pid"; then
    status_line='Сервер працює'
elif [[ -n "$pid" ]]; then
    status_line='Порт 8765 зайнятий'
elif loaded; then
    status_line='Очікування сервера'
else
    status_line='Сервер зупинено'
fi
print -r -- ':photo: | sfsize=12'
print -r -- '---'
print -r -- "$status_line | color=gray"
print 'Відкрити заставку | href=http://127.0.0.1:8765/'
print -r -- '---'
printf 'Запустити | bash="%s" param0=start terminal=false refresh=true\n' "$script"
printf 'Перезапустити | bash="%s" param0=restart terminal=false refresh=true\n' "$script"
printf 'Зупинити | bash="%s" param0=stop terminal=false refresh=true\n' "$script"
