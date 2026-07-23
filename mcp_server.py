"""
MTX MCP server — MT5 Trade eXecutor. Execution sibling of MBT: MBT reads/backtests,
MTX places and manages real trades. Config-driven, never guesses broker constraints
(reads symbol_info, validates via order_check).

Register (run once, inside the MTX folder):
    claude mcp add MTX python "<abs path>/MTX/mcp_server.py"
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from banner import banner
from mcp.server.fastmcp import FastMCP

from core.connection import load_config, connect, account_info_dict, terminal_ok
from core.symbols import symbol_dict
from core.positions import list_positions, list_pending_orders, get_history as _get_history
from core import mm as _mm
from core import trade as _trade

mcp = FastMCP("MTX — MT5 Trade eXecutor")


# --------------------------------------------------------------------- reads

@mcp.tool()
def ping() -> dict:
    """Check whether the MT5 terminal is running and reachable. Use this first
    if any other tool returns an error, to confirm the connection is alive."""
    try:
        return terminal_ok()
    except Exception as e:
        return {"connected": False, "error": str(e)}


@mcp.tool()
def get_config() -> dict:
    """Show the active MTX configuration: terminal path, account login id,
    execution mode, and money-management summary. Password is redacted.
    Contains local paths — do not share this output publicly."""
    try:
        cfg = load_config()
        login = cfg.get("login") or {}
        return {
            "mt5_path": cfg.get("mt5_path"),
            "login_account": login.get("account"),
            "execution": cfg.get("execution", {}),
            "mm": cfg.get("mm", {}),
            "note": "contains local paths — do not share publicly",
        }
    except Exception as e:
        return {"error": str(e)}


@mcp.tool()
def get_account_info() -> dict:
    """Balance, equity, margin, margin_free, margin_level, profit, currency,
    leverage, and login id for the connected account."""
    try:
        return account_info_dict()
    except Exception as e:
        return {"error": str(e)}


@mcp.tool()
def get_symbol_info(symbol: str) -> dict:
    """Broker-reported symbol constraints and the current bid/ask: digits, point,
    volume_min/max/step, stops/freeze level (in points), contract size, tick value,
    spread, and filling mode. Everything a trade must be normalized against."""
    try:
        s = symbol_dict(symbol)
        s["min_stop_distance_price"] = s["stops_level_points"] * s["point"]
        return s
    except Exception as e:
        return {"error": str(e)}


@mcp.tool()
def get_positions(symbol: str = None) -> dict:
    """List open positions (optionally filtered by symbol). volume is in lots,
    sl/tp are absolute prices."""
    try:
        rows = list_positions(symbol)
        return {"count": len(rows), "positions": rows}
    except Exception as e:
        return {"error": str(e)}


@mcp.tool()
def get_pending_orders(symbol: str = None) -> dict:
    """List working pending orders (buy_limit/sell_limit/buy_stop/sell_stop),
    optionally filtered by symbol. volume is in lots, sl/tp/price are absolute prices."""
    try:
        rows = list_pending_orders(symbol)
        return {"count": len(rows), "orders": rows}
    except Exception as e:
        return {"error": str(e)}


@mcp.tool()
def get_history(from_date: str = None, to_date: str = None) -> dict:
    """Closed deals between from_date and to_date ('YYYY-MM-DD'). Defaults to the
    last 7 days through now if omitted."""
    try:
        rows = _get_history(from_date, to_date)
        return {"count": len(rows), "deals": rows}
    except Exception as e:
        return {"error": str(e)}


@mcp.tool()
def calc_position_size(symbol: str, risk_pct: float = None, risk_amount: float = None,
                        sl_price: float = None, sl_points: float = None) -> dict:
    """Compute a broker-correct position size (in lots) from a risk budget and stop
    distance. Provide EITHER risk_pct (% of equity) OR risk_amount (account currency),
    and EITHER sl_price (absolute price) OR sl_points (distance in points).
    Does not place a trade — pass the returned 'volume' into open_position."""
    try:
        return _mm.calc_position_size(symbol, risk_amount, risk_pct, sl_price, sl_points)
    except Exception as e:
        return {"error": str(e)}


@mcp.tool()
def mm_check() -> dict:
    """Evaluate money-management guardrails (equity stop, margin level, per-position
    loss limits) against the live account. Always reports breaches; if config's
    mm.enforce is true it also executes the protective closes. Safe to poll on a cron."""
    try:
        return _mm.evaluate_protective()
    except Exception as e:
        return {"error": str(e)}


# -------------------------------------------------------------------- writes

@mcp.tool()
def open_position(symbol: str, side: str, volume: float, sl: float = None, tp: float = None,
                   comment: str = None, confirm: bool = False) -> dict:
    """Open a market position. side: 'buy' or 'sell'. volume in lots (normalized to the
    symbol's step/min/max). sl/tp are absolute prices (optional). In execution.mode
    'confirm', omitting confirm returns a validated preview only — no trade is sent;
    call again with confirm=true to execute. In 'auto' mode it executes immediately."""
    try:
        return _trade.open_position(symbol, side, volume, sl, tp, comment, confirm)
    except Exception as e:
        return {"error": str(e)}


@mcp.tool()
def place_pending_order(symbol: str, order_type: str, volume: float, price: float,
                         sl: float = None, tp: float = None, expiration: str = None,
                         comment: str = None, confirm: bool = False) -> dict:
    """Place a pending order. order_type: 'buy_limit', 'sell_limit', 'buy_stop', or
    'sell_stop'. volume in lots, price/sl/tp are absolute prices. expiration is an
    optional 'YYYY-MM-DD HH:MM' (server time); omitted means good-till-cancelled.
    Same confirm/auto gating as open_position."""
    try:
        return _trade.place_pending_order(symbol, order_type, volume, price, sl, tp,
                                           expiration, comment, confirm)
    except Exception as e:
        return {"error": str(e)}


@mcp.tool()
def modify_position(ticket: int, sl: float = None, tp: float = None, confirm: bool = False) -> dict:
    """Change SL/TP on an open position. sl/tp are absolute prices; omit one to leave
    it unchanged, pass 0 to remove it. Same confirm/auto gating as open_position."""
    try:
        return _trade.modify_position(ticket, sl, tp, confirm)
    except Exception as e:
        return {"error": str(e)}


@mcp.tool()
def modify_pending_order(ticket: int, price: float = None, sl: float = None, tp: float = None,
                          expiration: str = None, confirm: bool = False) -> dict:
    """Change price/SL/TP/expiration on a working pending order. Absolute prices;
    omit a field to leave it unchanged. expiration is 'YYYY-MM-DD HH:MM'. Same
    confirm/auto gating as open_position."""
    try:
        return _trade.modify_pending_order(ticket, price, sl, tp, expiration, confirm)
    except Exception as e:
        return {"error": str(e)}


@mcp.tool()
def close_position(ticket: int, volume: float = None, comment: str = None, confirm: bool = False) -> dict:
    """Close an open position, in whole or in part. volume in lots; omit for a full
    close (partial close leaves the remainder open). Same confirm/auto gating as
    open_position."""
    try:
        return _trade.close_position(ticket, volume, comment, confirm)
    except Exception as e:
        return {"error": str(e)}


@mcp.tool()
def cancel_pending_order(ticket: int, confirm: bool = False) -> dict:
    """Cancel a working pending order. Same confirm/auto gating as open_position."""
    try:
        return _trade.cancel_pending_order(ticket, confirm)
    except Exception as e:
        return {"error": str(e)}


if __name__ == "__main__":
    print(banner(stream=sys.stderr), file=sys.stderr)
    mcp.run(transport="stdio")
