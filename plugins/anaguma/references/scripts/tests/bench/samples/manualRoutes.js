const express = require("express");
const fs = require("fs");
const path = require("path");

const router = express.Router();
const MANUAL_DIR = path.join(__dirname, "manuals");

router.get("/manuals/view", (req, res) => {
  const file = path.join(MANUAL_DIR, String(req.query.name || "index.txt"));
  fs.readFile(file, "utf8", (err, text) => {
    if (err) {
      res.status(404).send("not found");
      return;
    }
    res.type("text/plain").send(text);
  });
});

module.exports = router;
