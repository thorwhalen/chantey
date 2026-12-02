# SPDX-License-Identifier: MIT
"""CLI over the listening verbs: ``chantey <verb> [args]`` prints the verb's JSON answer.

    chantey audio-list --limit 5
    chantey audio-play 2
    chantey audio-play "rates outlook" --from-start
    chantey audio-seek --by-s -30
    chantey audio-next
    chantey audio-status
"""

from __future__ import annotations

import json
import sys

from chantey.tools import TOOLS


def _json_egress(result, *, out=None, err=None) -> int:
    """Print a verb's answer as JSON; exit 1 when it says it did not work."""
    (out or sys.stdout).write(json.dumps(result, ensure_ascii=False, indent=1) + "\n")
    return 0 if not isinstance(result, dict) or result.get("ok", True) else 1


def main(argv=None) -> int:
    """Run one verb (``argv``, default the command line)."""
    import cw

    return cw.dispatch(list(TOOLS), argv, convention=cw.MODERN, egress=_json_egress, prog="chantey")


if __name__ == "__main__":
    raise SystemExit(main())
