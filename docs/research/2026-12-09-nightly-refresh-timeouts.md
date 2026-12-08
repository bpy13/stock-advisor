# Why the nightly price refresh times out (round 23, Task 1.1)

Written 2026-12-09 by worker slot 4. Each claim is marked **checked** (seen in a log, a file
or a probe run in this task) or **inferred** (reasoned from checked facts, not proven).
Nothing was written to the live store and no service or scheduled task was touched. The
probes fetched 5 symbols from Yahoo only (ABBV, DUK, GE, 9988.HK, 9999.HK; none is a holding)
in memory or into a scratch copy of 5 store files, each run under a 5-minute limit.

## Answer in short

**Cause (checked by an A/B probe, 2 rounds):** the nightly run is a headless background process,
so Windows power throttling slows it 3 to 6 times. The same Yahoo daily fetch took 8.5 to 11.9 s
with throttling left to Windows, and 1.7 to 3.5 s with the process opted out. The Yahoo step is
CPU-bound, not network-bound: yfinance's price repair (`repair=True`), mostly its
`_fix_bad_div_adjust`, takes 50 of 67 s of a profiled fetch; the network takes about 2 s per symbol.

**Why one timeout becomes two (checked):** a timed-out source keeps running in its thread. On 8
December the Yahoo walk went on writing hourly files until at least 00:14, an hour after its
timeout, while Alpaca and then Futu ran beside it in the same throttled process.

**Not yet proven (inferred):** why some nights are fast (12 to 20 minutes) and others hit the
limit. The two likely reasons: (a) how much CPU Windows gives a throttled process that night
(throttled work goes to the 4 slow cores, 16-19, which queue jobs also use); (b) Yahoo answering
slowly. Evidence favours (a): on every slow night Alpaca, a different server, slowed by the same
factor (part 3). What tells them apart: log each step's process CPU seconds beside its wall time.
After the opt-out, steady step times mean (a); slow steps with low CPU time mean (b).

## 1. Each night since 2026-11-20 (checked)

From `data/cache/prices_intraday/recorder_log.txt`. The log writes one line when a step ends;
each step starts when the line before it was written. "done/failed, +bars" is the log's count.
The run starts at 22:00.

| night | minute bars | yahoo | alpaca | futu |
|---|---|---|---|---|
| 11-20 | 22:00-22:02 | 22:02-22:35 (33 min) 422/4, +1391 | 22:35-23:35 (60 min) TIMEOUT | 23:35-00:37 (62 min) TIMEOUT |
| 11-21 | 22:00-22:00 | 22:00-22:18 (18 min) 423/3, +880 | 22:18-22:32 (14 min) 234/0, +1700 | 22:32-22:40 (8 min) 0/178, +0 |
| 11-22 | 22:00-22:00 | 22:00-22:15 (15 min) 423/3, +2 | 22:15-22:28 (13 min) 234/0, +0 | 22:28-22:36 (8 min) 0/178, +0 |
| 11-23 | 22:00-22:01 | 22:01-22:17 (16 min) 423/3, +360 | 22:17-22:34 (17 min) 234/0, +0 | 22:34-22:42 (8 min) 0/178, +0 |
| 11-24 | 22:00-22:00 | 22:00-22:15 (15 min) 423/3, +1316 | 22:15-22:28 (13 min) 234/0, +936 | 22:28-22:36 (8 min) 0/178, +0 |
| 11-25 | 22:00-22:00 | 22:00-22:17 (17 min) 423/3, +1315 | 22:17-22:31 (14 min) 234/0, +936 | 22:31-22:39 (8 min) 0/178, +0 |
| 11-26 | 22:00-22:00 | 22:00-22:16 (16 min) 423/3, +1314 | 22:16-22:33 (17 min) 234/0, +936 | 22:33-22:42 (9 min) 0/178, +0 |
| 11-27 | 22:00-22:01 | 22:01-22:56 (56 min) 418/8, +449 | 22:56-23:20 (24 min) 234/0, +234 | 23:20-23:30 (10 min) 0/178, +0 |
| 11-28 | 22:00-22:02 | 22:02-22:42 (40 min) 423/3, +392 | 22:42-23:25 (43 min) 234/0, +351 | 23:25-23:37 (12 min) 0/178, +0 |
| 11-29 | 22:00-22:01 | 22:01-22:19 (18 min) 423/3, +2 | 22:19-22:32 (13 min) 234/0, +0 | 22:32-22:39 (8 min) 0/178, +0 |
| 11-30 | 22:00-22:03 | 22:03-22:43 (40 min) 423/3, +463 | 22:43-23:26 (43 min) 234/0, +234 | 23:26-23:34 (9 min) 0/178, +0 |
| 12-01 | 22:00-22:00 | 22:00-23:00 (60 min) TIMEOUT | 23:00-00:00 (60 min) TIMEOUT | 00:00-00:11 (11 min) 0/178, +0 |
| 12-02 | 22:00-22:01 | 22:01-23:02 (61 min) TIMEOUT | 23:02-00:02 (60 min) TIMEOUT | 00:02-00:11 (9 min) 0/178, +0 |
| 12-03 | 22:00-22:05 | 22:05-23:05 (60 min) TIMEOUT | 23:05-23:35 (31 min) 234/0, +1212 | 23:35-23:47 (12 min) 0/178, +0 |
| 12-04 | 22:00-22:03 | 22:03-22:21 (18 min) 423/3, +1173 | 22:21-22:34 (12 min) 234/0, +702 | 22:34-22:41 (8 min) 0/178, +0 |
| 12-05 | 22:00-22:00 | 22:00-22:18 (18 min) 423/3, +956 | 22:18-22:36 (18 min) 234/0, +936 | 22:36-22:44 (8 min) 0/178, +0 |
| 12-06 | 22:00-22:48 | 22:48-23:48 (60 min) TIMEOUT | 23:48-00:22 (34 min) 234/0, +0 | 00:22-00:30 (8 min) 0/178, +0 |
| 12-07 | 22:00-22:01 | 22:01-23:01 (60 min) TIMEOUT | 23:01-00:01 (60 min) TIMEOUT | 00:01-00:11 (10 min) 0/178, +0 |
| 12-08 | 22:00-22:02 | 22:02-23:02 (60 min) TIMEOUT | 23:02-00:02 (60 min) TIMEOUT | still running at 00:15 on 12-09 |

