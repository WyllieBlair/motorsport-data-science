"""Create the fictional customer database that the attack is ultimately after.

Every name, team and figure here is invented for the lab. No real person or
company is involved.
"""
import sqlite3

CUSTOMERS = [
    ("Northgate Motorsport", "billing@northgate.example", "Team Y1", 48000),
    ("Vellora Racing", "ops@vellora.example", "Team Y1", 48000),
    ("Crestline Autosport", "finance@crestline.example", "Pit Lite", 12000),
    ("Harbour GT", "admin@harbourgt.example", "Pit Lite", 12000),
    ("Meridian Endurance", "accounts@meridian.example", "Team Y1 + Telemetry", 72000),
    ("Dunmore Rally", "contact@dunmore.example", "Pit Lite", 12000),
    ("Saltfire Racing", "it@saltfire.example", "Team Y1", 48000),
    ("Ironwood Prototypes", "procurement@ironwood.example", "Team Y1 + Telemetry", 72000),
]

con = sqlite3.connect("/opt/apex/customers.db")
con.execute("DROP TABLE IF EXISTS customers")
con.execute(
    "CREATE TABLE customers (company TEXT, contact TEXT, plan TEXT, annual_fee INTEGER)"
)
con.executemany("INSERT INTO customers VALUES (?, ?, ?, ?)", CUSTOMERS)
con.commit()
con.close()
