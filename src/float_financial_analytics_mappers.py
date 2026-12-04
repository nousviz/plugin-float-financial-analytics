"""
src/float_financial_analytics_mappers.py — Float API record → table row.

Pure functions, no I/O, no SDK imports. Field paths come from Float's
OpenAPI document (GET https://api.floatfinancial.com/v1/openapi). Every mapper tolerates missing
or null nested objects: the spec marks many of them nullable.

Money: Float sends integer minor units. Each row keeps `*_minor` (exact, as
sent) plus a major-unit NUMERIC derived from the ISO 4217 exponent, so
dashboards can show 123.45 without knowing the currency's decimals.
"""

from __future__ import annotations

import json
from decimal import Decimal
from typing import Any


# ISO 4217 minor-unit exponents that are not 2.
_EXPONENT = {
    **{c: 0 for c in (
        "BIF", "CLP", "DJF", "GNF", "ISK", "JPY", "KMF", "KRW", "PYG",
        "RWF", "UGX", "UYI", "VND", "VUV", "XAF", "XOF", "XPF",
    )},
    **{c: 3 for c in ("BHD", "IQD", "JOD", "KWD", "LYD", "OMR", "TND")},
    "CLF": 4,
    "UYW": 4,
}


def exponent(currency: str | None) -> int:
    return _EXPONENT.get((currency or "").upper(), 2)


def to_major(minor: int | None, currency: str | None) -> Decimal | None:
    if minor is None:
        return None
    return Decimal(int(minor)).scaleb(-exponent(currency))


def _obj(v: Any) -> dict[str, Any]:
    return v if isinstance(v, dict) else {}


def _money(v: Any) -> tuple[int | None, str | None, Decimal | None]:
    m = _obj(v)
    minor = m.get("value")
    cur = m.get("currency")
    minor = int(minor) if isinstance(minor, (int, float)) else None
    return minor, cur, to_major(minor, cur)


def _raw(rec: dict[str, Any]) -> str:
    return json.dumps(rec, default=str)


# ── Transactional ──────────────────────────────────────────────────────────


def card_transaction(r: dict[str, Any]) -> dict[str, Any]:
    minor, cur, amt = _money(r.get("total"))
    m_minor, m_cur, m_amt = _money(r.get("merchant_total"))
    merchant, card, user, team = _obj(r.get("merchant")), _obj(r.get("card")), _obj(r.get("user")), _obj(r.get("team"))
    return {
        "id": r.get("id"),
        "type": r.get("type"),
        "transacted_at": r.get("transacted_at"),
        "authorized_at": r.get("authorized_at"),
        "created_at": r.get("created_at"),
        "updated_at": r.get("updated_at"),
        "amount_minor": minor,
        "currency": cur,
        "amount": amt,
        "merchant_amount_minor": m_minor,
        "merchant_currency": m_cur,
        "merchant_amount": m_amt,
        "merchant_name": merchant.get("name"),
        "merchant_raw_name": merchant.get("raw_name"),
        "merchant_category_code": merchant.get("category_code"),
        "merchant_category_name": merchant.get("category_name"),
        "card_id": card.get("id"),
        "card_name": card.get("name"),
        "user_id": user.get("id"),
        "user_email": user.get("email"),
        "team_id": team.get("id"),
        "team_name": team.get("name"),
        "vendor_id": _obj(r.get("vendor")).get("id"),
        "review_status": r.get("review_status"),
        "accounting_stage": r.get("accounting_stage"),
        "spend_compliance_status": r.get("spend_compliance_status"),
        "is_valid_for_export": r.get("is_valid_for_export"),
        "receipt_count": len(r.get("receipts") or []),
        "raw": _raw(r),
    }


def account_transaction(r: dict[str, Any]) -> dict[str, Any]:
    minor, cur, amt = _money(r.get("total"))
    account = _obj(r.get("account"))
    return {
        "id": r.get("id"),
        "type": r.get("type"),
        "description": r.get("description"),
        "created_at": r.get("created_at"),
        "updated_at": r.get("updated_at"),
        "amount_minor": minor,
        "currency": cur or r.get("account_currency") or account.get("currency"),
        "amount": amt,
        "account_id": account.get("id"),
        "account_type": r.get("account_type") or account.get("type"),
        "spender_email": _obj(r.get("spender")).get("email"),
        "team_name": _obj(r.get("team")).get("name"),
        "vendor_name": _obj(r.get("vendor")).get("name"),
        "gl_code_external_id": _obj(r.get("gl_code")).get("external_id"),
        "raw": _raw(r),
    }


