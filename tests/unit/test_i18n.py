"""Unit tests for OpenInsure backend i18n infrastructure and LocaleMiddleware."""

from __future__ import annotations

import json
import re
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from openinsure.i18n import (
    DEFAULT_LOCALE,
    SUPPORTED_LOCALES,
    format_currency,
    format_date,
    get_locale,
    normalize_locale,
    parse_accept_language,
    reset_locale,
    set_locale,
    t,
)
from openinsure.middleware import attach_locale_context

LOCALES_DIR = Path(__file__).resolve().parents[2] / "src" / "openinsure" / "i18n" / "locales"


class TestLocaleParsing:
    """Tests for Accept-Language parsing and locale normalization."""

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            (None, "en"),
            ("", "en"),
            ("en", "en"),
            ("en-US", "en"),
            ("en_GB", "en"),
            ("ja", "ja"),
            ("ja-JP", "ja"),
            ("ja_JP", "ja"),
            ("zh", "zh-CN"),
            ("zh-CN", "zh-CN"),
            ("zh_CN", "zh-CN"),
            ("zh-Hans", "zh-CN"),
            ("zh-Hans-CN", "zh-CN"),
            ("fr-FR", "en"),
            ("de", "en"),
        ],
    )
    def test_normalize_locale(self, raw: str | None, expected: str) -> None:
        assert normalize_locale(raw) == expected

    @pytest.mark.parametrize(
        ("header", "expected"),
        [
            (None, "en"),
            ("", "en"),
            ("en-US,en;q=0.9", "en"),
            ("ja-JP,ja;q=0.9,en-US;q=0.8", "ja"),
            ("zh-CN,zh;q=0.9,en;q=0.8", "zh-CN"),
            ("fr-FR;q=0.9,ja;q=0.8,zh-CN;q=0.5", "ja"),
            ("en;q=0.5,zh-CN;q=0.9", "zh-CN"),
            ("de-DE,fr;q=0.8", "en"),
            ("*", "en"),
        ],
    )
    def test_parse_accept_language(self, header: str | None, expected: str) -> None:
        assert parse_accept_language(header) == expected


class TestLocaleContext:
    """Tests for ContextVar-backed request locale management."""

    def test_default_locale(self) -> None:
        assert get_locale() == DEFAULT_LOCALE

    def test_set_and_reset_locale(self) -> None:
        token = set_locale("ja")
        try:
            assert get_locale() == "ja"
        finally:
            reset_locale(token)
        assert get_locale() == DEFAULT_LOCALE


class TestTranslator:
    """Tests for backend translation catalog lookup and interpolation."""

    def test_translate_explicit_locale(self) -> None:
        assert t("errors.internal_error", locale="en") == "Internal server error"
        assert "サーバー" in t("errors.internal_error", locale="ja")
        assert "服务器" in t("errors.internal_error", locale="zh-CN")

    def test_translate_uses_context_locale(self) -> None:
        token = set_locale("zh-CN")
        try:
            assert "服务器" in t("errors.internal_error")
        finally:
            reset_locale(token)

    def test_translate_with_interpolation(self) -> None:
        en_msg = t("errors.not_found", locale="en", resource="Policy")
        ja_msg = t("errors.not_found", locale="ja", resource="Policy")
        zh_msg = t("errors.not_found", locale="zh-CN", resource="Policy")
        assert "Policy" in en_msg
        assert "Policy" in ja_msg
        assert "Policy" in zh_msg

    def test_missing_key_returns_key(self) -> None:
        assert t("nonexistent.section.key", locale="ja") == "nonexistent.section.key"

    def test_catalog_key_parity_and_placeholders(self) -> None:
        """All backend locale JSON catalogs must have identical keys and placeholders."""
        placeholder_re = re.compile(r"\{([a-zA-Z0-9_]+)\}")

        def flatten(obj: dict[str, object], prefix: str = "") -> dict[str, str]:
            out: dict[str, str] = {}
            for k, v in obj.items():
                full = f"{prefix}.{k}" if prefix else k
                if isinstance(v, dict):
                    out.update(flatten(v, full))
                else:
                    assert isinstance(v, str), f"Expected str at {full}"
                    out[full] = v
            return out

        catalogs: dict[str, dict[str, str]] = {}
        for loc in SUPPORTED_LOCALES:
            path = LOCALES_DIR / f"{loc}.json"
            assert path.exists(), f"Missing backend locale catalog: {path}"
            catalogs[loc] = flatten(json.loads(path.read_text(encoding="utf-8")))

        en_keys = set(catalogs["en"].keys())
        assert len(en_keys) > 0
        for loc in SUPPORTED_LOCALES:
            loc_keys = set(catalogs[loc].keys())
            assert loc_keys == en_keys, (
                f"Key mismatch for {loc}: missing={en_keys - loc_keys}, extra={loc_keys - en_keys}"
            )
            for key, value in catalogs[loc].items():
                assert value.strip() != "", f"Empty translation for {loc}:{key}"
                en_vars = set(placeholder_re.findall(catalogs["en"][key]))
                loc_vars = set(placeholder_re.findall(value))
                assert loc_vars == en_vars, f"Placeholder mismatch for {loc}:{key}: {loc_vars} != {en_vars}"


