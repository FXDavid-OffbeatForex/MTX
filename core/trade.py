"""
Build MT5 request dicts, validate with order_check, send with order_send.

One private builder per action, then a single _dispatch() that either
previews (order_check only) or executes (order_check + order_send),
gated by execution.mode / confirm and — for opening actions — the
money-management guardrails in core/mm.py.
"""

from datetime import datetime

import MetaTrader5 as mt5

from core.connection import connect, load_config
from core.mt5map import SUCCESS_RETCODES, CHECK_OK_RETCODES, retcode_name
from core.symbols import normalize_price, normalize_volume, pick_filling_mode
from core.positions import _get_one_position, _get_one_order
import core.mt5map as mt5map
from core import mm


def _exec_cfg() -> dict:
    return load_config().get("execution", {}) or {}


def _cfg_magic() -> int:
    return int(_exec_cfg().get("magic", 0))


def _cfg_deviation() -> int:
    return int(_exec_cfg().get("deviation", 20))


def _check_to_dict(chk) -> dict:
    if chk is None:
        return {"retcode": None, "retcode_name": None, "mt5_last_error": mt5.last_error()}
    return {
        "retcode":      int(chk.retcode),
        "retcode_name": retcode_name(chk.retcode),
        "comment":      str(chk.comment),
        "balance":      float(chk.balance),
        "equity":       float(chk.equity),
        "profit":       float(chk.profit),
        "margin":       float(chk.margin),
        "margin_free":  float(chk.margin_free),
        "margin_level": float(chk.margin_level),
    }


def _result_to_dict(res) -> dict:
    if res is None:
        return {"executed": False, "mt5_last_error": mt5.last_error()}
    return {
        "executed":     res.retcode in SUCCESS_RETCODES,
        "retcode":      int(res.retcode),
        "retcode_name": retcode_name(res.retcode),
        "comment":      str(res.comment),
        "deal":         int(res.deal),
        "order":        int(res.order),
        "price":        float(res.price),
        "volume":       float(res.volume),
    }


# ---------------------------------------------------------------- builders

def _build_open(symbol: str, side: str, volume: float, sl=None, tp=None, comment=None) -> dict:
    connect()
    tick = mt5.symbol_info_tick(symbol)
    if tick is None:
        raise RuntimeError(f"No tick for '{symbol}': {mt5.last_error()}")
    price = tick.ask if side == "buy" else tick.bid
    return {
        "action":       mt5.TRADE_ACTION_DEAL,
        "symbol":       symbol,
        "volume":       normalize_volume(symbol, volume),
        "type":         mt5map.ORDER_TYPE[side],
        "price":        float(price),
        "sl":           normalize_price(symbol, sl) if sl else 0.0,
        "tp":           normalize_price(symbol, tp) if tp else 0.0,
        "deviation":    _cfg_deviation(),
        "magic":        _cfg_magic(),
        "comment":      comment or "mtx",
        "type_time":    mt5.ORDER_TIME_GTC,
        "type_filling": pick_filling_mode(symbol),
    }


def _build_pending(symbol: str, order_type: str, volume: float, price: float,
                    sl=None, tp=None, expiration=None, comment=None) -> dict:
    exp_epoch = 0
    type_time = mt5.ORDER_TIME_GTC
    if expiration:
        exp_epoch = int(datetime.strptime(expiration, "%Y-%m-%d %H:%M").timestamp())
        type_time = mt5.ORDER_TIME_SPECIFIED

    return {
        "action":       mt5.TRADE_ACTION_PENDING,
        "symbol":       symbol,
        "volume":       normalize_volume(symbol, volume),
        "type":         mt5map.ORDER_TYPE[order_type],
        "price":        normalize_price(symbol, price),
        "sl":           normalize_price(symbol, sl) if sl else 0.0,
        "tp":           normalize_price(symbol, tp) if tp else 0.0,
        "deviation":    _cfg_deviation(),
        "magic":        _cfg_magic(),
        "comment":      comment or "mtx",
        "type_time":    type_time,
        "expiration":   exp_epoch,
        "type_filling": pick_filling_mode(symbol),
    }


def _build_modify_position(ticket: int, sl=None, tp=None) -> dict:
    pos = _get_one_position(ticket)
    return {
        "action":   mt5.TRADE_ACTION_SLTP,
        "position": int(ticket),
        "symbol":   pos.symbol,
        "sl":       normalize_price(pos.symbol, sl) if sl is not None else float(pos.sl),
        "tp":       normalize_price(pos.symbol, tp) if tp is not None else float(pos.tp),
        "magic":    _cfg_magic(),
    }


