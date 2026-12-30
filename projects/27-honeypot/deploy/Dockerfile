FROM python:3.13-slim
RUN pip install --no-cache-dir asyncssh==2.25.0 && useradd --uid 10001 --no-create-home decoy \
 && mkdir /logs && chown decoy /logs
COPY honeypot.py decoy_shell.py /app/
USER decoy
WORKDIR /app
EXPOSE 2222 8080
CMD ["python", "-u", "honeypot.py", "--listen", "0.0.0.0", "--logs", "/logs"]
