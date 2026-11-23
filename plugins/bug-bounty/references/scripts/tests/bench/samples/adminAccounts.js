const express = require("express");
const Account = require("./models/account");
const Usage = require("./models/usage");

function requireRole(role) {
  return (req, res, next) => {
    if (!req.user) {
      res.status(401).end();
      return;
    }
    if (req.user.role !== role) {
      res.status(403).end();
      return;
    }
    next();
  };
}

function createAdminRouter() {
  const router = express.Router();
  router.use(requireRole("admin"));

  router.get("/accounts/:id", async (req, res) => {
    try {
      const account = await Account.findById(req.params.id);
      if (!account) {
        res.status(404).end();
        return;
      }
      res.json({ id: account.id, status: account.status, plan: account.plan });
    } catch {
      res.status(500).end();
    }
  });

  router.get("/accounts/:id/usage", async (req, res) => {
    try {
      const usage = await Usage.findOne({ account: req.params.id });
      res.json({ seats: usage ? usage.seats : 0, storageBytes: usage ? usage.storageBytes : 0 });
    } catch {
      res.status(500).end();
    }
  });

  return router;
}

module.exports = { createAdminRouter };
