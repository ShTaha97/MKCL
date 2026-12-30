"""P4-T01: public verification (D-013; spec §4.3). Written first.

GET /api/v1/verify/<token>/            -> {number, type, project, customer,
    approved_on, download_url, photos} | 404 verify_not_found | 429 verify_throttled
GET /api/v1/verify/<token>/download/   -> the approved stamped PDF, never cached
GET /mkcl-lab/v.php?n=<token>[&dl=1]   -> the old address: an Arabic page or the PDF

No sign-in. Never a mobile, an ID number or a customer code. 120 wrong codes per
IP per clock hour, then every request from that IP gets 429 until the hour ends.
"""

import base64
import hashlib
import re
from datetime import timedelta
from typing import Any

import pytest
from django.core.cache import cache
from django.core.files.storage import default_storage
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.barcode import services as barcode
from apps.barcode.models import Report, ReportType
from apps.barcode.tests.conftest import fresh, make_report, pdf_upload
from apps.barcode.tests.pdfs import make_pdf
from apps.core import files
from apps.core.models import FileKind
from apps.master.models import Customer, Project
from apps.verify.models import VerifyPhoto

pytestmark = pytest.mark.django_db

API = "/api/v1/verify/"
PAGE = "/mkcl-lab/v.php"
UNKNOWN = "0123456789abcdef0123"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


@pytest.fixture(autouse=True)
def _fresh_counters() -> None:
    cache.clear()


@pytest.fixture
def chain(
    engineer: User, manager: User, report_type: ReportType, project: Project
) -> Report:
    return make_report(
        engineer, report_type, project, responsible=engineer, approver=manager
    )


def approve(report: Report, engineer: User, manager: User, final: User) -> Report:
    barcode.upload_file(engineer, report, pdf_upload(engineer, make_pdf(1)))
    barcode.send(manager, report)
    return barcode.final_approve(final, report)


@pytest.fixture
def approved(chain: Report, engineer: User, manager: User, final: User) -> Report:
    return approve(chain, engineer, manager, final)


def stamped_bytes(report: Report) -> bytes:
    version = fresh(report).served_version
    assert version is not None and version.stamped is not None
    with default_storage.open(version.stamped.storage_key, "rb") as handle:
        data: bytes = handle.read()
    return data


def anonymous(ip: str = "203.0.113.5") -> APIClient:
    client = APIClient(REMOTE_ADDR=ip)
    return client


def photo(alt: str = "", *, active: bool = True, position: int = 0) -> VerifyPhoto:
    stored = files.store_bytes(PNG, name="lab.png", kind=FileKind.IMAGE)
    created: VerifyPhoto = VerifyPhoto.objects.create(
        file=stored, alt=alt, is_active=active, position=position
    )
    return created


# The API ------------------------------------------------------------------------


def test_an_approved_report_shows_only_public_fields(
    approved: Report, customer: Customer, project: Project
) -> None:
    response = anonymous().get(f"{API}{approved.token}/")

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {
        "number",
        "type",
        "project",
        "customer",
        "approved_on",
        "is_trial",
        "download_url",
        # Further public rows; a barcode report has none (D-143 #1).
        "details",
        "photos",
    }
    assert body["is_trial"] is False
    assert body["number"] == "MGFD-17956"
    assert body["type"] == "تقرير تربة"
    assert body["project"] == project.name
    assert body["customer"] == customer.name
    assert body["approved_on"] == timezone.localdate().isoformat()
    assert body["download_url"] == f"/api/v1/verify/{approved.token}/download/"
    raw = response.content.decode()
    assert customer.mobile not in raw
    assert customer.code not in raw
    assert "id_" not in raw


@pytest.mark.parametrize("token", [UNKNOWN, "not-a-token", "ABCDEF0123456789ABCD"])
def test_unknown_codes_are_not_found(token: str) -> None:
    response = anonymous().get(f"{API}{token}/")

    assert response.status_code == 404
    assert response.json()["code"] == "verify_not_found"


def test_reports_not_yet_approved_or_deleted_are_not_found(
    approved: Report, full: User
) -> None:
    assert approved.project is not None
    other = make_report(full, approved.type, approved.project, number="MGFD-17957")
    assert anonymous().get(f"{API}{other.token}/").status_code == 404

    barcode.delete_report(full, approved)
    assert anonymous().get(f"{API}{approved.token}/").status_code == 404


