"""
Money-management guardrails + position sizing.

Deterministic, config-driven, code — not prompts. Two jobs:
  (a) check_guardrails_block_new() — block opening new risk when limits are breached.
  (b) evaluate_protective() — the mm_check heartbeat; reports breaches, and (when
      mm.enforce: true) also closes/flattens to enforce them unattended.

All guardrail/protective reads fail SAFE: a read error blocks new opens and is
reported as a breach, it never silently allows trading.
"""

from datetime import datetime, time as dtime

import MetaTrader5 as mt5

from core.connection import connect, load_config, account_info_dict
from core.positions import list_positions
from core.symbols import symbol_dict, normalize_volume


def _mm_cfg() -> dict:
    return load_config().get("mm", {}) or {}


def _day_start_balance(account: dict) -> float:
    """account.balance minus today's realized P/L (profit+commission+swap of
    today's closing deals). Robust because MT5 doesn't expose a direct
    'balance at midnight' figure."""
    midnight = datetime.combine(datetime.now().date(), dtime.min)
    connect()
    rows = mt5.history_deals_get(midnight, datetime.now())
    if rows is None:
        raise RuntimeError(f"history_deals_get() failed: {mt5.last_error()}")
    realized = sum(float(d.profit) + float(d.commission) + float(d.swap) for d in rows
                    if d.entry == mt5.DEAL_ENTRY_OUT)
    return account["balance"] - realized


def _today_pl(account: dict, positions: list) -> tuple:
    """Returns (day_start_balance, total_loss_today) where total_loss_today is the
    realized+floating loss since day start, as a positive number (0 if net positive)."""
    day_start = _day_start_balance(account)
    floating = sum(p["profit"] for p in positions)
    realized_today = account["balance"] - day_start
    total_pl = realized_today + floating
    loss = -total_pl if total_pl < 0 else 0.0
    return day_start, loss


def check_guardrails_block_new() -> str:
    """Returns a human reason string if a new position must be blocked, else None.
    Never raises — a guardrail read failure fails safe (blocks)."""
    try:
        cfg = _mm_cfg()
        max_positions = cfg.get("max_open_positions")
        max_loss_pct = cfg.get("max_daily_loss_pct")
        max_loss_money = cfg.get("max_daily_loss_money")

        if max_positions is None and max_loss_pct is None and max_loss_money is None:
            return None

        positions = list_positions()
        if max_positions is not None and len(positions) >= int(max_positions):
            return f"max_open_positions reached ({len(positions)} >= {max_positions})"

        if max_loss_pct is not None or max_loss_money is not None:
            account = account_info_dict()
            day_start, loss = _today_pl(account, positions)
            if max_loss_pct is not None and day_start > 0 and (loss / day_start * 100) >= float(max_loss_pct):
                return f"max_daily_loss_pct breached (lost {loss:.2f}, {loss / day_start * 100:.2f}% of {day_start:.2f})"
            if max_loss_money is not None and loss >= float(max_loss_money):
                return f"max_daily_loss_money breached (lost {loss:.2f} >= {max_loss_money})"

        return None
    except Exception as e:
        return f"guardrail check failed: {e}"


def evaluate_protective() -> dict:
    """Reads account + positions, evaluates protective rules, and (if mm.enforce)
    executes the resulting closes. Always returns a report even when enforce=false."""
    cfg = _mm_cfg()
    enforce = bool(cfg.get("enforce", False))

    breaches = []
    actions_taken = []

    try:
        account = account_info_dict()
        positions = list_positions()
    except Exception as e:
        return {
            "account": None,
            "breaches": [{"rule": "read_failure", "detail": str(e), "action": "none"}],
            "actions_taken": [],
        }

    equity_stop_pct = cfg.get("equity_stop_pct")
    if equity_stop_pct is not None:
        floor = account["balance"] * (1 - float(equity_stop_pct) / 100)
        if account["equity"] <= floor:
            breaches.append({
                "rule": "equity_stop_pct",
                "detail": f"equity {account['equity']:.2f} <= floor {floor:.2f}",
                "action": "flatten_all",
            })

    min_margin_level_pct = cfg.get("min_margin_level_pct")
    if min_margin_level_pct is not None:
        ml = account["margin_level"]
        if 0 < ml < float(min_margin_level_pct):
            breaches.append({
                "rule": "min_margin_level_pct",
                "detail": f"margin_level {ml:.2f} < {min_margin_level_pct}",
                "action": "flatten_all",
            })

    close_loss_pct = cfg.get("close_position_loss_pct")
    close_loss_money = cfg.get("close_position_loss_money")
    if close_loss_pct is not None or close_loss_money is not None:
        for p in positions:
            loss = -p["profit"] if p["profit"] < 0 else 0.0
            if loss <= 0:
                continue
            hit_pct = close_loss_pct is not None and account["balance"] > 0 and \
                (loss / account["balance"] * 100) >= float(close_loss_pct)
            hit_money = close_loss_money is not None and loss >= float(close_loss_money)
            if hit_pct or hit_money:
                breaches.append({
                    "rule": "close_position_loss",
                    "detail": f"ticket {p['ticket']} loss {loss:.2f}",
                    "action": f"close_position:{p['ticket']}",
                })

    if enforce and breaches:
        # Lazy import: core.trade imports this module, so import here to avoid a cycle.
        from core import trade

        wants_flatten = any(b["action"] == "flatten_all" for b in breaches)
        if wants_flatten:
            for p in positions:
                res = trade.close_position(p["ticket"], comment="mtx-mm-flatten", confirm=True)
                actions_taken.append({"ticket": p["ticket"], "action": "flatten_all", "result": res})
        else:
            for b in breaches:
                if b["action"].startswith("close_position:"):
                    ticket = int(b["action"].split(":", 1)[1])
                    res = trade.close_position(ticket, comment="mtx-mm-close", confirm=True)
                    actions_taken.append({"ticket": ticket, "action": "close_position", "result": res})

    return {"account": account, "breaches": breaches, "actions_taken": actions_taken}


def calc_position_size(symbol: str, risk_amount: float = None, risk_pct: float = None,
                        sl_price: float = None, sl_points: float = None) -> dict:
    if risk_amount is None and risk_pct is None:
        raise ValueError("provide risk_amount or risk_pct")
    if sl_price is None and sl_points is None:
        raise ValueError("provide sl_price or sl_points")

    account = account_info_dict()
    risk_money = float(risk_amount) if risk_amount is not None else (float(risk_pct) / 100 * account["equity"])

    s = symbol_dict(symbol)
    point = s["point"]

    if sl_points is not None:
        points = float(sl_points)
    else:
        entry = s["ask"]  # conservative reference; exact side is resolved at order time
        points = abs(entry - float(sl_price)) / point

    tick_value = s["tick_value"]
    tick_size = s["tick_size"]
    approx = False
    if tick_value and tick_size:
        value_per_point_per_lot = tick_value / (tick_size / point)
    else:
        value_per_point_per_lot = s["contract_size"] * point
        approx = True

    raw_volume = risk_money / (points * value_per_point_per_lot) if points and value_per_point_per_lot else 0.0
    volume = normalize_volume(symbol, raw_volume)

    result = {
        "volume": volume,
        "risk_money": risk_money,
        "sl_points": points,
        "value_per_point_per_lot": value_per_point_per_lot,
        "raw_volume": raw_volume,
    }
    if approx:
        result["approx"] = True
    return result
