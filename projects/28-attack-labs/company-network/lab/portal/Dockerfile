# Portal host: the public-facing web tier, plus an SSH account for the admin.
FROM python:3.11-slim
COPY portal/requirements.txt /tmp/req.txt
RUN pip install --no-cache-dir -r /tmp/req.txt
COPY common/sshsrv.py common/ship.py common/watch.py /opt/
COPY portal/app.py portal/logged.py /opt/
COPY portal/entrypoint.sh /opt/entrypoint.sh
RUN chmod +x /opt/entrypoint.sh
EXPOSE 80 22
ENTRYPOINT ["/opt/entrypoint.sh"]
