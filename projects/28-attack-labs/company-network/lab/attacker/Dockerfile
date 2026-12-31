# Attacker host: on the edge network only, with a scanner, an HTTP client and
# an SSH library. It can reach the portal and nothing else, and never the
# internet (the lab networks are internal).
FROM python:3.11-slim
COPY attacker/requirements.txt /tmp/req.txt
RUN pip install --no-cache-dir -r /tmp/req.txt
COPY attacker/scan.py /opt/scan.py
COPY attacker/exploit.py /opt/exploit.py
COPY attacker/verify.py /opt/verify.py
WORKDIR /opt
ENTRYPOINT ["python3"]
