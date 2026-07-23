"""
MT5 enum/retcode maps. No logic here — just dicts built off mt5.* attributes
so a package update can't silently break an integer we hardcoded.
"""

import MetaTrader5 as mt5

ORDER_TYPE = {
    "buy":        mt5.ORDER_TYPE_BUY,
    "sell":       mt5.ORDER_TYPE_SELL,
    "buy_limit":  mt5.ORDER_TYPE_BUY_LIMIT,
    "sell_limit": mt5.ORDER_TYPE_SELL_LIMIT,
    "buy_stop":   mt5.ORDER_TYPE_BUY_STOP,
    "sell_stop":  mt5.ORDER_TYPE_SELL_STOP,
}

# reverse map: int order type -> human string (for reads)
ORDER_TYPE_NAME = {v: k for k, v in ORDER_TYPE.items()}

POSITION_SIDE = {          # position type int -> side string
    mt5.POSITION_TYPE_BUY:  "buy",
    mt5.POSITION_TYPE_SELL: "sell",
}

RETCODE_NAME = {
    0:                                "OK",             # order_check's "no error" code
    mt5.TRADE_RETCODE_DONE:          "DONE",           # 10009
    mt5.TRADE_RETCODE_PLACED:        "PLACED",         # 10008 (pending accepted)
    mt5.TRADE_RETCODE_DONE_PARTIAL:  "DONE_PARTIAL",   # 10010
    mt5.TRADE_RETCODE_REJECT:        "REJECT",
    mt5.TRADE_RETCODE_REQUOTE:       "REQUOTE",
    mt5.TRADE_RETCODE_INVALID:       "INVALID",
    mt5.TRADE_RETCODE_INVALID_VOLUME: "INVALID_VOLUME",
    mt5.TRADE_RETCODE_INVALID_PRICE:  "INVALID_PRICE",
    mt5.TRADE_RETCODE_INVALID_STOPS:  "INVALID_STOPS",
    mt5.TRADE_RETCODE_NO_MONEY:       "NO_MONEY",
    mt5.TRADE_RETCODE_TRADE_DISABLED: "TRADE_DISABLED",
    mt5.TRADE_RETCODE_MARKET_CLOSED:  "MARKET_CLOSED",
    mt5.TRADE_RETCODE_CLIENT_DISABLES_AT: "CLIENT_DISABLES_AT",  # 10027, terminal AlgoTrading off
}

# Retcodes that mean "the operation succeeded":
SUCCESS_RETCODES = {
    mt5.TRADE_RETCODE_DONE,
    mt5.TRADE_RETCODE_PLACED,
    mt5.TRADE_RETCODE_DONE_PARTIAL,
}

# order_check success means "would be accepted" (it does not trade). In practice
# brokers report this as retcode 0 ("no error") as often as TRADE_RETCODE_DONE —
# 0 isn't one of the TRADE_RETCODE_* constants, it's just "check passed".
CHECK_OK_RETCODES = {0, mt5.TRADE_RETCODE_DONE}


def retcode_name(code: int) -> str:
    return RETCODE_NAME.get(code, str(code))
