#!/bin/sh
# Records whether Claude is working, waiting for its background agents, waiting for the user,
# or has exited. The board reads this file to decide which column a card belongs in.
state="$1"
if [ "$state" = stopped ]; then
    # Background shells do not count: a dev server may never exit.
    if jq -e 'any(.background_tasks[]?; .type | IN("subagent", "workflow", "cloud session"))' >/dev/null 2>&1; then
        state=agents
    else
        state=waiting
    fi
fi
d="${CLAUDE_PROJECT_DIR:-$PWD}/.tonka"
mkdir -p "$d" && printf '%s\n' "$state" > "$d/agent-state"
exit 0
