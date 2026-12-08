# Why `news.db-wal` is 13 GB (round 16, Task 1.2, 2026-12-08)

Read-only on the live store (`stock_advisor\data\cache\news\`). No row contents were read or printed;
the WAL scan read only the 24-byte frame headers. Each finding is marked **checked** (a command run
today, output read) or **inferred**.

## Answer

- The WAL grew because it **did not restart for 139,346 commits** in a row (about 3.17 million
  frames). Some connection held a read open the whole time, so every checkpoint could copy pages
  but none could reset the file to its start. It was not one huge transaction: the largest
  single commit in that stretch was 3,269 frames (13 MB). **checked** (frame-header scan below)
- The file **stays at 13 GB** although the pin has ended, because the code never set
  `journal_size_limit` (it was -1): SQLite then keeps a WAL file at its largest size ever and
  reuses it from the start. **checked** (`PRAGMA journal_size_limit` = -1; the WAL has restarted
  about 39 times since the long stretch, and its newest frames sit at its start)
- Automatic checkpoints are on (`wal_autocheckpoint` = 1000 pages) and `journal_mode` is `wal`;
  the code sets only `journal_mode=WAL` (`store.py`) and never turns checkpoints off. **checked**
- Checkpoints work now: a passive checkpoint on a short connection copied all frames. **checked**

## Sizes

| when (8 Dec, HK) | news.db | news.db-wal | news.db-shm |
|---|---|---|---|
| 13:21, before the passive checkpoint | 7,019,511,808 | 13,099,239,272 | 32,768 |
| 13:22, after it | 7,019,569,152 | 13,099,239,272 | 32,768 |

`PRAGMA wal_checkpoint(PASSIVE)` returned (busy 0, frames in WAL 820, copied 820) in 0.02 s. The
file size does not change: a checkpoint never shrinks the WAL. **checked**

## The WAL frame headers

Each WAL restart takes a new salt (+1), and new frames overwrite the file from its start, so the
salts left in the file show its history (scan of all 3,179,427 frame headers, 470 s, read-only):

| salt (last digits) | frames in file | commits | distinct pages | largest commit (frames) | db size in pages, first → last |
|---|---|---|---|---|---|
| …674 (newest) | 0–71 | 18 | 33 | 8 | 1,713,762 → 1,713,765 |
| …673 | 72–819 | 146 | 455 | 264 | 1,713,748 → 1,713,762 |
| …672 | 820–999 | 57 | 74 | 9 | 1,713,732 → 1,713,748 |
| …670 | 1,000–4,084 | 1 | 3,085 | 3,085 | 1,713,573 |
| …637 | 4,085–4,686 | 152 | 266 | 42 | 1,710,518 → 1,710,548 |
| …635 (the long stretch) | 4,687–3,179,426 | 139,346 | 338,761 | 3,269 | 1,632,353 → 1,710,213 |

In the long stretch the same 338,761 pages were rewritten about 9 times each: many small commits,
no restart. **checked** During it the database grew by about 78,000 pages (320 MB), which fits the
02:00 backfill's run of 6 Dec 02:00 to 8 Dec 09:05. **inferred**

## Who held the read

Not identified. What the evidence rules out:

- **A transaction left open in the code.** Every write in `stock_advisor` and `scripts` runs
  inside `with conn:`; store reads are fetched in full. The dashboard opens and closes the store
  per call; the bench and research scripts open read-only connections and close them. **checked**
  (code read)
- **A writer pinning its own old snapshot.** Its next write would fail at once with "database is
  locked". The watcher log has 6 such lines on 6 Dec 15:00 and none from then to now; the backfill
  log has none in its 6–8 Dec run. **checked**
- **The old watcher (4.7 GB) held it until its restart at 13:05.** At least 37 restarts of about
  1,000 frames each followed the long stretch. The watcher alone writes about 9 frames a minute
  (113 frames from 13:22 to 13:35), so those restarts needed the backfill's heavier writes: the
  pin ended before the backfill finished at 09:05, while the old watcher still ran. **inferred**
- **Queue jobs.** Every stock queue job on 5–8 Dec ran 1 to 44 minutes; none spans the stretch.
  **checked** (queue job files)

The two most likely causes:

1. **A long read inside the 02:00 backfill's own process.** Its log is silent from 6 Dec 03:24 to
   19:48 and from 19:48 to 7 Dec 12:44 (scoring and clustering phases, no per-batch lines), and the
   pin ended during its last hours. A read on a second connection, or a read statement left
   unfinished while the backfill itself only read, would pin the WAL and raise no lock error.
   **inferred**
2. **Overlapping reads that never left a gap.** The watcher reads every minute and refreshes its
   model every 6 hours (`load_event_records` reads all events with their embeddings; such full
   reads took over 10 minutes before), while the slow poll, the dashboard and queue jobs read too.
   A restart needs a moment with no reader at all just after a full checkpoint; while the backfill
   commits several times a second, that moment may not come. **inferred**

What tells them apart: the watcher now checkpoints after every cycle and logs a warning naming
`news.db-wal` once the WAL holds 250,000 frames (about 1 GB) without a restart. During the next
long backfill run:
- the warning appears and keeps rising through quiet hours of the backfill log, and stops when a
  backfill phase ends → cause 1;
- the frame count drops back now and then, in step with the watcher's reads → cause 2.
At the moment the warning shows, the processes that have `news.db` open can be listed with
Sysinternals `handle.exe news.db` (not installed here) to name the reader.

## The fix (this task)

- `NewsStore` sets `PRAGMA journal_size_limit` to 64 MB on every connection, so the first WAL
  restart after a pin ends trims the file back to 64 MB (tested: a 3.7 MB WAL pinned by a reader
  shrank to the limit on the next write after the reader let go).
- `NewsStore.checkpoint()` runs a passive checkpoint (blocks nobody) and returns (frames in WAL,
  frames copied); the watcher calls it after each cycle and warns as above.
- Tests: `tests/news/test_store.py::test_wal_file_shrinks_back_once_a_long_reader_lets_go`,
  `tests/news/test_news_cli.py::test_watch_warns_when_the_wal_keeps_growing`.

## What remains by hand (for the stock lead)

- Nothing must be done by hand: once a process running the new code writes to the store and the
  WAL restarts (about every 1,000 frames), that process trims the file to 64 MB. The running
  watcher started at 13:05 has the old code, so it never trims; the 02:00 backfill runs the code
  in the project folder at start. The trim therefore comes with the first of: a watcher restart
  after the project folder has this commit, or the next 02:00 backfill run. **inferred** (behaviour
  checked on a test file, not on the live one)
- To reclaim the 13 GB at once instead: on a short connection, `PRAGMA busy_timeout = 5000;
  PRAGMA wal_checkpoint(TRUNCATE);`. It takes the write lock, so other writers wait (up to their
  30 s timeout); it waits for every reader to finish, copies the few hundred pending frames (under a
  second) and cuts the file to 0 bytes. If a long read runs (the watcher's model refresh can take
  minutes) it gives up with "busy" after 5 s and changes nothing; run it again. Result row
  (0, 0, 0) means done. Not run by the worker, as the task says.
- No `VACUUM` is needed: `freelist_count` is 0, so `news.db` holds no free pages. A vacuum would
  rewrite the 7 GB file and lock out every writer for its whole run (tens of minutes; not
  measured).
