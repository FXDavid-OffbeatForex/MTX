"""
MT5 connection + config loading.

Mirrors MBT's core/connection.py: config.yaml is the single source of truth,
load_config() is cached, connect() is idempotent. Extended here with an
optional explicit login, since MTX places real trades and some setups run
the terminal unattended (no operator already logged in).
"""

import os
import yaml
import MetaTrader5 as mt5


def _toolkit_root() -> str:
    """MTX folder (parent of core/)."""
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load_dotenv_best_effort() -> None:
    """Tiny KEY=VALUE .env parser. Never raises — missing/malformed .env is fine.
    Existing environment variables win (a .env value never overrides one already set)."""
    path = os.path.join(_toolkit_root(), ".env")
    if not os.path.exists(path):
        return
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, _, value = line.partition("=")
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                if key and key not in os.environ:
                    os.environ[key] = value
    except OSError:
        pass


_load_dotenv_best_effort()

_CONFIG_CACHE = None


def load_config() -> dict:
    """Load config.yaml from the MTX root. Cached after first read."""
    global _CONFIG_CACHE
    if _CONFIG_CACHE is not None:
        return _CONFIG_CACHE

    path = os.path.join(_toolkit_root(), "config.yaml")
    if not os.path.exists(path):
        raise FileNotFoundError(
            "config.yaml not found. Copy config.example.yaml to config.yaml "
            "and set your MT5 path (and, if needed, login)."
        )

    with open(path, encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}

    _CONFIG_CACHE = cfg
    return cfg


def _resolve_env(value):
    """"${NAME}" -> os.environ["NAME"]; anything else is returned unchanged."""
    if isinstance(value, str) and value.startswith("${") and value.endswith("}"):
        name = value[2:-1]
        return os.environ.get(name)
    return value


def connect() -> bool:
    """
    Initialize the MT5 connection using the path in config.yaml, then log in
    only if a login.account is configured. Idempotent — safe to call before
    every operation.
    """
    cfg  = load_config()
    path = (cfg.get("mt5_path") or "").strip()

    ok = mt5.initialize(path=path) if path else mt5.initialize()
    if not ok:
        raise RuntimeError(f"MT5 initialize failed: {mt5.last_error()}")

    login = cfg.get("login") or {}
    acct  = login.get("account")
    if acct:
        pw     = _resolve_env(login.get("password"))
        server = login.get("server")
        if not mt5.login(int(acct), password=pw, server=server):
            raise RuntimeError(f"MT5 login failed: {mt5.last_error()}")

    return True


def account_info_dict() -> dict:
    connect()
    info = mt5.account_info()
    if info is None:
        raise RuntimeError(f"account_info() returned None: {mt5.last_error()}")
    return {
        "login":        int(info.login),
        "balance":      float(info.balance),
        "equity":       float(info.equity),
        "margin":       float(info.margin),
        "margin_free":  float(info.margin_free),
        "margin_level": float(info.margin_level),
        "profit":       float(info.profit),
        "currency":     str(info.currency),
        "leverage":     int(info.leverage),
        "trade_allowed": bool(info.trade_allowed),
    }


def terminal_ok() -> dict:
    connect()
    info = mt5.terminal_info()
    if info is None:
        raise RuntimeError(f"terminal_info() returned None: {mt5.last_error()}")
    return {
        "connected":     True,
        "terminal":      str(info.name),
        "build":         int(info.build),
        "trade_allowed": bool(info.trade_allowed),
        "path":          str(info.path),
    }
