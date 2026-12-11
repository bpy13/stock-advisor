# Why the nightly Yahoo refresh fails (round 28 Task 1.1, 2026-12-11)

## The answer
A new HTTPS connection to Yahoo takes 12 to 14 seconds on the owner's PC. yfinance's
`history()` gives up after 10 seconds. It then hides the timeout: it logs "possibly
delisted; no price data found" and returns no bars. Our walk counted each as
`failed` ("no bars returned"). Every fetch opened a new connection, so nearly every
fetch failed. Yahoo is not refusing us, and yfinance 1.7.0 is not broken by a Yahoo
change.

## Evidence
Each line is marked **checked** (run today and read) or **inferred**.

1. **Checked.** Five watchlist stocks (0005.HK, 0388.HK, C, CNY=X, HKD=X) through
   `prices_cli._fetch_with_limit` and the Yahoo source, daily and hourly: every fetch
   returned 0 bars after 10.0 s (one took 25.7 s, the first, which also fetched the
   cookie and crumb). No exception reached our code. yfinance logged
   `possibly delisted; no price data found` each time. No HTTP status reached us,
   because yfinance swallowed the timeout.
2. **Checked.** The same chart URL (`query2.finance.yahoo.com/v8/finance/chart/C`)
   through yfinance's own session with a 30 to 60 s timeout: status 200 with full data.
   The first request took 22.7 to 28.9 s; later requests on the same thread took 0.3
   to 0.6 s. So Yahoo answers, and only a new connection is slow.
3. **Checked.** One fresh curl_cffi session per browser profile, same URL:
   `chrome`, `chrome120`, `chrome124`, `chrome131`, `firefox` took 11.6 to 14.1 s;
   `chrome110`, `chrome116`, `safari`, `edge101` took 1.1 to 1.4 s. The curl command
   line took 1.1 s. yfinance uses the `chrome` profile.
4. **Checked.** The PC's DNS server is 10.3.0.2, on the adapter "NordWhisper" (a
   NordVPN tunnel), which is up. It resolves `query2.finance.yahoo.com` to 10.0.0.128,
   a private address. Public DNS (1.1.1.1) times out. So Yahoo traffic goes through
   the VPN.
5. **Inferred.** The VPN path slows the TLS handshake of newer Chrome profiles (their
   larger first message) by about 11 seconds. The fault sits on this PC's network
   path, not at Yahoo. Not checked with the VPN off: switching it is the owner's
   setting.
6. **Checked.** curl_cffi keeps one connection per thread (`use_thread_local_curl`,
   `curl_cffi/requests/session.py`). The walk ran each fetch on a new thread (round 23
   Task 1.3), so every fetch paid the slow connection, even after a success.
7. **Checked.** Same four stocks in one thread with the old code: all 0 bars after
   10 s. A timed-out request drops its connection, so the next request starts a new
   one and times out too. This is why the old code (one thread) also failed: on 3, 6,
   7 and 8 Dec it hit the 3,600 s limit (about 850 fetches at 10 s or more each).
8. **Inferred.** Why 7 fetches succeed each night: the handshake time varies (11.6 to
   14.1 s measured), and a few handshakes finish under 10 s. Why 4 and 5 Dec worked
   (`done=423`): the slow path was not in use those nights, perhaps with the VPN off.
   Neither was checked.
9. **Checked.** yfinance 1.8.0 (3 Nov 2026), the newest release: its notes mention
   curl_cffi 0.17, price-split repair and `Tickers` additions, nothing on timeouts or
   connections. A version change is not the fix.
10. **Checked.** Round 23's research blamed CPU work under power throttling. That is
    still true for CPU, but it does not explain 9 and 10 Dec: `cpu=16s` over
    `wall=3600s`, with about 340 fetches ending at 10 s each.

## The fix
- The Yahoo source passes `timeout=60` to `history()`, so a slow new connection
  succeeds. It passes `raise_errors=True`, so a timeout is an error with its real type
  instead of an empty answer.
- The walk runs all fetches on one long-lived thread (`prices_cli._FetchThread`), so
  the connection is reused. A cut-off fetch keeps its thread; the walk starts a new one.
- The step's log line names the first error once:
  `store yahoo: done= failed=N (first error: <type>: <message>) cut_off= ...`.

## Proof after the fix
**Checked.** The first 10 watchlist rows through `record_minutes._refresh_with_limit`
(the nightly path): `store yahoo: done=20 failed=0 cut_off=0 bars_added=114 wall=62s
cpu=12s`. About 3 s per fetch, so the full walk of about 430 fetches should take about
22 minutes (**inferred**). The stock lead reads the next night's Yahoo line.
