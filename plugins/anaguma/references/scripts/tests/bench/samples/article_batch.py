import sqlite3

from flask import Flask, abort, jsonify, request

app = Flask(__name__)
DB_PATH = "articles.db"
MAX_IDS = 50


def open_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def parse_ids(raw):
    ids = []
    for part in raw.split(","):
        part = part.strip()
        if not part.isdecimal():
            abort(400)
        ids.append(int(part))
    if not ids or len(ids) > MAX_IDS:
        abort(400)
    return ids


@app.get("/articles/batch")
def get_articles():
    ids = parse_ids(request.args.get("ids", ""))
    marks = ",".join("?" for _ in ids)
    conn = open_db()
    try:
        cur = conn.cursor()
        cur.execute(f"SELECT id, title, published_on FROM articles WHERE status = 'published' AND id IN ({marks})", ids)
        rows = [dict(row) for row in cur.fetchall()]
    finally:
        conn.close()
    return jsonify(rows)
