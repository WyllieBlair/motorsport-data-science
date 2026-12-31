"""The fee report the engineers run: how many customers are on each plan."""
import sqlite3

rows = sqlite3.connect("/opt/apex/customers.db").execute(
    "SELECT plan, COUNT(*), SUM(annual_fee) FROM customers GROUP BY plan")
for plan, customers, fees in rows:
    print(f"{plan:12} {customers:3} {fees:8}")
