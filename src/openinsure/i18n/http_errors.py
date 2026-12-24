"""Centralized HTTPException detail localization for OpenInsure FastAPI routers."""

from __future__ import annotations

import re
from typing import Any

from openinsure.i18n.context import DEFAULT_LOCALE, get_locale, normalize_locale
from openinsure.i18n.translator import t

# Exact English detail string -> backend catalog key under ``http_errors.*``
_EXACT_DETAIL_KEYS: dict[str, str] = {
    "Not found": "not_found_generic",
    "Internal server error": "internal_server_error",
    "Document storage not configured": "document_storage_not_configured",
    "blob_name cannot be empty": "blob_name_empty",
    "Path traversal not allowed: blob_name must not contain '..'": "blob_path_traversal",
    "Absolute paths not allowed in blob_name": "blob_absolute_path",
    "Backslashes not allowed in blob_name": "blob_backslashes",
    "blob_name contains invalid characters": "blob_invalid_chars",
    "Empty file": "empty_file",
    "File too large (max 50 MB)": "file_too_large",
    "Cannot record payment on a cancelled account": "billing_payment_cancelled",
    "Account is already paid in full": "billing_already_paid",
    "Cannot generate invoices on a cancelled account": "billing_invoice_cancelled",
    "Cannot update a closed claim; reopen it first": "claim_update_closed",
    "Cannot set reserves on a closed claim": "claim_reserve_closed",
    "Cannot record payments on a closed claim": "claim_payment_closed",
    "Claim is already closed": "claim_already_closed",
    "Only closed claims can be reopened": "claim_only_closed_reopen",
    "This claim does not require regulatory notification": "claim_no_regulatory_notification",
    "Notification has already been recorded for this claim": "claim_notification_already_recorded",
    "Cannot update a deleted document": "document_update_deleted",
    "Document already deleted": "document_already_deleted",
    "Cannot update a cancelled policy": "policy_update_cancelled",
    "Endorsements require an active policy": "policy_endorse_active_only",
    "Only active or expired policies can be renewed": "policy_renew_eligible_only",
    "Cannot update a retired product": "product_update_retired",
    "Product is already active": "product_already_active",
    "Cannot publish a retired product": "product_publish_retired",
    "Rating is only available for active products": "product_rate_active_only",
    "Historical rating requires an active or retired product": "product_historical_rate_status",
    "Cannot update a submission that is bound or declined": "submission_update_terminal",
    "Submission is not in a triageable state": "submission_not_triageable",
    "Submission must be triaged before quoting": "submission_triage_before_quote",
    "Submission must be quoted before binding": "submission_quote_before_bind",
    "Only submissions in underwriting can be referred": "submission_refer_underwriting_only",
    "Cannot add subjectivities to a terminal submission": "submission_subjectivity_terminal",
}

_RESOURCE_LABELS: dict[str, dict[str, str]] = {
    "ja": {
        "Billing account": "請求アカウント",
        "Claim": "保険金請求",
        "Decision": "AI判断記録",
        "Document record": "ドキュメントレコード",
        "Escalation": "エスカレーション",
        "MGA": "MGA",
        "Party": "関係者",
        "Policy": "保険証券",
        "Product": "商品",
        "Submission": "引受申込",
        "Treaty": "再保険特約",
        "Work item": "作業アイテム",
        "Workflow execution": "ワークフロー実行",
    },
    "zh-CN": {
        "Billing account": "账单账户",
        "Claim": "赔案",
        "Decision": "AI 决策记录",
        "Document record": "文档记录",
        "Escalation": "升级审批项",
        "MGA": "MGA",
        "Party": "相关方",
        "Policy": "保单",
        "Product": "产品",
        "Submission": "投保申请",
        "Treaty": "再保合约",
        "Work item": "工作项",
        "Workflow execution": "工作流执行记录",
    },
}

_ACTION_LABELS: dict[str, dict[str, str]] = {
    "ja": {
        "update": "更新",
        "publish": "公開",
        "version bump": "バージョン更新",
    },
    "zh-CN": {
        "update": "更新",
        "publish": "发布",
        "version bump": "版本升级",
    },
}

# Ordered compiled regex patterns for parameterized HTTPException details
_PATTERN_DETAIL_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"^Policy (?P<id>.+) not found at (?P<as_of>.+)$"), "policy_not_found_at"),
    (re.compile(r"^Product (?P<id>.+) not found after (?P<action>.+)$"), "product_not_found_after"),
    (re.compile(r"^No claims data for LOB '(?P<lob>.+)'$"), "no_claims_data_lob"),
    (re.compile(r"^No triangle data for LOB '(?P<lob>.+)'$"), "no_triangle_data_lob"),
    (re.compile(r"^No guidelines found for LOB: (?P<lob>.+)$"), "no_guidelines_lob"),
    (re.compile(r"^No rating factors found for LOB: (?P<lob>.+)$"), "no_rating_factors_lob"),
    (re.compile(r"^No coverage options found for LOB: (?P<lob>.+)$"), "no_coverage_options_lob"),
    (re.compile(r"^No precedents for claim type: (?P<claim_type>.+)$"), "no_precedents_claim_type"),
    (re.compile(r"^No rules for framework: (?P<framework>.+)$"), "no_rules_framework"),
    (re.compile(r"^No profile for industry: (?P<industry>.+)$"), "no_profile_industry"),
    (re.compile(r"^No rules for territory: (?P<territory>.+)$"), "no_rules_territory"),
    (re.compile(r"^Document not found: (?P<reason>.+)$"), "document_not_found_detail"),
    (re.compile(r"^Could not extract applicant from ACORD XML: (?P<reason>.+)$"), "acord_extract_failed"),
    (
        re.compile(
            r"^(?P<resource>Billing account|Claim|Decision|Document record|Escalation|MGA|"
            r"Party|Policy|Product|Submission|Treaty|Work item|Workflow execution) (?P<id>\S+) not found$"
        ),
        "resource_id_not_found",
    ),
    (
        re.compile(
            r"^(?P<resource>Billing account|Claim|Decision|Document record|Escalation|MGA|"
            r"Party|Policy|Product|Submission|Treaty|Work item|Workflow execution) not found$"
        ),
        "resource_not_found",
    ),
)


def localize_http_detail(detail: Any, *, locale: str | None = None) -> Any:
    """Localize a FastAPI ``HTTPException.detail`` value for the active or requested locale.

    Non-string details and English requests are returned unchanged for full
    backward compatibility.
    """
    if not isinstance(detail, str):
        return detail
    active_locale = normalize_locale(locale) if locale is not None else get_locale()
    if active_locale == DEFAULT_LOCALE:
        return detail

    exact_key = _EXACT_DETAIL_KEYS.get(detail)
    if exact_key is not None:
        return t(f"http_errors.{exact_key}", locale=active_locale)

    for pattern, key in _PATTERN_DETAIL_RULES:
        match = pattern.match(detail)
        if match is not None:
            params = match.groupdict()
            if "resource" in params:
                params["resource"] = _RESOURCE_LABELS.get(active_locale, {}).get(params["resource"], params["resource"])
            if "action" in params:
                params["action"] = _ACTION_LABELS.get(active_locale, {}).get(params["action"], params["action"])
            return t(f"http_errors.{key}", locale=active_locale, **params)

    return detail
