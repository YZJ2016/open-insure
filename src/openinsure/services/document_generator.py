"""Document generation service for OpenInsure.

Produces structured JSON document content (declarations pages, certificates of
insurance, coverage schedules) from policy and submission data in the active
request locale (``en``, ``ja``, or ``zh-CN``).  The frontend renders the result
as styled HTML / PDF-ready output.

Addresses #78: Policy Document Generation & AI-Native Document Agent.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import structlog

from openinsure.i18n import format_currency, format_date, get_locale, normalize_locale, t

logger = structlog.get_logger()


class DocumentGenerator:
    """Generates localized insurance document content from policy + submission data."""

    def generate(
        self,
        policy: dict[str, Any],
        submission: dict[str, Any],
        doc_type: str,
        *,
        locale: str | None = None,
    ) -> dict[str, Any]:
        """Dispatch to the correct generator based on ``doc_type``."""
        active_locale = normalize_locale(locale) if locale is not None else get_locale()
        generators = {
            "declaration": self._generate_declaration,
            "certificate": self._generate_certificate,
            "schedule": self._generate_schedule,
        }
        generator = generators.get(doc_type)
        if generator is None:
            raise ValueError(f"Unsupported document type: {doc_type}")
        return generator(policy, submission, active_locale)

    # ------------------------------------------------------------------
    # Declarations page
    # ------------------------------------------------------------------

    def _generate_declaration(
        self,
        policy: dict[str, Any],
        submission: dict[str, Any],
        locale: str,
    ) -> dict[str, Any]:
        insured = policy.get("policyholder_name") or policy.get(
            "insured_name", t("documents.unknown_insured", locale=locale)
        )
        policy_number = policy.get("policy_number", "N/A")
        effective = policy.get("effective_date", "")
        expiration = policy.get("expiration_date", "")
        effective_fmt = format_date(effective, locale=locale) if effective else ""
        expiration_fmt = format_date(expiration, locale=locale) if expiration else ""
        premium = policy.get("premium") or policy.get("total_premium", 0)
        currency = policy.get("currency") or submission.get("currency", "USD")
        premium_fmt = format_currency(premium, currency, locale=locale)
        coverages = policy.get("coverages", [])
        endorsements = policy.get("endorsements", [])
        lob = policy.get("lob", submission.get("line_of_business", "cyber"))
        lob_label = lob.replace("_", " ").title()

        coverage_rows = []
        for cov in coverages:
            coverage_rows.append(
                {
                    "coverage_code": cov.get("coverage_code", ""),
                    "coverage_name": cov.get("coverage_name", ""),
                    "limit": cov.get("limit", 0),
                    "deductible": cov.get("deductible", 0),
                    "premium": cov.get("premium", 0),
                }
            )

        sections = [
            {
                "heading": t("documents.declaration.heading_named_insured", locale=locale),
                "content": t(
                    "documents.declaration.content_named_insured",
                    locale=locale,
                    insured=insured,
                ),
                "data": {"insured_name": insured},
            },
            {
                "heading": t("documents.declaration.heading_policy_period", locale=locale),
                "content": t(
                    "documents.declaration.content_policy_period",
                    locale=locale,
                    effective=effective_fmt or effective,
                    expiration=expiration_fmt or expiration,
                ),
                "data": {"effective_date": effective, "expiration_date": expiration},
            },
            {
                "heading": t("documents.declaration.heading_coverage_summary", locale=locale),
                "content": t(
                    "documents.declaration.content_coverage_summary",
                    locale=locale,
                    lob=lob_label,
                ),
                "data": {"coverages": coverage_rows},
            },
            {
                "heading": t("documents.declaration.heading_premium", locale=locale),
                "content": t(
                    "documents.declaration.content_premium",
                    locale=locale,
                    premium=premium_fmt,
                ),
                "data": {
                    "total_premium": premium,
                    "currency": currency,
                    "premium_breakdown": coverage_rows,
                },
            },
        ]

        if endorsements:
            sections.append(
                {
                    "heading": t("documents.declaration.heading_endorsements", locale=locale),
                    "content": t("documents.declaration.content_endorsements", locale=locale),
                    "data": {"endorsements": endorsements},
                }
            )

        return {
            "title": t("documents.declaration.title", locale=locale, policy_number=policy_number),
            "document_type": "declaration",
            "locale": locale,
            "policy_number": policy_number,
            "sections": sections,
            "effective_date": effective,
            "summary": t(
                "documents.declaration.summary",
                locale=locale,
                lob=lob_label,
                policy_number=policy_number,
                insured=insured,
                effective=effective_fmt or effective,
                expiration=expiration_fmt or expiration,
                premium=premium_fmt,
            ),
            "generated_at": datetime.now(UTC).isoformat(),
        }

    # ------------------------------------------------------------------
    # Certificate of Insurance
    # ------------------------------------------------------------------

    def _generate_certificate(
        self,
        policy: dict[str, Any],
        submission: dict[str, Any],
        locale: str,
    ) -> dict[str, Any]:
        insured = policy.get("policyholder_name") or policy.get(
            "insured_name", t("documents.unknown_insured", locale=locale)
        )
        policy_number = policy.get("policy_number", "N/A")
        effective = policy.get("effective_date", "")
        expiration = policy.get("expiration_date", "")
        effective_fmt = format_date(effective, locale=locale) if effective else ""
        expiration_fmt = format_date(expiration, locale=locale) if expiration else ""
        lob = policy.get("lob", submission.get("line_of_business", "cyber"))
        lob_label = lob.replace("_", " ")
        coverages = policy.get("coverages", [])

        coverage_summary = []
        for cov in coverages:
            coverage_summary.append(
                {
                    "type": cov.get("coverage_name", ""),
                    "limit": cov.get("limit", 0),
                    "deductible": cov.get("deductible", 0),
                }
            )

        sections = [
            {
                "heading": t("documents.certificate.heading_holder", locale=locale),
                "content": t("documents.certificate.content_holder", locale=locale),
                "data": {"certificate_holder": t("documents.as_requested", locale=locale)},
            },
            {
                "heading": t("documents.certificate.heading_insured", locale=locale),
                "content": t(
                    "documents.certificate.content_insured",
                    locale=locale,
                    insured=insured,
                ),
                "data": {"insured_name": insured},
            },
            {
                "heading": t("documents.certificate.heading_coverages", locale=locale),
                "content": t(
                    "documents.certificate.content_coverages",
                    locale=locale,
                    lob=lob_label,
                ),
                "data": {
                    "policy_number": policy_number,
                    "effective_date": effective,
                    "expiration_date": expiration,
                    "coverages": coverage_summary,
                },
            },
            {
                "heading": t("documents.certificate.heading_cancellation", locale=locale),
                "content": t("documents.certificate.content_cancellation", locale=locale),
                "data": {},
            },
        ]

        return {
            "title": t("documents.certificate.title", locale=locale, policy_number=policy_number),
            "document_type": "certificate",
            "locale": locale,
            "policy_number": policy_number,
            "sections": sections,
            "effective_date": effective,
            "summary": t(
                "documents.certificate.summary",
                locale=locale,
                insured=insured,
                policy_number=policy_number,
                lob=lob_label,
                effective=effective_fmt or effective,
                expiration=expiration_fmt or expiration,
            ),
            "generated_at": datetime.now(UTC).isoformat(),
        }

    # ------------------------------------------------------------------
    # Coverage Schedule
    # ------------------------------------------------------------------

    def _generate_schedule(
        self,
        policy: dict[str, Any],
        submission: dict[str, Any],
        locale: str,
    ) -> dict[str, Any]:
        insured = policy.get("policyholder_name") or policy.get(
            "insured_name", t("documents.unknown_insured", locale=locale)
        )
        policy_number = policy.get("policy_number", "N/A")
        effective = policy.get("effective_date", "")
        lob = policy.get("lob", submission.get("line_of_business", "cyber"))
        lob_label = lob.replace("_", " ").title()
        currency = policy.get("currency") or submission.get("currency", "USD")
        coverages = policy.get("coverages", [])

        total_limit = sum(c.get("limit", 0) for c in coverages)
        total_premium = sum(c.get("premium", 0) for c in coverages)
        total_limit_fmt = format_currency(total_limit, currency, locale=locale)

        schedule_rows = []
        for cov in coverages:
            schedule_rows.append(
                {
                    "coverage_code": cov.get("coverage_code", ""),
                    "coverage_name": cov.get("coverage_name", ""),
                    "limit": cov.get("limit", 0),
                    "sublimit": cov.get("sublimit"),
                    "deductible": cov.get("deductible", 0),
                    "premium": cov.get("premium", 0),
                    "waiting_period": cov.get("waiting_period"),
                    "retroactive_date": cov.get("retroactive_date"),
                }
            )

        sections = [
            {
                "heading": t("documents.schedule.heading_coverages", locale=locale),
                "content": t(
                    "documents.schedule.content_coverages",
                    locale=locale,
                    lob=lob_label,
                    policy_number=policy_number,
                    insured=insured,
                ),
                "data": {"coverages": schedule_rows},
            },
            {
                "heading": t("documents.schedule.heading_aggregate_limits", locale=locale),
                "content": t(
                    "documents.schedule.content_aggregate_limits",
                    locale=locale,
                    total_limit=total_limit_fmt,
                ),
                "data": {
                    "total_aggregate_limit": total_limit,
                    "total_premium": total_premium,
                    "currency": currency,
                },
            },
            {
                "heading": t("documents.schedule.heading_territory", locale=locale),
                "content": t("documents.schedule.content_territory", locale=locale),
                "data": {"territory": "Worldwide", "jurisdiction": "US/Canada"},
            },
        ]

        return {
            "title": t("documents.schedule.title", locale=locale, policy_number=policy_number),
            "document_type": "schedule",
            "locale": locale,
            "policy_number": policy_number,
            "sections": sections,
            "effective_date": effective,
            "summary": t(
                "documents.schedule.summary",
                locale=locale,
                policy_number=policy_number,
                insured=insured,
                count=len(coverages),
                total_limit=total_limit_fmt,
            ),
            "generated_at": datetime.now(UTC).isoformat(),
        }
