PRAGMA journal_mode=WAL;
CREATE TABLE events (
    id INTEGER PRIMARY KEY,
    us INTEGER,             -- host microseconds since capture began, NULL for plain logs
    line TEXT NOT NULL,     -- normalized console line including any component label
    component TEXT,
    seq INTEGER,            -- per-session RDS sequence
    action TEXT,
    bytes INTEGER,
    mark TEXT
);
CREATE VIEW milestones AS
    SELECT mark, min(id) AS id, round(min(us)/1000000.0,3) AS seconds
    FROM events WHERE mark IS NOT NULL GROUP BY mark ORDER BY id;
CREATE VIEW gaps AS
    SELECT id, round(us/1000000.0,3) AS seconds,
           round((us-lag(us) OVER w)/1000000.0,6) AS silence_s,
           lag(line) OVER w AS previous, line AS following
    FROM events WINDOW w AS (ORDER BY id);
CREATE VIEW allocations AS
    SELECT component, bytes, sum(action='alloc') AS allocs, sum(action='free') AS frees,
           sum(CASE action WHEN 'alloc' THEN bytes ELSE -bytes END) AS net_bytes
    FROM events WHERE action IN ('alloc','free') GROUP BY component,bytes;
CREATE TABLE metrics (
    event_id INTEGER REFERENCES events(id),
    key TEXT,
    value
);
CREATE VIEW timing AS
    SELECT id, round(us/1e6,3) AS seconds, component, key, value
    FROM events JOIN metrics ON event_id=id;
