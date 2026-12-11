import { Router, Request, Response, NextFunction } from "express";
import { db } from "./db";

type MemberClaims = {
  userId: string;
  role: "member" | "admin";
};

type AuthedRequest = Request & { claims?: MemberClaims };

function requireLogin(req: AuthedRequest, res: Response, next: NextFunction): void {
  if (!req.claims) {
    res.status(401).end();
    return;
  }
  next();
}

export const router = Router();

router.post("/api/members/:id/role", requireLogin, async (req: AuthedRequest, res: Response) => {
  const role = req.body.role === "admin" ? "admin" : "member";
  await db.member.update({ where: { id: req.params.id }, data: { role } });
  res.status(204).end();
});
