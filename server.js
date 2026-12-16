import {docs} from "./swagger.js";
import http from "node:http";
import pg from "pg";
import api from "./api.js";

const local = process.argv.includes("--local");
if (!local && !process.env.DATABASE_URL)
  throw Error("Set DATABASE_URL or run npm run local");
const db = local
  ? new (await import("@electric-sql/pglite")).PGlite()
  : new pg.Pool({
      connectionString: process.env.DATABASE_URL,
      max: 5,
      connectionTimeoutMillis: 10000,
    });
if (!local) db.on("error", (e) => console.error(e.code));
await db.query(`CREATE TABLE IF NOT EXISTS items(
 seq BIGSERIAL PRIMARY KEY, id TEXT UNIQUE NOT NULL, category TEXT NOT NULL,
 name VARCHAR(100) NOT NULL, amount INTEGER NOT NULL CHECK(amount BETWEEN 1 AND 1000)
)`);
const port = local ? 3011 : Number(process.env.PORT || 10000);
http
  .createServer(async (req, res) => {
    try {
      if (docs(req,res)) return;
      const opts = { method: req.method };
      if (["POST", "PUT"].includes(req.method)) {
        let size = 0,
          parts = [];
        for await (const part of req) {
          size += part.length;
          if (size > 8192) {
            res.writeHead(413);
            res.end();
            return;
          }
          parts.push(part);
        }
        opts.body = Buffer.concat(parts);
      }
      const reply = await api.fetch(
        new Request("http://localhost" + req.url, opts),
        db,
      );
      res.writeHead(reply.status, Object.fromEntries(reply.headers));
      res.end(await reply.text());
    } catch (e) {
      console.error(e.code);
      res.writeHead(500, { "Content-Type": "application/json" });
      res.end('{"error":"Internal error"}');
    }
  })
  .listen(port, local ? "127.0.0.1" : "0.0.0.0", () =>
    console.log("Listening on", port),
  );