- No other refresh log is kept. `data/cache/store/refresh_log.txt` is from a manual run on
  2026-11-11; the scheduled task does not keep the run's console output (checked:
  `scripts/register_recorder_task.ps1` starts python with no redirect). Per-symbol warnings
  are therefore lost.
- Per-symbol timing for the night of 8 December comes from the store files' write times (each
  symbol is written once when fetched). Yahoo daily wrote 209 of 216 files from 22:02:51 to
  23:03:06, 17.4 s per symbol on average. Alpaca daily wrote 117 files from 23:02:47 to
  00:01:31, 30.4 s per symbol. On a normal night the whole Alpaca step does 234 fetches in 12
  to 14 minutes, about 3 s per fetch.
- No code on the refresh path changed between 2026-11-17 and 2026-12-08 (checked:
  `git log` on `price_sources/`, `prices_cli.py`, `price_store.py`, `quality.py`,
  `calendars.py`, `config/`, the environment files). Fast and slow nights ran the same code.

## 2. What a step does (checked, from the code)

`scripts/record_minutes.py` `refresh_store()` runs `prices_cli.refresh(source, ["1d", "60m"])`
for yahoo, then alpaca, then futu, one after another.

- **Symbols.** Every watchlist row the source serves, holdings first, then index funds, then
  the rest. Daily first for all, then hourly. Hourly skips the OTHER market (indices, FX,
  futures). Yahoo: 216 daily + 210 hourly = 426 fetches. Alpaca: 117 US symbols x 2 = 234.
  Futu: 89 HK symbols x 2 = 178.
- **What is missing.** Daily: nothing is worked out. The whole history is fetched every night:
  Yahoo `period="max"` with `repair=True`; Alpaca from 2000-01-01, twice (raw and adjusted).
  The reason in the code: the adjusted history changes after every dividend. Hourly: from the
  last stored bar minus 7 days (`HOURLY_OVERLAP_DAYS`).
- **Pace.** 0.5 s pause after each fetch (`PAUSE_SECONDS`). No other pacing for Yahoo or
  Alpaca. Futu has its own rate limiter and history quota.
- **Retries and waits.** Yahoo: yfinance 1.7.0 with `retries = 0`; each request has a 10 s
  timeout; a 429 answer raises an error, which counts the symbol as failed (it never waits).
  Alpaca: `requests.get(..., timeout=30)`, no retry; pages of 10,000 bars. A failed symbol is
  logged and the walk goes on.
- **The 3,600-second limit** applies to the whole source step (both intervals): one daemon
  thread per source, `thread.join(3600)`. When the join gives up, the thread is **not stopped**;
  it runs on until the process ends. The run's own limit is 3 hours (`RUN_LIMIT_SECONDS`,
  `os._exit(3)`); the scheduled task's limit is 4 hours.

## 3. Why 12 minutes one night and over 60 another

| guess | verdict | evidence |
|---|---|---|
| The process is throttled by Windows and starved of CPU | **main cause (checked); its night-to-night size inferred** | see below |
| yfinance price repair makes the Yahoo step CPU-heavy | **checked, a multiplier** | profile: `_fix_bad_div_adjust` 50.5 of 66.9 s for GE + DUK; network 4.9 s. Without repair the same five symbols took 0.6 to 4.1 s each; with repair 9 to 107 s |
| A timed-out thread keeps running and slows the next step | **checked** | 8 Dec: Yahoo hourly files written 23:03 to 00:14, after Yahoo's 23:02 timeout, beside Alpaca's walk; the two threads' writes stall and resume in the same second (23:14:06, 23:40:31, 23:58:40) |
| Yahoo answers slowly or refuses (rate limit) | **unlikely (inferred)** | probes: 1 to 3 requests per symbol, 1.9 to 2.7 s network per symbol, all status 200. A refusal would show as failed symbols; failed stays at 3 on most nights. Alpaca, a different server, slowed by the same factor on the same nights (11-27, 11-28, 11-30) |
| A growing backlog asked again each night | **no (checked)** | the job count is fixed (426 / 234 / 178); hourly asks only from the last bar minus 7 days. Daily is a full re-download every night, but it is the same size every night |
| One symbol hangs | **no (checked)** | 8 Dec write times show a steady slow walk; the longest gap between Yahoo daily files was 238 s, none near 10 minutes |
| Another heavy job at the same hour | **partly (inferred)** | queue jobs ran on every night, slow and fast alike. Average threads 22:00-00:00: 28 and 32 on the fast nights of 4 and 5 Dec; 18 on the slow 7 and 8 Dec. The queue's total does not explain it. What may matter is what runs on the slow cores 16-19, which the queue does not record. The news backfill runs at 02:00, after the refresh |
| Memory pressure | **no (checked once)** | the live run used 205 MB at 00:15 on 9 Dec; disk busy time 1-4 %, PC CPU 34-45 % during the probes |

