.headers on
.mode column
SELECT * FROM milestones;
SELECT seconds, silence_s, substr(previous,1,46) AS before, substr(following,1,46) AS after
FROM gaps ORDER BY silence_s DESC LIMIT 10;
SELECT component, allocs, frees, net_bytes FROM allocations WHERE bytes=4096;
SELECT count(*) AS mapping_flushes FROM events WHERE line LIKE '%mapping cache full%';