def _build_modify_pending(ticket: int, price=None, sl=None, tp=None, expiration=None) -> dict:
    ordr = _get_one_order(ticket)
    sym  = ordr.symbol

    exp_epoch = ordr.time_expiration
    type_time = ordr.type_time
    if expiration:
        exp_epoch = int(datetime.strptime(expiration, "%Y-%m-%d %H:%M").timestamp())
        type_time = mt5.ORDER_TIME_SPECIFIED

    return {
        "action":     mt5.TRADE_ACTION_MODIFY,
        "order":      int(ticket),
        "price":      normalize_price(sym, price) if price is not None else float(ordr.price_open),
        "sl":         normalize_price(sym, sl) if sl is not None else float(ordr.sl),
        "tp":         normalize_price(sym, tp) if tp is not None else float(ordr.tp),
        "type_time":  type_time,
        "expiration": exp_epoch,
    }


def _build_close(ticket: int, volume=None, comment=None) -> dict:
    pos = _get_one_position(ticket)
    side_to_close = mt5map.POSITION_SIDE[pos.type]
    close_type = mt5map.ORDER_TYPE["sell"] if side_to_close == "buy" else mt5map.ORDER_TYPE["buy"]

    tick = mt5.symbol_info_tick(pos.symbol)
    if tick is None:
        raise RuntimeError(f"No tick for '{pos.symbol}': {mt5.last_error()}")
    close_price = tick.bid if side_to_close == "buy" else tick.ask

    vol = normalize_volume(pos.symbol, volume) if volume else float(pos.volume)
    return {
        "action":       mt5.TRADE_ACTION_DEAL,
        "symbol":       pos.symbol,
        "volume":       min(vol, float(pos.volume)),   # never over-close
        "type":         close_type,
        "position":     int(ticket),                    # makes this a close, not a new trade
        "price":        float(close_price),
        "deviation":    _cfg_deviation(),
        "magic":        _cfg_magic(),
        "comment":      comment or "mtx-close",
        "type_time":    mt5.ORDER_TIME_GTC,
        "type_filling": pick_filling_mode(pos.symbol),
    }


def _build_cancel(ticket: int) -> dict:
    return {"action": mt5.TRADE_ACTION_REMOVE, "order": int(ticket)}


# ---------------------------------------------------------------- dispatch

def _dispatch(request: dict, confirm: bool, kind: str) -> dict:
    connect()
    mode = _exec_cfg().get("mode", "confirm")

    # Guardrails always run before any live send of an opening action,
    # in both confirm and auto mode.
    if kind in ("open", "pending"):
        blocked = mm.check_guardrails_block_new()
        if blocked:
            return {"executed": False, "blocked_by_guardrail": blocked}

    chk = mt5.order_check(request)
    check = _check_to_dict(chk)

    will_execute = (mode == "auto") or (confirm is True)
    if not will_execute:
        return {
            "executed": False,
            "mode": mode,
            "preview": check,
            "hint": "call again with confirm=true to execute (or set execution.mode: auto)",
        }

    if chk is None or chk.retcode not in CHECK_OK_RETCODES:
        return {"executed": False, "rejected_by_check": check}

    res = mt5.order_send(request)
    return _result_to_dict(res)


# ---------------------------------------------------------------- public API

def open_position(symbol, side, volume, sl=None, tp=None, comment=None, confirm=False) -> dict:
    if side not in ("buy", "sell"):
        raise ValueError("side must be 'buy' or 'sell'")
    req = _build_open(symbol, side, volume, sl, tp, comment)
    return _dispatch(req, confirm, "open")


def place_pending_order(symbol, order_type, volume, price, sl=None, tp=None,
                         expiration=None, comment=None, confirm=False) -> dict:
    if order_type not in ("buy_limit", "sell_limit", "buy_stop", "sell_stop"):
        raise ValueError("order_type must be one of buy_limit, sell_limit, buy_stop, sell_stop")
    req = _build_pending(symbol, order_type, volume, price, sl, tp, expiration, comment)
    return _dispatch(req, confirm, "pending")


def modify_position(ticket, sl=None, tp=None, confirm=False) -> dict:
    req = _build_modify_position(ticket, sl, tp)
    return _dispatch(req, confirm, "modify")


def modify_pending_order(ticket, price=None, sl=None, tp=None, expiration=None, confirm=False) -> dict:
    req = _build_modify_pending(ticket, price, sl, tp, expiration)
    return _dispatch(req, confirm, "modify")


def close_position(ticket, volume=None, comment=None, confirm=False) -> dict:
    req = _build_close(ticket, volume, comment)
    return _dispatch(req, confirm, "close")


def cancel_pending_order(ticket, confirm=False) -> dict:
    req = _build_cancel(ticket)
    return _dispatch(req, confirm, "cancel")
