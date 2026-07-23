"""MTX ASCII banner — sibling to MBT and the Offbeat Engine, in warm amber.

Same block-letter + waveform family as its siblings, but MTX wears amber
where MBT wears grey and the engine wears cyan: this one places real trades,
so it gets the "handle with care" color. No dependencies (usable before pip
install). Colour auto-detects, so captured/non-TTY output stays clean plain
text.

Preview:  python banner.py
"""

import os
import sys

_LOGO = [
    r"  ███╗   ███╗████████╗██╗  ██╗",
    r"  ████╗ ████║╚══██╔══╝╚██╗██╔╝",
    r"  ██╔████╔██║   ██║    ╚███╔╝ ",
    r"  ██║╚██╔╝██║   ██║    ██╔██╗ ",
    r"  ██║ ╚═╝ ██║   ██║   ██╔╝ ██╗",
    r"  ╚═╝     ╚═╝   ╚═╝   ╚═╝  ╚═╝",
]
_TAG = "   MT5 Trade eXecutor · place, manage, and guard real trades"
_WAVE = "   ╴╴╴╴╴╴╴╴╴╴╴╴╴╴╴╴╴╴╴╴╴╴╴╴╴╴╴╴╴╴╴╴╴╴╴╴╴╴╴╴╴╴╴╴╴╴╴╴╴╴"

# warm amber gradient, light to mid
_SHADES = [230, 222, 216, 209, 208, 202]


def _plain() -> str:
    return "\n" + "\n".join(_LOGO + ["", _TAG, _WAVE]) + "\n"


def _ansi() -> str:
    out = [f"\033[38;5;{s}m{line}\033[0m" for s, line in zip(_SHADES, _LOGO)]
    out.append("")
    out.append(f"\033[38;5;215m{_TAG}\033[0m")
    out.append(f"\033[38;5;208m{_WAVE}\033[0m")
    return "\n" + "\n".join(out) + "\n"


def _supports_color(stream) -> bool:
    return (hasattr(stream, "isatty") and stream.isatty()
            and os.environ.get("TERM") not in (None, "dumb")
            and not os.environ.get("NO_COLOR"))


def banner(color=None, stream=None) -> str:
    if color is None:
        color = _supports_color(stream or sys.stderr)
    return _ansi() if color else _plain()


if __name__ == "__main__":
    sys.stdout.write(banner(color=True))
