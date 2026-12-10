CREATE TABLE demo_stores (id INTEGER PRIMARY KEY, version INTEGER NOT NULL DEFAULT 1, data TEXT NOT NULL);
--> statement-breakpoint
CREATE TABLE demo_sessions (token_hash TEXT PRIMARY KEY, username TEXT NOT NULL, role TEXT NOT NULL CHECK (role IN ('pharmacy','officer')), pharmacy_id INTEGER, expires TEXT NOT NULL);
--> statement-breakpoint
CREATE TABLE demo_audit (id TEXT PRIMARY KEY, at TEXT NOT NULL, actor TEXT NOT NULL, action TEXT NOT NULL, detail TEXT NOT NULL);
