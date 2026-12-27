"""P1-T06: chunked upload (spec §5.2, D-058). Written first, by Opus.

Any signed-in user may upload; a module decides later what the file belongs to.
Under /api/v1/uploads/ (index is 0-based):
- POST ""                   {"name", "size", "sha256" (hex), "kind": "pdf"|"image"}
                            -> 201 {"id", "part_size", "part_count", "expires_at"}
- PUT  "<id>/parts/<i>/"    raw bytes (application/octet-stream)
                            -> 200 {"received": number of parts received}
- POST "<id>/complete/"     -> 201 {"file": {"id", "name", "size", "sha256",
                            "content_type", "kind"}}; repeating it returns the
                            same file (200).
Settings: MKCL_UPLOAD_PART_BYTES (4 MiB), MKCL_UPLOAD_MAX_BYTES (80 MiB),
MKCL_UPLOAD_TTL_SECONDS (3600, counted from creation with timezone.now()).
Every part but the last is exactly part_size; the last is the remainder.

Error codes (detail = the spec's Arabic messages, translated by language):
- upload_out_of_order (409) "ترتيب الأجزاء غير صحيح، أعد الرفع"
- upload_part_mismatch (409): the last part re-sent with different bytes
- upload_part_size (400)
- upload_expired (410)      "حدّث الصفحة ثم أعد الرفع"
- upload_incomplete (409)   "الملف وصل ناقصًا أو تغيّر أثناء الرفع، أعد الرفع"
- upload_bad_type (400)     "الملف ليس PDF صحيحًا" / not a valid image
- validation (400 "invalid"): fields.size code "file_too_large", bad sha256, kind
Another user's upload, or an unknown id: 404.
"""

import datetime
import hashlib
from typing import Any

import pytest
from django.core.files.storage import default_storage
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.core.models import StoredFile, UploadSession
from apps.core.uploads import cleanup_expired_uploads

pytestmark = pytest.mark.django_db

URL = "/api/v1/uploads/"
PART = 1024  # small parts keep the tests fast

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 100
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 100


def pdf(size: int) -> bytes:
    head = b"%PDF-1.7\n"
    return head + bytes(i % 251 for i in range(size - len(head)))


@pytest.fixture(autouse=True)
def small_parts(settings: Any) -> None:
    settings.MKCL_UPLOAD_PART_BYTES = PART
    settings.MKCL_UPLOAD_MAX_BYTES = 10 * PART


@pytest.fixture
def nora() -> User:
    return User.objects.create_user("nora")


@pytest.fixture
def client(nora: User) -> APIClient:
    api = APIClient()
    api.force_login(nora)
    return api


def start(
    client: APIClient, data: bytes, kind: str = "pdf", name: str = "تقرير.pdf"
) -> Any:
    response = client.post(
        URL,
        {
            "name": name,
            "size": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "kind": kind,
        },
        format="json",
    )
    assert response.status_code == 201, response.content
    return response.json()


def put_part(client: APIClient, upload_id: str, index: int, chunk: bytes) -> Any:
    return client.put(
        f"{URL}{upload_id}/parts/{index}/",
        data=chunk,
        content_type="application/octet-stream",
    )


def parts(data: bytes) -> list[bytes]:
    return [data[i : i + PART] for i in range(0, len(data), PART)]


def complete(client: APIClient, upload_id: str) -> Any:
    return client.post(f"{URL}{upload_id}/complete/")


def upload(client: APIClient, data: bytes, kind: str = "pdf") -> Any:
    session = start(client, data, kind)
    for index, chunk in enumerate(parts(data)):
        assert put_part(client, session["id"], index, chunk).status_code == 200
    return complete(client, session["id"])


def code(response: Any) -> str:
    return str(response.json()["code"])


# --- The happy path -------------------------------------------------------------


def test_start_describes_the_parts(client: APIClient) -> None:
    session = start(client, pdf(2 * PART + 10))
    assert session["part_size"] == PART
    assert session["part_count"] == 3
    assert session["id"]
    assert session["expires_at"]


def test_a_whole_upload_creates_a_private_stored_file(client: APIClient) -> None:
    data = pdf(2 * PART + 10)
    response = upload(client, data)
    assert response.status_code == 201
    file = response.json()["file"]
    assert file["name"] == "تقرير.pdf"
    assert file["size"] == len(data)
    assert file["sha256"] == hashlib.sha256(data).hexdigest()
    assert file["content_type"] == "application/pdf"
    assert file["kind"] == "pdf"

    stored = StoredFile.objects.get(pk=file["id"])
    with default_storage.open(stored.storage_key, "rb") as handle:
        assert handle.read() == data


def test_a_single_part_file(client: APIClient) -> None:
    assert upload(client, pdf(100)).status_code == 201


