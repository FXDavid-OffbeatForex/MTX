"""
Symbol info + normalization. Every price and volume that goes into a trade
request MUST pass through normalize_price / normalize_volume — failing to
round to volume_step / digits is the #1 source of order_send rejections
after a bad filling mode.

MTX never guesses broker constraints: everything here is read straight from
symbol_info and validated broker-side via order_check.
"""

import MetaTrader5 as mt5

from core.connection import connect


def symbol_dict(symbol: str) -> dict:
    connect()
    si = mt5.symbol_info(symbol)
    if si is None:
        raise RuntimeError(f"Unknown symbol '{symbol}': {mt5.last_error()}")
    if not si.visible:                       # must be in Market Watch to trade
        mt5.symbol_select(symbol, True)      # enable it; re-read regardless of return
        si = mt5.symbol_info(symbol)

    tick = mt5.symbol_info_tick(symbol)
    if tick is None:
        raise RuntimeError(f"No tick for '{symbol}': {mt5.last_error()}")

    return {
        "symbol":              symbol,
        "digits":               int(si.digits),
        "point":                float(si.point),
        "volume_min":           float(si.volume_min),
        "volume_max":           float(si.volume_max),
        "volume_step":          float(si.volume_step),
        "stops_level_points":   int(si.trade_stops_level),   # min SL/TP distance, points
        "freeze_level_points":  int(si.trade_freeze_level),
        "contract_size":        float(si.trade_contract_size),
        "tick_value":           float(si.trade_tick_value),
        "tick_size":            float(si.trade_tick_size),
        "spread_points":        int(si.spread),
        "filling_mode":         int(si.filling_mode),         # bitmask
        "bid":                  float(tick.bid),
        "ask":                  float(tick.ask),
    }


def normalize_volume(symbol: str, volume: float) -> float:
    s = symbol_dict(symbol)
    step = s["volume_step"]
    steps = round(volume / step)
    vol = steps * step
    vol = max(s["volume_min"], min(s["volume_max"], vol))
    # kill float dust: round to the step's own decimal places
    decimals = len(str(step).split(".")[-1]) if "." in str(step) else 0
    return round(vol, decimals)


def normalize_price(symbol: str, price: float) -> float:
    s = symbol_dict(symbol)
    return round(price, s["digits"])


def pick_filling_mode(symbol: str):
    """Return an ORDER_FILLING_* the symbol supports. filling_mode is a bitmask:
    bit0 (1) = FOK allowed, bit1 (2) = IOC allowed."""
    fm = symbol_dict(symbol)["filling_mode"]
    if fm & 1:
        return mt5.ORDER_FILLING_FOK
    if fm & 2:
        return mt5.ORDER_FILLING_IOC
    return mt5.ORDER_FILLING_RETURN   # last resort (valid for pending/market-return)
