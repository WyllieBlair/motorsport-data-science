#!/bin/sh
# Start the portal: the admin's SSH account, then the web app.
# Vulnerable: the admin reuses the web password (pitwall) for SSH, so cracking
# the web hash gives a shell here. Hardened: SSH gets its own strong password.
set -e
if [ "$MODE" = "hardened" ]; then
    SSH_PASS="G7qzLm2Xv9PrKd"      # unique, not reused, not in any wordlist
else
    SSH_PASS="pitwall"             # same as Marco Rossi's web password
fi
# An unprivileged OS account for the admin's shell (no apt in this build env).
id mrossi >/dev/null 2>&1 || {
    echo 'mrossi:x:1001:1001::/home/mrossi:/bin/sh' >> /etc/passwd
    echo 'mrossi:x:1001:' >> /etc/group
    mkdir -p /home/mrossi && chown 1001:1001 /home/mrossi
}
export SSH_USER=mrossi SSH_PASS RUN_AS=mrossi HOST_KEY=/opt/portal_host_key
python3 /opt/sshsrv.py &
if [ -n "$LOG_HOST" ]; then
    exec python3 /opt/logged.py    # the same app, with an access log
fi
exec python3 /opt/app.py