def test_images_are_accepted_by_their_real_type(client: APIClient) -> None:
    png = upload(client, PNG, kind="image").json()["file"]
    jpeg = upload(client, JPEG, kind="image").json()["file"]
    assert png["content_type"] == "image/png"
    assert jpeg["content_type"] == "image/jpeg"


def test_temporary_parts_are_removed_after_completion(client: APIClient) -> None:
    data = pdf(2 * PART)
    session = start(client, data)
    for index, chunk in enumerate(parts(data)):
        put_part(client, session["id"], index, chunk)
    complete(client, session["id"])
    _, files = default_storage.listdir(f"uploads/{session['id']}/")
    assert files == []


def test_completing_twice_returns_the_same_file(client: APIClient) -> None:
    data = pdf(PART + 1)
    session = start(client, data)
    for index, chunk in enumerate(parts(data)):
        put_part(client, session["id"], index, chunk)
    first = complete(client, session["id"])
    again = complete(client, session["id"])
    assert again.status_code == 200
    assert again.json()["file"]["id"] == first.json()["file"]["id"]
    assert StoredFile.objects.count() == 1


# --- Glitches and mistakes ------------------------------------------------------


def test_an_identical_resent_part_is_accepted_once(client: APIClient) -> None:
    data = pdf(3 * PART)
    session = start(client, data)
    chunks = parts(data)
    assert put_part(client, session["id"], 0, chunks[0]).status_code == 200
    resent = put_part(client, session["id"], 0, chunks[0])
    assert resent.status_code == 200
    assert resent.json()["received"] == 1
    for index in (1, 2):
        put_part(client, session["id"], index, chunks[index])
    assert complete(client, session["id"]).status_code == 201


def test_a_resent_part_with_different_bytes_is_refused(client: APIClient) -> None:
    data = pdf(2 * PART)
    session = start(client, data)
    put_part(client, session["id"], 0, parts(data)[0])
    response = put_part(client, session["id"], 0, b"x" * PART)
    assert response.status_code == 409
    assert code(response) == "upload_part_mismatch"


@pytest.mark.parametrize("index", [1, 2])
def test_parts_out_of_order_are_refused(client: APIClient, index: int) -> None:
    data = pdf(3 * PART)
    session = start(client, data)
    response = put_part(client, session["id"], index, parts(data)[index])
    assert response.status_code == 409
    assert code(response) == "upload_out_of_order"


def test_an_old_part_after_later_ones_is_refused(client: APIClient) -> None:
    data = pdf(3 * PART)
    session = start(client, data)
    chunks = parts(data)
    put_part(client, session["id"], 0, chunks[0])
    put_part(client, session["id"], 1, chunks[1])
    response = put_part(client, session["id"], 0, chunks[0])
    assert response.status_code == 409
    assert code(response) == "upload_out_of_order"


def test_a_part_of_the_wrong_size_is_refused(client: APIClient) -> None:
    data = pdf(2 * PART)
    session = start(client, data)
    response = put_part(client, session["id"], 0, parts(data)[0][:-1])
    assert response.status_code == 400
    assert code(response) == "upload_part_size"


def test_a_part_beyond_the_last_is_refused(client: APIClient) -> None:
    data = pdf(PART)
    session = start(client, data)
    put_part(client, session["id"], 0, data)
    response = put_part(client, session["id"], 1, b"x")
    assert response.status_code == 409
    assert code(response) == "upload_out_of_order"


def test_completing_with_missing_parts_is_refused(client: APIClient) -> None:
    data = pdf(2 * PART)
    session = start(client, data)
    put_part(client, session["id"], 0, parts(data)[0])
    response = complete(client, session["id"])
    assert response.status_code == 409
    assert code(response) == "upload_incomplete"
    assert not StoredFile.objects.exists()


def test_a_file_that_changed_during_upload_is_refused(client: APIClient) -> None:
    data = pdf(2 * PART)
    session = start(client, data)
    changed = data[:-1] + b"!"
    for index, chunk in enumerate(parts(changed)):
        put_part(client, session["id"], index, chunk)
    response = complete(client, session["id"])
    assert response.status_code == 409
    assert code(response) == "upload_incomplete"
    assert not StoredFile.objects.exists()


def test_a_fake_pdf_is_refused(client: APIClient) -> None:
    response = upload(client, b"MZ" + b"\x00" * 200, kind="pdf")
    assert response.status_code == 400
    assert code(response) == "upload_bad_type"
    assert not StoredFile.objects.exists()


def test_pdf_marker_may_sit_anywhere_in_the_first_kilobyte(
    client: APIClient,
) -> None:
    data = b"\x00" * 500 + pdf(300)
    assert upload(client, data, kind="pdf").status_code == 201


def test_a_pdf_marker_after_the_first_kilobyte_does_not_count(
    client: APIClient,
) -> None:
    data = b"\x00" * 1100 + pdf(300)
    response = upload(client, data, kind="pdf")
    assert code(response) == "upload_bad_type"


