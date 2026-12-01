"""BTC race 24h bot: tranched core plus rally slices.

Strategy, all integer math, fully deterministic, standard library only:
- Core: buy one $100 tranche of CBBTC on each of the first 10 bars, so the
  whole $1,000 of starting cash is invested early and rides the window.
- Rally slices: once 35 closes of history exist, watch the trailing 35-bar
  mean of closes. When the latest close sits at least 80 bps above that
  mean, sell one $200 slice of the position (at most 3 slices out at once).
  Buy a slice back when the close falls at least 80 bps below the mean, or
  when the slice has been out for 240 bars, whichever comes first.
- Everything is sized in whole quote units (micro-USDC); buys are capped by
  the cash on hand so an order is never rejected for insufficient cash, and
  a slice is only sold while the position is worth at least $200.

The bot speaks agent-fun/bars-replay/v1 through the kit's Python shim,
which owns the wire: one reply per batch, echoing its seq.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"
TRANCHE_QUOTE = 100_000_000  # $100 of notional per core tranche
CORE_BARS = 10
SLICE_QUOTE = 200_000_000  # $200 of notional per rally slice
MAX_SLICES = 3
MEAN_BARS = 35
UP_BPS = 80  # sell when close is this far above the 35-bar mean
DOWN_BPS = 80  # buy back when close is this far below the 35-bar mean
REBUY_BARS = 240  # buy a slice back after this many bars, whatever the price
MAX_SLIPPAGE_BPS = 1000  # 10%: wide enough that a one-minute move never rejects

# Trailing closes (latest first is not needed; keep them in bar order).
closes = []
# How many tradable (non warm-up) bars with a fresh CBBTC bar have been seen.
bars_seen = 0
# How many core tranches have been bought.
core_bought = 0
# Open rally slices, in the order sold: {"sold_bar": int, "qty": int}.
slices = []


def _above(close, mean, bps):
    """True when close sits at least bps above mean, in integer math."""
    return close * 10000 >= mean * (10000 + bps)


def _below(close, mean, bps):
    """True when close sits at least bps below mean, in integer math."""
    return close * 10000 <= mean * (10000 - bps)


def _mean_35():
    """Mean of the trailing 35 closes, truncated, or None before 35 bars."""
    if len(closes) < MEAN_BARS:
        return None
    return sum(closes[-MEAN_BARS:]) // MEAN_BARS


def _qty_for_value(state, quote_units):
    """Quantity of the symbol worth quote_units at its latest close."""
    price = state.close(SYMBOL)
    if price is None or price <= 0:
        return 0
    sym = state.symbols[SYMBOL]
    scale = state.hello["capital"]["quote_scale"]
    return quote_units * 10 ** (sym["qty_scale"] + sym["price_scale"]) // (
        price * 10 ** scale
    )


def on_batch(state, batch):
    global core_bought, bars_seen
    if state.warming_up:
        return []
    fresh = any(b.get("symbol") == SYMBOL for b in batch.get("bars", []))
    if not fresh:
        return []
    close = state.close(SYMBOL)
    if close is None:
        return []
    closes.append(close)
    bars_seen += 1
    orders = []

    # Core: one $100 tranche per bar for the first ten bars.
    if core_bought < CORE_BARS:
        orders.append(
            {
                "side": "buy",
                "symbol": SYMBOL,
                "notional_quote_units": TRANCHE_QUOTE,
                "max_slippage_bps": MAX_SLIPPAGE_BPS,
            }
        )
        core_bought += 1
        return orders

    mean = _mean_35()
    if mean is None:
        return orders

    # Buy back slices that have mean-reverted or aged out, oldest first.
    # Buys in one reply may together spend at most the cash on hand, so
    # track what is left as each buyback is sized.
    cash_left = state.cash
    kept = []
    for sl in slices:
        reverted = _below(close, mean, DOWN_BPS)
        aged = bars_seen - sl["sold_bar"] >= REBUY_BARS
        if reverted or aged:
            amount = SLICE_QUOTE if SLICE_QUOTE < cash_left else cash_left
            if amount >= 1_000_000:  # at least the $1 minimum notional
                orders.append(
                    {
                        "side": "buy",
                        "symbol": SYMBOL,
                        "notional_quote_units": amount,
                        "max_slippage_bps": MAX_SLIPPAGE_BPS,
                    }
                )
                cash_left -= amount
            else:
                kept.append(sl)
        else:
            kept.append(sl)
    slices[:] = kept

    # Sell one fresh rally slice while fewer than three are out and the
    # position still holds at least a full slice's worth.
    if len(slices) < MAX_SLICES and _above(close, mean, UP_BPS):
        held = state.positions.get(SYMBOL)
        if held is not None and state.value(SYMBOL, held.qty) >= SLICE_QUOTE:
            qty = _qty_for_value(state, SLICE_QUOTE)
            if qty > 0 and qty <= held.qty:
                orders.append(
                    {
                        "side": "sell",
                        "symbol": SYMBOL,
                        "qty": qty,
                        "max_slippage_bps": MAX_SLIPPAGE_BPS,
                    }
                )
                slices.append({"sold_bar": bars_seen, "qty": qty})

    return orders


makefun_bars.run(on_batch)