def test_a_waiting_new_version_keeps_the_last_approved_copy(
    approved: Report, engineer: User
) -> None:
    before = stamped_bytes(approved)
    barcode.reupload_file(engineer, approved, pdf_upload(engineer, make_pdf(3)))

    response = anonymous().get(f"{API}{approved.token}/download/")

    assert response.status_code == 200
    assert response.getvalue() == before


def test_the_download_is_the_stamped_pdf_and_never_cached(approved: Report) -> None:
    response = anonymous().get(f"{API}{approved.token}/download/")

    assert response.status_code == 200
    assert response["Content-Type"] == "application/pdf"
    assert "no-store" in response["Cache-Control"]
    assert response["Content-Disposition"].startswith("inline;")
    data = response.getvalue()
    assert data == stamped_bytes(approved)


def test_the_download_of_an_unknown_code_is_not_found() -> None:
    response = anonymous().get(f"{API}{UNKNOWN}/download/")

    assert response.status_code == 404
    assert response.json()["code"] == "verify_not_found"


def test_only_active_photos_are_listed_in_order(approved: Report) -> None:
    second = photo("الثانية", position=2)
    first = photo("الأولى", position=1)
    photo("مخفية", active=False, position=0)

    body = anonymous().get(f"{API}{approved.token}/").json()

    assert [p["id"] for p in body["photos"]] == [first.pk, second.pk]
    assert body["photos"][0] == {
        "id": first.pk,
        "alt": "الأولى",
        "url": f"/api/v1/verify/photos/{first.pk}/image/",
    }


# The throttle: 120 wrong codes per IP per clock hour ----------------------------------


def test_the_121st_request_after_120_wrong_codes_is_refused(approved: Report) -> None:
    client = anonymous()
    for _attempt in range(120):
        assert client.get(f"{API}{UNKNOWN}/").status_code == 404

    refused = client.get(f"{API}{UNKNOWN}/")

    assert refused.status_code == 429
    assert refused.json()["code"] == "verify_throttled"
    assert 0 < int(refused["Retry-After"]) <= 3600
    # Even a right code waits for the next hour, as in the old system.
    assert client.get(f"{API}{approved.token}/").status_code == 429
    assert client.get(f"{API}{approved.token}/download/").status_code == 429
    # Other addresses are not affected.
    assert anonymous("198.51.100.9").get(f"{API}{approved.token}/").status_code == 200


def test_right_codes_are_never_counted(approved: Report) -> None:
    client = anonymous()
    for _attempt in range(125):
        assert client.get(f"{API}{approved.token}/").status_code == 200


