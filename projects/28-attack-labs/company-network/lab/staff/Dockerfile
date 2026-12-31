# The people who work at Apex Pit Systems, going about an ordinary day.
FROM python:3.11-slim
COPY attacker/requirements.txt /tmp/req.txt
RUN pip install --no-cache-dir -r /tmp/req.txt
COPY staff/day.py /opt/day.py
ENTRYPOINT ["python3", "/opt/day.py"]
