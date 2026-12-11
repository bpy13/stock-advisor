# Weekly reports from the stock lead

One file a week, `<yyyy-MM-dd>.md`, dated the Sunday it covers, written by the standing Fable
session (`docs/fable-session.md`, section 6). The orchestrator relays each new file to the
owner, also by Telegram.

**Goal** (the owner, 2026-12-11): "so the main goal is to help me to learn more about the works
done, about the stock, about the algorithm, etc." So the report teaches: it says in plain words
what was done and why, what it taught us about stocks and markets, and how the algorithm works
and changed. This goal replaced the first format's cap of 15 lines and its fixed lines.

Rules:
- Plain words, short sentences. Define each term the first time it appears, every week.
- Readable on a phone: short sections, short bullets, no tables.
- Numbers come from the ledger, the board files and the study files; the last line names the
  sources and says what the stock lead did not check itself.
- No holding, trade size or account detail of the owner.
- Nothing here is a question for the owner unless the last section says so; questions go to
  `docs/inbox.md`.

**Telegram** (the owner, 2026-12-11; requests Task R32): only the section "What we tested, and
what it taught us" goes to Telegram. Keep that heading word for word, and write the section so
it reads alone: it opens with the week's count and defines every term it uses itself.

Sections, in this order (skip one that has nothing to say, except the first and the last):
1. **In one line:** where the research stands.
2. **How the algorithm works:** the gates and terms this week's results need, briefly.
3. **What we tested, and what it taught us:** each signal with its reason, the gate it
   reached, the key number, and the lesson. A passed signal comes first.
4. **How the algorithm changed this week.**
5. **What changed in the tool you use:** a signal promoted or demoted, a label rule, a repair;
   or "unchanged".
6. **Broken now:** what does not work, and what happens next.
7. **Spent:** US dollars this week, and on what.
8. **Next week.**
9. **From the owner:** what the stock lead needs from him, or "nothing".

**Telegram:** the nightly 22:00 run (`record_minutes.send_reports`, `stock_advisor/report_telegram.py`) sends each new report's "What we tested, and what it taught us" section once; a later edit sends nothing.