def test_a_pdf_sent_as_an_image_is_refused(client: APIClient) -> None:
    response = upload(client, pdf(200), kind="image")
    assert code(response) == "upload_bad_type"


# --- Limits and validation ------------------------------------------------------


def test_files_over_the_limit_are_refused_up_front(client: APIClient) -> None:
    response = client.post(
        URL,
        {"name": "big.pdf", "size": 10 * PART + 1, "sha256": "0" * 64, "kind": "pdf"},
        format="json",
    )
    assert response.status_code == 400
    assert [e["code"] for e in response.json()["fields"]["size"]] == ["file_too_large"]


@pytest.mark.parametrize(
    "payload",
    [
        {"name": "a.pdf", "size": 0, "sha256": "0" * 64, "kind": "pdf"},
        {"name": "a.pdf", "size": 10, "sha256": "xyz", "kind": "pdf"},
        {"name": "a.pdf", "size": 10, "sha256": "0" * 64, "kind": "exe"},
        {"name": "", "size": 10, "sha256": "0" * 64, "kind": "pdf"},
    ],
)
def test_bad_start_requests(client: APIClient, payload: dict[str, Any]) -> None:
    response = client.post(URL, payload, format="json")
    assert response.status_code == 400
    assert code(response) == "invalid"


def test_uploads_need_a_session() -> None:
    response = APIClient().post(URL, {}, format="json")
    assert response.status_code == 403
    assert code(response) == "not_authenticated"


def test_another_users_upload_is_not_found(client: APIClient) -> None:
    data = pdf(PART)
    session = start(client, data)
    other = APIClient()
    other.force_login(User.objects.create_user("other"))
    assert put_part(other, session["id"], 0, data).status_code == 404
    assert complete(other, session["id"]).status_code == 404


def test_unknown_upload_is_not_found(client: APIClient) -> None:
    missing = "00000000-0000-0000-0000-000000000000"
    assert put_part(client, missing, 0, b"x").status_code == 404


# --- Expiry ---------------------------------------------------------------------


def age(upload_id: str, seconds: int) -> None:
    UploadSession.objects.filter(pk=upload_id).update(
        created_at=timezone.now() - datetime.timedelta(seconds=seconds)
    )


def test_an_upload_expires_after_an_hour(client: APIClient) -> None:
    data = pdf(2 * PART)
    session = start(client, data)
    put_part(client, session["id"], 0, parts(data)[0])
    age(session["id"], 3601)
    response = put_part(client, session["id"], 1, parts(data)[1])
    assert response.status_code == 410
    assert code(response) == "upload_expired"
    assert code(complete(client, session["id"])) == "upload_expired"


def test_cleanup_removes_expired_uploads_and_their_parts(client: APIClient) -> None:
    data = pdf(2 * PART)
    old = start(client, data)
    put_part(client, old["id"], 0, parts(data)[0])
    fresh = start(client, data)
    age(old["id"], 3601)

    assert cleanup_expired_uploads() == 1

    assert not UploadSession.objects.filter(pk=old["id"]).exists()
    assert UploadSession.objects.filter(pk=fresh["id"]).exists()
    _, files = default_storage.listdir(f"uploads/{old['id']}/")
    assert files == []


# --- Abuse limits (P1-T06 review) -----------------------------------------------


def test_a_user_may_have_only_a_few_unfinished_uploads(
    client: APIClient, settings: Any
) -> None:
    settings.MKCL_UPLOAD_MAX_OPEN = 2
    data = pdf(PART)
    first = start(client, data)
    start(client, data)
    response = client.post(
        URL,
        {
            "name": "a.pdf",
            "size": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "kind": "pdf",
        },
        format="json",
    )
    assert response.status_code == 429
    assert code(response) == "too_many_uploads"

    put_part(client, first["id"], 0, data)
    complete(client, first["id"])  # a finished upload frees a place
    start(client, data)


def test_expired_uploads_do_not_count_towards_the_limit(
    client: APIClient, settings: Any
) -> None:
    settings.MKCL_UPLOAD_MAX_OPEN = 1
    old = start(client, pdf(PART))
    age(old["id"], 3601)
    start(client, pdf(PART))


def test_the_default_open_upload_limit() -> None:
    from django.conf import settings

    assert settings.MKCL_UPLOAD_MAX_OPEN == 5


def test_cleanup_also_forgets_finished_uploads_but_keeps_their_files(
    client: APIClient,
) -> None:
    data = pdf(PART)
    session = start(client, data)
    put_part(client, session["id"], 0, data)
    file_id = complete(client, session["id"]).json()["file"]["id"]
    age(session["id"], 3601)

    cleanup_expired_uploads()

    assert not UploadSession.objects.filter(pk=session["id"]).exists()
    assert StoredFile.objects.filter(pk=file_id).exists()
