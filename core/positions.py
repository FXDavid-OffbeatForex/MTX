"""
Reads: positions, pending orders, history. Never dangerous, no confirm gate.

mt5's *_get() functions return None on error and () when there's simply
nothing open — those are NOT the same thing. None surfaces last_error();
() is a legitimate empty list.
"""

from datetime import datetime, timedelta

import MetaTrader5 as mt5

from core.connection import connect
from core.mt5map import ORDER_TYPE_NAME, POSITION_SIDE


def list_positions(symbol: str = None) -> list:
    connect()
    rows = mt5.positions_get(symbol=symbol) if symbol else mt5.positions_get()
    if rows is None:
        raise RuntimeError(f"positions_get() failed: {mt5.last_error()}")
    return [
        {
            "ticket":        int(p.ticket),
            "symbol":        str(p.symbol),
            "side":          POSITION_SIDE.get(p.type, str(p.type)),
            "volume":        float(p.volume),
            "price_open":    float(p.price_open),
            "sl":            float(p.sl),
            "tp":            float(p.tp),
            "price_current": float(p.price_current),
            "swap":          float(p.swap),
            "profit":        float(p.profit),
            "magic":         int(p.magic),
            "comment":       str(p.comment),
            "time":          str(datetime.fromtimestamp(p.time)),
        }
        for p in rows
    ]


def list_pending_orders(symbol: str = None) -> list:
    connect()
    rows = mt5.orders_get(symbol=symbol) if symbol else mt5.orders_get()
    if rows is None:
        raise RuntimeError(f"orders_get() failed: {mt5.last_error()}")
    return [
        {
            "ticket":        int(o.ticket),
            "symbol":        str(o.symbol),
            "type":          ORDER_TYPE_NAME.get(o.type, str(o.type)),
            "volume":        float(o.volume_current),
            "price_open":    float(o.price_open),
            "sl":            float(o.sl),
            "tp":            float(o.tp),
            "price_current": float(o.price_current),
            "time_setup":    str(datetime.fromtimestamp(o.time_setup)),
            "expiration":    str(datetime.fromtimestamp(o.time_expiration)) if o.time_expiration else None,
        }
        for o in rows
    ]


def get_history(from_date: str = None, to_date: str = None) -> list:
    connect()
    to_dt   = datetime.strptime(to_date, "%Y-%m-%d") if to_date else datetime.now()
    from_dt = datetime.strptime(from_date, "%Y-%m-%d") if from_date else (to_dt - timedelta(days=7))

    rows = mt5.history_deals_get(from_dt, to_dt)
    if rows is None:
        raise RuntimeError(f"history_deals_get() failed: {mt5.last_error()}")
    return [
        {
            "ticket":     int(d.ticket),
            "order":      int(d.order),
            "symbol":     str(d.symbol),
            "type":       ORDER_TYPE_NAME.get(d.type, str(d.type)),
            "entry":      "in" if d.entry == mt5.DEAL_ENTRY_IN else "out",
            "volume":     float(d.volume),
            "price":      float(d.price),
            "profit":     float(d.profit),
            "commission": float(d.commission),
            "swap":       float(d.swap),
            "time":       str(datetime.fromtimestamp(d.time)),
        }
        for d in rows
    ]


def _get_one_position(ticket: int):
    connect()
    rows = mt5.positions_get(ticket=int(ticket))
    if rows is None:
        raise RuntimeError(f"positions_get(ticket={ticket}) failed: {mt5.last_error()}")
    if not rows:
        raise RuntimeError(f"No open position with ticket {ticket}")
    return rows[0]


def _get_one_order(ticket: int):
    connect()
    rows = mt5.orders_get(ticket=int(ticket))
    if rows is None:
        raise RuntimeError(f"orders_get(ticket={ticket}) failed: {mt5.last_error()}")
    if not rows:
        raise RuntimeError(f"No pending order with ticket {ticket}")
    return rows[0]
