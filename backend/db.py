import sqlite3
import os

# =====================================================
# DATABASE CONFIG
# =====================================================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_NAME = os.path.join(BASE_DIR, "phytonet.db")

# =====================================================
# DB CONNECTION
# =====================================================
def get_db():
    return sqlite3.connect(DB_NAME)

# =====================================================
# INITIALIZE DATABASE
# =====================================================
def init_db():
    conn = get_db()
    cursor = conn.cursor()

    # ---------------- PLANTS TABLE ----------------
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS plants (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT,
        type TEXT,
        soil_ph REAL,
        age INTEGER,
        soil TEXT,
        location TEXT,
        duration INTEGER,
        interval INTEGER,
        created_at TEXT
    )
    """)

    # ---------------- BOARDS TABLE ----------------
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS boards (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        plant_id INTEGER,
        temperature REAL,
        humidity REAL,
        soil REAL,
        light REAL,
        soil_ph REAL,
        nitrogen REAL,
        phosphorus REAL,
        potassium REAL,
        created_at TEXT
    )
    """)

    # ---------------- ADD STATUS COLUMN (SAFE) ----------------
    try:
        cursor.execute(
            "ALTER TABLE plants ADD COLUMN status TEXT DEFAULT 'running'"
        )
    except sqlite3.OperationalError:
        # column already exists
        pass

    conn.commit()
    conn.close()

# =====================================================
# RUN ONCE
# =====================================================
if __name__ == "__main__":
    init_db()
    print("✅ Database initialized successfully")
