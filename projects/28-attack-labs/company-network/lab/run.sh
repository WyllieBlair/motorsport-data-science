#!/usr/bin/env bash
# Build the lab, run the attack chain against it, save the log, tear it down.
#
#   ./run.sh vuln       the original company network (the chain succeeds)
#   ./run.sh hardened   the network after the fixes (the chain is stopped)
#
# Everything runs in local containers on an internal network; no attack traffic
# leaves the lab. Requires Docker with the compose plugin and internet access
# to PyPI the first time (to build the images).
set -euo pipefail
cd "$(dirname "$0")"

MODE="${1:-vuln}"
export MODE
mkdir -p _out

echo "### Building and starting the $MODE lab ..."
docker compose build
docker compose up -d portal intranet
sleep 6   # let the SSH servers and the web app come up

echo
echo "### Recon: what the attacker can see from the edge"
docker compose run --rm attacker scan.py portal intranet || true

echo
echo "### Attack chain"
docker compose run --rm attacker exploit.py "$MODE" || true

cp -f _out/attack.txt "../evidence/attack_${MODE}.txt" 2>/dev/null || true

if [ "$MODE" = "hardened" ]; then
    echo
    echo "### Defender verification of the deeper fixes"
    docker compose run --rm attacker verify.py "G7qzLm2Xv9PrKd" "T4k9wQeZb3LpMx" || true
    cp -f _out/verify.txt "../evidence/verify_hardened.txt" 2>/dev/null || true
fi

echo
echo "### Tearing the lab down"
docker compose down -v

echo "### Done. Log saved to evidence/attack_${MODE}.txt"
