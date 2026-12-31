#!/usr/bin/env bash
# Play one ordinary day in the lab with an attack hidden in it, and keep the log.
#
#   ./run_watched.sh <name> <day> <attack|none> [vuln|hardened]
#   ./run_watched.sh dev-1 1 exploit.py
#
# The day takes four minutes (120 times faster than life). The events land in
# _out/<name>/events.jsonl and who was who in _out/<name>/addresses.json.
set -euo pipefail
cd "$(dirname "$0")"

NAME="$1"; export DAY="$2"; ATTACK="$3"; export MODE="${4:-vuln}"
export OUT="$PWD/_out/$NAME"
rm -rf "$OUT"; mkdir -p "$OUT"
lab() { docker compose -p "apex-$NAME" -f docker-compose.yml -f docker-compose.watch.yml --profile staff "$@"; }
trap 'lab down -v >/dev/null 2>&1' EXIT

lab up -d logs portal intranet netwatch-portal netwatch-intranet
sleep 6
lab up -d --no-deps home roaming office monitor
# A quiet container keeps the attacker's address known and constant.
BOX=$(lab run -d --no-deps --entrypoint sleep attacker infinity)

address() { docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}' "$1"; }
{
    echo "{"
    for who in home roaming office monitor portal intranet; do
        echo "  \"$who\": \"$(address "$(lab ps -a -q "$who")")\","
    done
    echo "  \"attacker\": \"$(address "$BOX")\""
    echo "}"
} > "$OUT/addresses.json"

if [ "$ATTACK" != none ]; then
    sleep $((60 + (DAY * 37) % 100))   # some time in the middle of the day
    docker exec "$BOX" python3 scan.py portal intranet | tee "$OUT/scan.txt" || true
    docker exec "$BOX" python3 "$ATTACK" "$MODE" || true
fi
docker wait $(lab ps -a -q home roaming office monitor) >/dev/null
docker rm -f "$BOX" >/dev/null
sleep 2
wc -l "$OUT/events.jsonl"
