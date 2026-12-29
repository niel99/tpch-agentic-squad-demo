#!/usr/bin/env python3
"""PreToolUse hook for a launched squad: block Write/Edit outside the requirement's own files.

Claude Code passes the tool call as JSON on stdin; exit code 2 blocks it and shows stderr to the agent.
SQUAD_ROOT = the demo copy, SQUAD_SCOPE = JSON list of allowed glob patterns relative to it (see squad_runner.scope)."""
import sys, os, json, fnmatch


def in_scope(rel, patterns):
    # '*' must not cross a folder, so compare part by part
    parts = rel.split('/')
    return any(len(parts) == len(p.split('/')) and all(fnmatch.fnmatchcase(a, b) for a, b in zip(parts, p.split('/'))) for p in patterns)


def main():
    try:
        call = json.load(sys.stdin)
        root = os.path.realpath(os.environ['SQUAD_ROOT'])
        patterns = json.loads(os.environ['SQUAD_SCOPE'])
        inp = call.get('tool_input') or {}
        path = inp.get('file_path') or inp.get('notebook_path') or ''
        full = os.path.realpath(os.path.join(call.get('cwd') or root, path))
        rel = os.path.relpath(full, root)
    except Exception as e:   # fail closed: an unreadable call is not allowed through
        print(f'ownership guard: cannot check this call ({e})', file=sys.stderr)
        sys.exit(2)
    if not in_scope(rel, patterns):
        print(f"ownership guard: {rel} is outside this requirement's files. Allowed: {', '.join(patterns)}. "
              "If another squad's product must change, write a request file instead.", file=sys.stderr)
        sys.exit(2)


if __name__ == '__main__':
    main()
