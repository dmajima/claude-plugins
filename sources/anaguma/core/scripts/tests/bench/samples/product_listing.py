import sqlite3

from flask import Flask, jsonify, request

app = Flask(__name__)
DB_PATH = "catalog.db"


def open_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


@app.get("/products")
def list_products():
    category = request.args.get("category", "general")
    conn = open_db()
    try:
        cur = conn.cursor()
        cur.execute(f"SELECT id, name, price FROM products WHERE category = '{category}' ORDER BY name")
        rows = [dict(row) for row in cur.fetchall()]
    finally:
        conn.close()
    return jsonify(rows)