def bill(r: dict[str, Any]) -> dict[str, Any]:
    minor, cur, amt = _money(r.get("total"))
    return {
        "id": r.get("id"),
        "status": r.get("status"),
        "export_status": r.get("export_status"),
        "invoice_number": r.get("invoice_number"),
        "invoice_date": r.get("invoice_date"),
        "due_date": r.get("due_date"),
        "payment_terms": r.get("payment_terms"),
        "memo": r.get("memo"),
        "payee_id": _obj(r.get("payee")).get("id"),
        "payee_name": _obj(r.get("payee")).get("name"),
        "creator_email": _obj(r.get("creator")).get("email"),
        "approval_policy_name": _obj(r.get("approval_policy")).get("name"),
        "funding_source_name": _obj(r.get("funding_source")).get("name"),
        "amount_minor": minor,
        "currency": cur,
        "amount": amt,
        "created_at": r.get("created_at"),
        "updated_at": r.get("updated_at"),
        "raw": _raw(r),
    }


def payment(r: dict[str, Any]) -> dict[str, Any]:
    minor, cur, amt = _money(r.get("amount"))
    return {
        "id": r.get("id"),
        "payment_date": r.get("date"),
        "status": r.get("status"),
        "resource_id": r.get("resource_id"),
        "resource_type": r.get("resource_type"),
        "amount_minor": minor,
        "currency": cur,
        "amount": amt,
        "failure_reason": r.get("failure_reason"),
        "funding_source_name": _obj(r.get("funding_source")).get("name"),
        "account_transaction_id": _obj(r.get("account_transaction")).get("id"),
        "raw": _raw(r),
    }


def reimbursement(r: dict[str, Any]) -> dict[str, Any]:
    minor, cur, amt = _money(r.get("total"))
    return {
        "id": r.get("id"),
        "title": r.get("title"),
        "requester_email": _obj(r.get("requester")).get("email"),
        "team_name": _obj(r.get("team")).get("name"),
        "approval_state": r.get("approval_state"),
        "payment_status": r.get("payment_status"),
        "marked_as_paid": r.get("marked_as_paid"),
        "export_status": r.get("export_status"),
        "accounting_review_status": r.get("accounting_review_status"),
        "amount_minor": minor,
        "currency": cur,
        "amount": amt,
        "expense_count": len(r.get("expenses") or []),
        "approved_at": r.get("approved_at"),
        "created_at": r.get("created_at"),
        "updated_at": r.get("updated_at"),
        "raw": _raw(r),
    }


# ── Reference ──────────────────────────────────────────────────────────────


def account(r: dict[str, Any]) -> dict[str, Any]:
    minor, cur, amt = _money(r.get("account_balance"))
    return {
        "id": r.get("id"),
        "type": r.get("type"),
        "currency": r.get("currency") or cur,
        "balance_minor": minor,
        "balance": amt,
        "raw": _raw(r),
    }


def card(r: dict[str, Any]) -> dict[str, Any]:
    l_minor, l_cur, l_amt = _money(r.get("limit"))
    s_minor, s_cur, s_amt = _money(r.get("spending_power"))
    user = _obj(r.get("user"))
    return {
        "id": r.get("id"),
        "name": r.get("name"),
        "user_id": user.get("id"),
        "user_email": user.get("email"),
        "card_type": r.get("type"),
        "card_network": r.get("card_network"),
        "paused_state": r.get("paused_state"),
        "activation_state": r.get("activation_state"),
        "currency": r.get("currency") or l_cur or s_cur,
        "last_four_digits": r.get("last_four_digits"),
        "limit_minor": l_minor,
        "limit_amount": l_amt,
        "spending_power_minor": s_minor,
        "spending_power": s_amt,
        "reload_interval": r.get("reload_interval") if isinstance(r.get("reload_interval"), str) else None,
        "created_at": r.get("created_at"),
        "raw": _raw(r),
    }


def user(r: dict[str, Any]) -> dict[str, Any]:
    # user.teams carries ids only (ReferenceSchema[TeamSchema]); names come
    # from float_teams at query time.
    team_ids = [t.get("id") for t in (r.get("teams") or []) if isinstance(t, dict) and t.get("id")]
    return {
        "id": r.get("id"),
        "email": r.get("email"),
        "first_name": r.get("first_name"),
        "last_name": r.get("last_name"),
        "role": r.get("role"),
        "team_ids": team_ids,
        "created_at": r.get("created_at"),
        "raw": _raw(r),
    }


def team(r: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": r.get("id"),
        "name": r.get("name"),
        "member_count": len(r.get("members") or []),
        "manager_count": len(r.get("managers") or []),
        "raw": _raw(r),
    }


def vendor(r: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": r.get("id"),
        "name": r.get("name"),
        "currency": r.get("currency"),
        "external_id": r.get("external_id"),
        "raw": _raw(r),
    }
