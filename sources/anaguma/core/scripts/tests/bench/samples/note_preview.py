from flask import Flask, render_template_string, request
from markupsafe import Markup

app = Flask(__name__)

PAGE = """<!doctype html>
<title>Preview</title>
<div class="preview">{{ body }}</div>
"""


@app.get("/notes/preview")
def preview_note():
    heading = request.args.get("heading", "")
    text = request.args.get("text", "")
    body = Markup(f"<h3>{heading}</h3><p>{text}</p>")
    return render_template_string(PAGE, body=body)