def test_the_count_starts_again_with_the_next_clock_hour(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = anonymous()
    for _attempt in range(120):
        client.get(f"{API}{UNKNOWN}/")
    assert client.get(f"{API}{UNKNOWN}/").status_code == 429

    later = timezone.now() + timedelta(hours=1)
    monkeypatch.setattr(timezone, "now", lambda: later)

    assert client.get(f"{API}{UNKNOWN}/").status_code == 404


# The old address, rendered on the server ---------------------------------------


def css_of(html: str) -> str:
    match = re.search(r"<style>(.*?)</style>", html, re.S)
    assert match is not None
    return match.group(1)


def test_the_old_address_shows_the_green_box_and_the_fields(
    approved: Report, customer: Customer
) -> None:
    response = anonymous().get(PAGE, {"n": approved.token})

    assert response.status_code == 200
    assert response["Content-Type"] == "text/html; charset=utf-8"
    html = response.content.decode()
    assert '<html lang="ar" dir="rtl">' in html
    assert "✓ تقرير صادر ومعتمد من شركة مجاز الخليج المحدودة" in html
    for label in ("رقم التقرير", "نوع التقرير", "المشروع", "العميل", "تاريخ الاعتماد"):
        assert label in html
    assert "MGFD-17956" in html
    assert customer.name in html
    assert customer.mobile not in html
    assert f'href="?n={approved.token}&amp;dl=1"' in html
    assert "عرض التقرير المعتمد" in html
    assert "<script" not in html


def test_the_page_has_strict_security_headers(approved: Report) -> None:
    response = anonymous().get(PAGE, {"n": approved.token})

    css = css_of(response.content.decode())
    digest = base64.b64encode(hashlib.sha256(css.encode()).digest()).decode()
    csp = response["Content-Security-Policy"]
    assert "default-src 'none'" in csp
    assert f"style-src 'sha256-{digest}'" in csp
    assert "img-src 'self'" in csp
    assert "frame-ancestors 'none'" in csp
    assert "script-src" not in csp
    assert response["Cache-Control"] == "no-store"
    assert response["Referrer-Policy"] == "no-referrer"
    assert response["X-Robots-Tag"] == "noindex, nofollow"
    assert response["X-Frame-Options"] == "DENY"
    assert response["X-Content-Type-Options"] == "nosniff"


def test_an_unknown_code_shows_the_red_box_and_is_counted() -> None:
    client = anonymous()
    response = client.get(PAGE, {"n": UNKNOWN})

    assert response.status_code == 404
    html = response.content.decode()
    assert "لم نجد تقريرًا معتمدًا بهذا الرمز." in html
    assert "عرض التقرير المعتمد" not in html
    for _attempt in range(119):
        client.get(PAGE, {"n": UNKNOWN})
    throttled = client.get(PAGE, {"n": UNKNOWN})
    assert throttled.status_code == 429
    assert "محاولات كثيرة من هذا الجهاز. حاول بعد ساعة." in throttled.content.decode()
    assert throttled["Retry-After"]


def test_an_empty_code_is_not_counted() -> None:
    client = anonymous()
    for _attempt in range(125):
        assert client.get(PAGE).status_code == 404
    assert client.get(PAGE, {"n": UNKNOWN}).status_code == 404


def test_the_page_and_the_api_share_one_count(approved: Report) -> None:
    client = anonymous()
    for _attempt in range(60):
        client.get(PAGE, {"n": UNKNOWN})
        client.get(f"{API}{UNKNOWN}/")

    assert client.get(PAGE, {"n": approved.token}).status_code == 429


def test_dl_streams_the_approved_copy_without_csp(approved: Report) -> None:
    response = anonymous().get(PAGE, {"n": approved.token, "dl": "1"})

    assert response.status_code == 200
    assert response["Content-Type"] == "application/pdf"
    assert response["Cache-Control"] == "no-store"
    assert "Content-Security-Policy" not in response
    data = response.getvalue()
    assert data == stamped_bytes(approved)


def test_dl_with_an_unknown_code_shows_the_red_box() -> None:
    response = anonymous().get(PAGE, {"n": UNKNOWN, "dl": "1"})

    assert response.status_code == 404
    assert "لم نجد تقريرًا معتمدًا بهذا الرمز." in response.content.decode()


def test_no_photos_means_no_slideshow(approved: Report) -> None:
    html = anonymous().get(PAGE, {"n": approved.token}).content.decode()

    assert 'class="slides"' not in html


def test_active_photos_make_a_css_slideshow(approved: Report) -> None:
    first = photo("مبنى الشركة", position=1)
    photo("", position=2)
    hidden = photo("مخفية", active=False, position=3)

    html = anonymous().get(PAGE, {"n": approved.token}).content.decode()

    assert html.count("<img ") == 2
    assert f'src="/api/v1/verify/photos/{first.pk}/image/"' in html
    assert 'alt="مبنى الشركة"' in html
    assert 'alt="صورة من مختبر شركة مجاز الخليج"' in html
    assert f"/photos/{hidden.pk}/" not in html
    css = css_of(html)
    assert "@keyframes" in css
    assert "prefers-reduced-motion" in css


def test_the_contact_line_is_a_setting(approved: Report, settings: Any) -> None:
    html = anonymous().get(PAGE, {"n": approved.token}).content.decode()
    assert "للاستفسار" not in html

    settings.MKCL_VERIFY_CONTACT = "920000000"
    html = anonymous().get(PAGE, {"n": approved.token}).content.decode()
    assert "للاستفسار" in html
    assert "920000000" in html


def test_only_get_and_head_are_answered() -> None:
    assert anonymous().post(PAGE, {"n": UNKNOWN}).status_code == 405
