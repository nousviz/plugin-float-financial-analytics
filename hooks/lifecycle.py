"""
hooks/lifecycle.py — Lifecycle hooks for float-financial-analytics.

Hooks run in their own subprocess with the credential broker available.
Reference: docs/06-sync-and-jobs.md "Lifecycle hooks"
"""

from __future__ import annotations

import sys
from pathlib import Path

_PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_PLUGIN_ROOT / "src"))

from nousviz_sdk.hooks import HookContext, HookResult

import float_financial_analytics_store as st  # noqa: E402
from float_financial_analytics_client import FloatError  # noqa: E402


def on_credentials_saved(ctx: HookContext) -> HookResult:
    """Probe Float with the saved token. A failure doesn't undo the save."""
    try:
        st.make_client().probe()
    except FloatError as e:
        return HookResult(ok=False, message=f"Token saved, but Float said: {e}")
    except Exception as e:
        return HookResult(ok=False, message=f"Token saved, but the check failed: {e.__class__.__name__}")
    return HookResult(
        ok=True,
        message="Float token works. Click 'Run sync' — the first run pulls up to 2 years of history.",
    )


def on_first_run_success(ctx: HookContext) -> HookResult:
    return HookResult(
        ok=True,
        message="Float data is in. The Overview now shows spend, balances, bills and reimbursements.",
    )
