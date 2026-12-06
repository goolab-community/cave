#!/bin/bash
# .claude/hooks/restrict-to-cwd.sh
#
# PreToolUse hook: ask the user before Claude reads, writes or runs a command
# against any path outside the project folder. Paths Claude Code itself keeps
# for the session (scratchpad, this project's auto-memory) and /dev/null-style
# devices are let through. Bash commands are checked heuristically: every
# argument that looks like a path (absolute, ~, $HOME, or containing "..") is
# resolved against the shell's cwd; the program name itself is not checked.

HOOK_INPUT="$(cat)" exec /usr/bin/python3 - <<'PY'
import json, os, re, shlex, sys

data = json.loads(os.environ.get("HOOK_INPUT") or "{}")
tool = data.get("tool_name", "")
inp = data.get("tool_input") or {}
cwd = data.get("cwd") or os.getcwd()
project = os.path.realpath(os.environ.get("CLAUDE_PROJECT_DIR") or cwd)
home = os.path.expanduser("~")

allowed_roots = [
    project,
    f"/tmp/claude-{os.getuid()}",  # session scratchpads
    os.path.join(home, ".claude/projects", re.sub(r"[^A-Za-z0-9]", "-", project), "memory"),
]
allowed_files = {"/dev/null", "/dev/stdin", "/dev/stdout", "/dev/stderr", "/dev/tty"}


def resolve(p, base):
    p = p.strip("'\"")
    p = re.sub(r"^\$\{?HOME\}?", home, p)
    p = os.path.expanduser(p)
    if not os.path.isabs(p):
        p = os.path.join(base, p)
    return os.path.realpath(p)


def outside(p, base):
    r = resolve(p, base)
    if r in allowed_files:
        return None
    for root in allowed_roots:
        root = os.path.realpath(root)
        if r == root or r.startswith(root + os.sep):
            return None
    return r


def looks_like_path(tok):
    return bool(re.match(r"^(/|~|\$\{?HOME\b)", tok)) or ".." in tok.split("/")


SEPARATORS = {"|", "||", "&", "&&", ";", "(", ")", "\n"}


def bash_paths(cmd):
    try:
        lex = shlex.shlex(cmd, posix=True, punctuation_chars=True)
        lex.whitespace_split = True
        tokens = list(lex)
    except ValueError:
        tokens = cmd.split()
    base = cwd
    command_pos = True
    prev = None
    hits = []
    for tok in tokens:
        if tok in SEPARATORS:
            command_pos = True
            prev = tok
            continue
        if command_pos and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", tok):
            prev = tok
            continue  # leading VAR=value assignment
        candidates = [] if command_pos else [tok]
        if not command_pos and "=" in tok:
            candidates.append(tok.split("=", 1)[1])  # --opt=/path
        for c in candidates:
            if c and looks_like_path(c):
                r = outside(c, base)
                if r:
                    hits.append(r)
                elif prev == "cd":
                    base = resolve(c, base)
        command_pos = False
        prev = tok
    return hits


hits = []
if tool == "Bash":
    hits = bash_paths(inp.get("command", ""))
else:
    for key in ("file_path", "notebook_path", "path"):
        if inp.get(key):
            r = outside(inp[key], cwd)
            if r:
                hits.append(r)
    pat = inp.get("pattern", "") if tool == "Glob" else ""
    if pat and looks_like_path(pat):
        r = outside(pat, cwd)
        if r:
            hits.append(r)

if hits:
    shown = ", ".join(sorted(set(hits))[:5])
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "ask",
            "permissionDecisionReason": f"{tool} touches paths outside {project}: {shown}",
        }
    }))
sys.exit(0)
PY
