import os

from flask import Flask, abort, request, send_file

app = Flask(__name__)
BASE_DIR = os.path.realpath(os.path.join(os.path.dirname(__file__), "brochures"))


@app.get("/brochures/download")
def download_brochure():
    candidate = os.path.realpath(os.path.join(BASE_DIR, request.args.get("file", "")))
    if os.path.commonpath([BASE_DIR, candidate]) != BASE_DIR:
        abort(404)
    if not os.path.isfile(candidate):
        abort(404)
    return send_file(candidate, as_attachment=True)