**The throttling evidence.**
- The live run on 8 December used 290 s of CPU in 135 minutes (00:15, 9 Dec), about 4 % of
  one core. It holds one Yahoo connection and its Futu connection. It is waiting, not computing
  and not downloading (checked).
- A warm probe process fetched GE in 36.5 s: 2.7 s network, 2.1 s process CPU. The other
  31.7 s it was waiting for a CPU (checked).
- A/B in one process, same symbols, mode alternated twice (checked):

  | mode | GE | DUK |
  |---|---|---|
  | throttling left to Windows | 8.5 s, 8.5 s | 11.9 s, 10.5 s |
  | opted out of throttling | 3.4 s, 3.5 s | 1.7 s, 1.9 s |

  The probe started from an interactive session. The nightly run starts from a scheduled task
  through `conhost.exe --headless`, with no window. The working agreement notes that Windows
  cuts such a process to about 0.15 of a core. The nightly run does not opt out (checked: no
  `SetProcessInformation` call in `scripts/record_minutes.py`; `scripts/run_rebuild_backtest.py`
  has one).
- With repair, Yahoo daily is about 1 to 3 s of real CPU per symbol. Throttled to a few
  percent of a core, 216 symbols cannot finish in an hour. Unthrottled, the estimate is
  about 7 to 13 minutes for Yahoo daily (inferred from the A/B times x 216).

## 4. What a timed-out step leaves behind (checked)

- **Work done before the limit is kept.** Each symbol is written as soon as it is fetched,
  through a temporary file and a rename (`price_store._write_atomic`). On 8 December, 209
  Yahoo daily files and all 117 Alpaca daily files carry that night's write time. The plan's
  "a timed-out step adds nothing that night" is not right; the log line is what is lost.
- **The log line is lost.** A timeout writes only "ERROR timeout after 3600 s". The done,
  failed and bars-added counts of the work done are not logged.
- **The thread runs on.** It keeps fetching and writing after its timeout and competes with
  the steps after it (part 3). It stops only when the process exits. If the 3-hour watchdog
  ends the process mid-write, the rename keeps the old file whole; a `.tmp` file may be left.
- **Which symbols miss out.** The walk always goes in the same order: daily before hourly,
  holdings first. A timeout therefore skips the same tail every night. In the store at 00:15
  on 9 Dec, 1 Yahoo daily file was older than 7 Dec. All 89 Futu hourly files and 27 Futu
  daily files were also older; the Futu step was still running.

## 5. Recommendation

**Fixes in the code (for Task 1.3):**
1. **Opt the nightly run out of Windows power throttling** at the start of
   `record_minutes.main()`. `scripts/run_rebuild_backtest.py` `_run_unthrottled_on_job_cpus()`
   already does this. Move the opt-out to one shared helper rather than copying it. Whether to
   also pin the run to CPUs 4-19 is a separate choice: the working agreement asks it for
   CPU-heavy jobs; this run is single-threaded and mostly light.
2. **Stop a timed-out walk.** Give `prices_cli.refresh` a deadline, or a stop flag, checked
   before each symbol. Then a source that runs out of time ends at the next symbol and frees
   the process for the next step. Return the counts so far, so the log line keeps done,
   failed and bars added, marked as timed out.
3. **Log each step's wall time and process CPU seconds.** This tells cause (a) from cause (b)
   on later nights (see "Answer in short").
4. **Cut the repair work (a decision for the stock lead, not taken here).** Yahoo is the
   preferred daily source only for HK and OTHER (`price_store.PREFERRED_SOURCES`); US daily
   comes from Alpaca. Repair is the costly part. Options: keep `repair=True` only for HK
   daily; or keep it everywhere and rely on fix 1. The repaired values change what the store
   holds, so the option changes data, not only speed.

**Outside the code's reach:**
- How Windows schedules a throttled background process. Fix 1 removes the throttling, but the
  run still shares cores with queue jobs on CPUs 4-19.
- Yahoo's and Alpaca's own speed and limits. The probes show no refusals, but nothing in the
  code can make a slow server faster.
- The PC being asleep or restarted at 22:00 (the task's `StartWhenAvailable` runs it later).