class TestFormatters:
    """Tests for currency and date formatters."""

    def test_format_currency_preserves_business_currency(self) -> None:
        # USD stays USD regardless of UI locale
        assert format_currency(Decimal("12500.50"), "USD", locale="en") == "$12,500.50"
        assert format_currency(Decimal("12500.50"), "USD", locale="ja") == "$12,500.50"
        assert format_currency(Decimal("12500.50"), "USD", locale="zh-CN") == "$12,500.50"
        # JPY has 0 decimal places
        assert format_currency(Decimal("150000"), "JPY", locale="ja") == "¥150,000"
        assert format_currency(Decimal("150000"), "JPY", locale="en") == "¥150,000"
        # CNY uses CN¥ or ¥ depending on locale clarity
        assert "1,234.50" in format_currency(Decimal("1234.50"), "CNY", locale="zh-CN")
        assert "EUR" in format_currency(Decimal("100"), "EUR", locale="en") or "€" in format_currency(
            Decimal("100"), "EUR", locale="en"
        )

    def test_format_date(self) -> None:
        d = date(2026, 12, 24)
        assert format_date(d, locale="en") == "Dec 24, 2026"
        assert format_date(d, locale="ja") == "2026年12月24日"
        assert format_date(d, locale="zh-CN") == "2026年12月24日"
        # ISO string and datetime also work
        assert format_date("2026-01-05", locale="en") == "Jan 05, 2026"
        assert format_date(datetime(2026, 1, 5, 10, 30, tzinfo=UTC), locale="ja") == "2026年01月05日"
        assert format_date("", locale="en") == "—"
        assert format_date(None, locale="zh-CN") == "—"


class TestLocaleMiddleware:
    """Tests for FastAPI LocaleMiddleware HTTP integration."""

    def _build_app(self) -> FastAPI:
        app = FastAPI()
        app.middleware("http")(attach_locale_context)

        @app.get("/echo-locale")
        async def echo_locale() -> dict[str, str]:
            return {"locale": get_locale(), "msg": t("errors.internal_error")}

        return app

    def test_accept_language_header(self) -> None:
        client = TestClient(self._build_app())

        r_en = client.get("/echo-locale", headers={"Accept-Language": "en-US"})
        assert r_en.status_code == 200
        assert r_en.headers["content-language"] == "en"
        assert r_en.json()["locale"] == "en"

        r_ja = client.get("/echo-locale", headers={"Accept-Language": "ja-JP,ja;q=0.9"})
        assert r_ja.status_code == 200
        assert r_ja.headers["content-language"] == "ja"
        assert r_ja.json()["locale"] == "ja"

        r_zh = client.get("/echo-locale", headers={"Accept-Language": "zh-CN,zh;q=0.9"})
        assert r_zh.status_code == 200
        assert r_zh.headers["content-language"] == "zh-CN"
        assert r_zh.json()["locale"] == "zh-CN"

    def test_query_param_overrides_header(self) -> None:
        client = TestClient(self._build_app())
        resp = client.get("/echo-locale?lang=ja", headers={"Accept-Language": "en-US"})
        assert resp.status_code == 200
        assert resp.headers["content-language"] == "ja"
        assert resp.json()["locale"] == "ja"

    def test_context_reset_after_request(self) -> None:
        client = TestClient(self._build_app())
        client.get("/echo-locale", headers={"Accept-Language": "zh-CN"})
        assert get_locale() == DEFAULT_LOCALE


