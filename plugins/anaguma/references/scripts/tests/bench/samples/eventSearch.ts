import { Router, Request, Response } from "express";
import { Pool } from "pg";

const pool = new Pool();
export const router = Router();

const SORT_COLUMNS = new Map<string, string>([
  ["title", "e.title"],
  ["date", "e.starts_at"],
  ["venue", "v.name"],
]);

const SORT_DIRECTIONS = new Map<string, string>([
  ["asc", "ASC"],
  ["desc", "DESC"],
]);

router.get("/events", async (req: Request, res: Response) => {
  try {
    const column = SORT_COLUMNS.get(String(req.query.sort ?? "date")) ?? "e.starts_at";
    const direction = SORT_DIRECTIONS.get(String(req.query.order ?? "asc")) ?? "ASC";
    const city = String(req.query.city ?? "");
    const result = await pool.query(`SELECT e.id, e.title, e.starts_at, v.name AS venue FROM events e JOIN venues v ON v.id = e.venue_id WHERE v.city = $1 ORDER BY ${column} ${direction}`, [city]);
    res.json(result.rows);
  } catch {
    res.status(500).end();
  }
});
