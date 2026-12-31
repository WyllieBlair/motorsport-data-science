# The log server, and the network watcher that sits beside each host.
FROM python:3.11-slim
COPY common/ship.py logs/server.py logs/netwatch.py /opt/
WORKDIR /opt
ENTRYPOINT ["python3"]
