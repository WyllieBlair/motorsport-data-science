# Intranet host: the internal server, reachable only by pivoting through the
# portal. It holds the customer database (readable only by root).
FROM python:3.11-slim
COPY intranet/requirements.txt /tmp/req.txt
RUN pip install --no-cache-dir -r /tmp/req.txt
COPY common/sshsrv.py /opt/sshsrv.py
COPY intranet/seed_customers.py /opt/seed_customers.py
COPY intranet/entrypoint.sh /opt/entrypoint.sh
RUN chmod +x /opt/entrypoint.sh
EXPOSE 22
ENTRYPOINT ["/opt/entrypoint.sh"]
