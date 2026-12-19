CREATE TABLE IF NOT EXISTS relay_docs(path TEXT PRIMARY KEY, body TEXT);
CREATE TRIGGER IF NOT EXISTS relay_delete AFTER INSERT ON relay_docs
WHEN NEW.body IS NULL BEGIN
  DELETE FROM relay_docs WHERE path=NEW.path;
END;

-- A single page serializes transfers. Unfinished chunks are never visible to readers.
CREATE TABLE IF NOT EXISTS relay_stage(n INTEGER PRIMARY KEY, part TEXT NOT NULL);
CREATE TRIGGER IF NOT EXISTS relay_restart AFTER INSERT ON relay_stage
WHEN NEW.n=0 BEGIN
  DELETE FROM relay_stage WHERE n>0;
END;

-- The empty name denotes an immutable asset, retrievable only by revision.
CREATE TABLE IF NOT EXISTS relay_revisions(id INTEGER PRIMARY KEY, path TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS relay_heads(path TEXT PRIMARY KEY, rev INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS relay_parts(
  rev INTEGER NOT NULL, n INTEGER NOT NULL, part TEXT NOT NULL, PRIMARY KEY(rev,n));
CREATE TRIGGER IF NOT EXISTS relay_publish AFTER INSERT ON relay_revisions BEGIN
  INSERT INTO relay_parts SELECT NEW.id,n,part FROM relay_stage;
  INSERT OR REPLACE INTO relay_heads SELECT NEW.path,NEW.id WHERE NEW.path<>'';
  DELETE FROM relay_stage;
END;
