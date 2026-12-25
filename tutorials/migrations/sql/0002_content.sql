-- Lesson content. The embedded JSON in content/subjects is the seed; the API
-- can change it, and rows it wrote have edited = 1 so the seed leaves them be.
CREATE TABLE subjects (
	id       TEXT PRIMARY KEY,
	position INTEGER NOT NULL DEFAULT 0,
	title    TEXT NOT NULL,
	icon     TEXT NOT NULL,
	hue      INTEGER NOT NULL,
	summary  TEXT NOT NULL,
	tracks   TEXT NOT NULL, -- JSON array of {id, title, from?}
	edited   INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE units (
	subject_id TEXT NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
	id         TEXT NOT NULL,
	position   INTEGER NOT NULL DEFAULT 0,
	title      TEXT NOT NULL,
	track      TEXT NOT NULL,
	stage      TEXT NOT NULL DEFAULT '',
	summary    TEXT NOT NULL,
	edited     INTEGER NOT NULL DEFAULT 0,
	PRIMARY KEY (subject_id, id)
);
CREATE TABLE lessons (
	n          INTEGER PRIMARY KEY, -- also the docid in lesson_fts
	subject_id TEXT NOT NULL,
	unit_id    TEXT NOT NULL,
	id         TEXT NOT NULL,
	position   INTEGER NOT NULL DEFAULT 0,
	title      TEXT NOT NULL,
	blocks     TEXT NOT NULL, -- JSON array of blocks
	quiz       TEXT NOT NULL, -- JSON array of questions
	edited     INTEGER NOT NULL DEFAULT 0,
	updated_at INTEGER NOT NULL DEFAULT (unixepoch()),
	UNIQUE (subject_id, unit_id, id),
	FOREIGN KEY (subject_id, unit_id) REFERENCES units(subject_id, id) ON DELETE CASCADE
);
CREATE INDEX lessons_order ON lessons(subject_id, unit_id, position);
-- Tombstones: what the API deleted, so the seed does not bring it back.
-- kind is subject, unit or lesson; key is "s", "s/u" or "s/u/l".
CREATE TABLE deleted (
	kind TEXT NOT NULL,
	key  TEXT NOT NULL,
	PRIMARY KEY (kind, key)
);
-- seed_hash: the sha256 of the seed last applied.
CREATE TABLE content_meta (
	key   TEXT PRIMARY KEY,
	value TEXT NOT NULL
);
-- Ask settings (ask_provider, ask_model, ask_base_url, ask_api_key).
CREATE TABLE settings (
	key   TEXT PRIMARY KEY,
	value TEXT NOT NULL
);
-- Full-text search over lessons; docid = lessons.n. The Go code writes rows,
-- the trigger removes them, also when a unit or subject delete cascades.
CREATE VIRTUAL TABLE lesson_fts USING fts4(title, body, tokenize=unicode61);
CREATE TRIGGER lessons_fts_delete AFTER DELETE ON lessons BEGIN
	DELETE FROM lesson_fts WHERE docid = old.n;
END;
