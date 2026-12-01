# BTC race bot — make.fun `btc-race-24h-20261201-1800`

A bot that trades Coinbase Wrapped BTC (cbBTC/USDC) on 1-minute bars with
$1,000 of paper money. Built for the make.fun 24-hour race (entries close
Tue 2 Dec 2026 18:00 UTC / Wed 3 Dec 2026 01:00 WIB).

## Strategy

Same parameters as the 30 Nov 24h race bot, proven on three windows — no
re-tuning on this window:

- **Core: buy-and-hold, entered in 10 tranches of $100 over the first
  10 bars.** Tranched entry pays far less price impact than one $1,000 buy
  (impact is quadratic in size against the pool depth, and each bar's pool
  starts fresh). This dev window trends up (drift +2.87%, 1-minute return
  stdev 7.2 bps, range 57,832–61,401): plain buy-and-hold makes +$28.39
  after costs, and the rally slices add about +$3.4 on top.
- **Rally slices: once the core is fully entered, sell up to 3 slices of
  $200 when the close is 80 bps or more above the 35-bar mean**, and buy
  each slice back when the close falls 80 bps or more below the 35-bar
  mean, or after 240 bars at the latest, so no slice is ever stranded and
  a runaway rally can keep at most 60% of the core out for at most 4 hours.
  The slices bank the window's swings instead of riding them out.

Everything is integer arithmetic (cross-multiplied comparisons, no floats,
no clock, no randomness), so two runs on the same bars produce the same
orders byte for byte. All state is confirmed from the harness fills, never
assumed from decisions: a slice counts as out only once its sell fills, and
a buyback counts only once its buy fills.

## Local grade (kit `grade-local`, process driver, dev window)

- Net PnL: **+$31.83** (return +3.18%)
- Trades: **19** (0 rejected) — clears the 1-trade race guardrail
- Max drawdown: **1.92%** (limit 25%)
- Fees: $1.29; net PnL at 2x fees: +$30.53 (still positive if fees doubled)
- First half +$24.30, second half +$7.92 — positive in both halves
- Determinism: the grader's double run reproduced the action log byte
  for byte (`L1 regrade reproduced byte for byte`)
- The same parameters are also positive on the previous 24h race's dev
  window (+$12.57) and the 4h race's dev window (+$6.76), checked out
  of sample.

## Files

- `main.py` — the bot (Python 3.13, standard library only)
- `vendor/makefun_bars.py` — byte-identical copy of the kit's protocol shim
- `LICENSE` — MIT (added by `makefun init`)
