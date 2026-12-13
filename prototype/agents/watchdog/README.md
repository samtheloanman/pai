# Watchdog (read-only mini-agent)

Checks once an hour that the activity log is intact and counts actions waiting for you. It prints one JSON line per check (`docker compose logs watchdog`).

It signs in with an **agent** device token. An agent token can read memories, rules, pending actions and the activity log. It cannot write, send, confirm, pair devices or change providers; every other route answers 403.

## Start it

1. In the PAI app open **Devices** and press **Pair a read-only agent**. Note the code.
2. On the box, in `prototype/`, trade the code for a token and store it in a file only you can read. The token is not printed:

   ```bash
   umask 077
   read -r CODE
   curl -fsS -X POST "http://127.0.0.1:${PAI_PORT:-8088}/api/auth/pair" -H 'Content-Type: application/json' \
     -d "{\"code\":\"$CODE\",\"name\":\"watchdog\"}" | python3 -c 'import sys,json; print(json.load(sys.stdin)["token"])' > agent-token
   chmod 0400 agent-token
   ```

   The container runs as user 1000. If `id -u` prints something else, add `PAI_AGENT_UID=<that number>` and `PAI_AGENT_GID=<id -g>` to `.env`.

3. Start it: `./scripts/pai-up --profile local --profile agents up -d watchdog`

One check by hand: `./scripts/pai-up --profile local --profile agents run --rm watchdog python /agent/watchdog.py --once` (exit 0 intact, 1 broken, 2 unreachable or refused).

## Stop it

`docker compose --profile agents stop watchdog`, then remove "watchdog" under **Devices**. Removing the device cancels the token at once.