class TestPhase3And4Integration:
    """Tests for API errors, DocumentGenerator, AI prompts, DecisionRecord, and Knowledge YAML i18n."""

    def test_make_error_localizes_message_and_keeps_code(self) -> None:
        from openinsure.api.errors import make_error

        token = set_locale("ja")
        try:
            err = make_error("Internal server error", code="INTERNAL_ERROR")
            assert err["code"] == "INTERNAL_ERROR"
            assert "サーバー" in err["error"]

            ck = make_error("Fallback", code="VALIDATION_ERROR", reason="CK_policies_premium")
            assert ck["code"] == "VALIDATION_ERROR"
            assert "保険料" in ck["error"]
        finally:
            reset_locale(token)

        err_zh = make_error("Internal server error", code="INTERNAL_ERROR", locale="zh-CN")
        assert err_zh["code"] == "INTERNAL_ERROR"
        assert "服务器" in err_zh["error"]

    def test_document_generator_multilingual_and_currency(self) -> None:
        from openinsure.services.document_generator import DocumentGenerator

        gen = DocumentGenerator()
        policy = {
            "policy_number": "POL-2026-001",
            "insured_name": "Acme Corp",
            "effective_date": "2026-01-01",
            "expiration_date": "2027-01-01",
            "premium": 150000,
            "currency": "JPY",
            "lob": "cyber",
            "coverages": [{"coverage_code": "BREACH", "coverage_name": "Breach Response", "limit": 1000000}],
        }
        submission = {"line_of_business": "cyber", "currency": "JPY"}

        for doc_type in ("declaration", "certificate", "schedule"):
            doc_en = gen.generate(policy, submission, doc_type, locale="en")
            doc_ja = gen.generate(policy, submission, doc_type, locale="ja")
            doc_zh = gen.generate(policy, submission, doc_type, locale="zh-CN")

            assert doc_en["locale"] == "en"
            assert doc_ja["locale"] == "ja"
            assert doc_zh["locale"] == "zh-CN"
            assert doc_ja["title"] != doc_en["title"]
            assert doc_zh["title"] != doc_en["title"]

        decl_zh = gen.generate(policy, submission, "declaration", locale="zh-CN")
        assert "¥150,000" in decl_zh["summary"]

    def test_ai_prompt_language_directive_and_decision_record_locale(self) -> None:
        from openinsure.agents.base import DecisionRecord
        from openinsure.agents.prompts import build_language_directive

        assert build_language_directive("en") == ""
        ja_dir = build_language_directive("ja")
        zh_dir = build_language_directive("zh-CN")
        assert "Japanese" in ja_dir
        assert "strictly in English" in ja_dir
        assert "Simplified Chinese" in zh_dir
        assert "strictly in English" in zh_dir

        token = set_locale("ja")
        try:
            rec = DecisionRecord(
                agent_id="underwriting",
                agent_version="1.0.0",
                model_used="gpt-5.2",
                model_version="2026",
                decision_type="quote",
            )
            assert rec.locale == "ja"
        finally:
            reset_locale(token)

    def test_knowledge_yaml_and_seed_data_localization(self) -> None:
        import yaml

        from openinsure.i18n import localize_entity
        from openinsure.infrastructure.seed_data import SAMPLE_PRODUCTS

        kb_root = Path(__file__).resolve().parents[2] / "knowledge"
        prod_yaml = yaml.safe_load((kb_root / "products" / "cyber_liability_smb.yaml").read_text(encoding="utf-8"))
        product = prod_yaml["product"]

        prod_ja = localize_entity(product, locale="ja")
        prod_zh = localize_entity(product, locale="zh-CN")
        assert "サイバー" in prod_ja["name"]
        assert "网络" in prod_zh["name"]
        assert "ファーストパーティ" in prod_ja["coverages"][0]["name"]
        assert "第一方" in prod_zh["coverages"][0]["name"]

        # Seed products localize cleanly too
        for item in SAMPLE_PRODUCTS:
            assert localize_entity(item, locale="ja")["name"] != item["name"]
            assert localize_entity(item, locale="zh-CN")["name"] != item["name"]

    def test_http_exception_localization_static_and_parameterized(self) -> None:
        from fastapi import HTTPException
        from fastapi.responses import JSONResponse
        from starlette.exceptions import HTTPException as StarletteHTTPException

        from openinsure.i18n import localize_http_detail

        # English stays verbatim
        assert localize_http_detail("Submission must be quoted before binding", locale="en") == (
            "Submission must be quoted before binding"
        )
        # Static detail in ja and zh-CN
        assert "見積作成" in localize_http_detail("Submission must be quoted before binding", locale="ja")
        assert "报价" in localize_http_detail("Submission must be quoted before binding", locale="zh-CN")

        # Parameterized resource + ID
        assert "保険金請求 CLM-001" in localize_http_detail("Claim CLM-001 not found", locale="ja")
        assert "赔案 CLM-001" in localize_http_detail("Claim CLM-001 not found", locale="zh-CN")
        assert "保单" in localize_http_detail("Policy not found", locale="zh-CN")

        # Parameterized LOB & action patterns
        assert "cyber" in localize_http_detail("No guidelines found for LOB: cyber", locale="ja")
        assert "核保指引" in localize_http_detail("No guidelines found for LOB: cyber", locale="zh-CN")
        assert "POL-9" in localize_http_detail("Policy POL-9 not found at 2026-01-01", locale="zh-CN")
        assert "PRD-1" in localize_http_detail("Product PRD-1 not found after publish", locale="ja")

        # Non-string details pass through untouched
        assert localize_http_detail({"code": "X"}, locale="zh-CN") == {"code": "X"}

        # End-to-end FastAPI HTTPException handler with Accept-Language
        app = FastAPI()
        app.middleware("http")(attach_locale_context)

        @app.exception_handler(StarletteHTTPException)
        async def _handler(_req: object, exc: StarletteHTTPException) -> JSONResponse:
            return JSONResponse(
                status_code=exc.status_code,
                content={"detail": localize_http_detail(exc.detail)},
                headers={"Content-Language": get_locale()},
            )

        @app.get("/missing-claim/{claim_id}")
        async def missing_claim(claim_id: str) -> dict[str, str]:
            raise HTTPException(status_code=404, detail=f"Claim {claim_id} not found")

        client = TestClient(app)
        r_en = client.get("/missing-claim/CLM-42", headers={"Accept-Language": "en"})
        assert r_en.status_code == 404
        assert r_en.json()["detail"] == "Claim CLM-42 not found"

        r_ja = client.get("/missing-claim/CLM-42", headers={"Accept-Language": "ja"})
        assert r_ja.status_code == 404
        assert r_ja.headers["content-language"] == "ja"
        assert "保険金請求 CLM-42" in r_ja.json()["detail"]

        r_zh = client.get("/missing-claim/CLM-42", headers={"Accept-Language": "zh-CN"})
        assert r_zh.status_code == 404
        assert r_zh.headers["content-language"] == "zh-CN"
        assert "赔案 CLM-42" in r_zh.json()["detail"]
