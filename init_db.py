"""Run `python init_db.py` to initialize the MySQL (or fallback) schema and starter data."""

from db import init_database

if __name__ == "__main__":
    info = init_database(seed_demo=True)
    print(f"Database initialized successfully: engine={info['engine']} db={info['database']}")
