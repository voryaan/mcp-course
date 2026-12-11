from db import fetch_all

rows = fetch_all("""
    SELECT id, name, location
    FROM departments
    ORDER BY id
""")

for row in rows:
    print(row)
