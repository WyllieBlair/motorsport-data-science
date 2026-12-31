#!/bin/sh
# Start the intranet host.
# Vulnerable: Sara Webb reuses her web password (redbull01) for SSH, and a
# SUID-root copy of the Python interpreter (/opt/pitreport) lets any user who
# runs it become root -- a classic SUID-interpreter misconfiguration.
# Hardened: a unique strong password, and no SUID interpreter.
set -e
if [ "$MODE" = "hardened" ]; then
    SSH_PASS="T4k9wQeZb3LpMx"
else
    SSH_PASS="redbull01"           # same as Sara Webb's web password
fi
id swebb >/dev/null 2>&1 || {
    echo 'swebb:x:1002:1002::/home/swebb:/bin/sh' >> /etc/passwd
    echo 'swebb:x:1002:' >> /etc/group
    mkdir -p /home/swebb && chown 1002:1002 /home/swebb
}

# The crown jewels: a customer database only root may read.
mkdir -p /opt/apex
python3 /opt/seed_customers.py
chown root:root /opt/apex/customers.db && chmod 600 /opt/apex/customers.db
echo 'APEX{customer_database_reached_by_chaining_weak_controls}' > /root/trophy.txt
chown root:root /root/trophy.txt && chmod 600 /root/trophy.txt

# Sara's fee report needs the root-only database, which is why someone once gave
# the interpreter root's powers. The nightly backup reads the same file as root.
cp /opt/report.py /opt/backup.py /opt/apex/
if [ -n "$LOG_HOST" ]; then
    (while sleep "${BACKUP_EVERY:-240}"; do
        python3 /opt/watch.py "" backup "python3 /opt/apex/backup.py"
    done) &
fi

# The privilege-escalation hole: a SUID-root copy of the interpreter.
rm -f /opt/pitreport
if [ "$MODE" != "hardened" ]; then
    cp "$(readlink -f "$(command -v python3)")" /opt/pitreport
    chown root:root /opt/pitreport && chmod 4755 /opt/pitreport
fi

export SSH_USER=swebb SSH_PASS RUN_AS=swebb HOST_KEY=/opt/intranet_host_key
exec python3 /opt/sshsrv.py
