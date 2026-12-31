"""The nightly backup: copy the customer database to a root-only folder."""
import os
import shutil

os.makedirs("/root/backup", mode=0o700, exist_ok=True)
shutil.copy("/opt/apex/customers.db", "/root/backup/customers.db")
