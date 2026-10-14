#!/bin/sh
# Start the local Coach Log server (http://localhost:8130).
# Keys go in .env.local next to this repo's README (gitignored), one per line, e.g.
#   export LINE_CHANNEL_ACCESS_TOKEN=…
#   export LINE_USER_ID=U…
#   export ANTHROPIC_API_KEY=…
# The file is sourced here and never printed.
cd "$(dirname "$0")/.." || exit 1
[ -f .env.local ] && . ./.env.local
exec .venv/bin/python -u server.py "$@"
