from tests.conftest import fixture_path


def _upload(client, filename, content_type="application/octet-stream", fixture_name=None):
    data = fixture_path(fixture_name or filename).read_bytes()
    return client.post("/api/resumes", files={"file": (filename, data, content_type)})


def test_upload_valid_pdf_returns_201(client):
    resp = _upload(client, "sample_resume.pdf", "application/pdf")
    assert resp.status_code == 201
    body = resp.json()
    assert body["filename"] == "sample_resume.pdf"
    assert body["processing_status"] == "pending"


def test_duplicate_upload_returns_same_resume(client):
    first = _upload(client, "sample_resume.pdf", "application/pdf").json()
    second = _upload(client, "sample_resume.pdf", "application/pdf").json()
    assert first["id"] == second["id"]

    listing = client.get("/api/resumes").json()
    assert len(listing) == 1


def test_upload_empty_file_returns_400(client):
    resp = _upload(client, "empty.txt", "text/plain")
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "validation_error"


def test_upload_corrupted_pdf_returns_422(client):
    resp = _upload(client, "corrupted.pdf", "application/pdf")
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "extraction_error"


def test_upload_unsupported_type_returns_400(client):
    resp = client.post(
        "/api/resumes", files={"file": ("resume.docx", b"some content", "application/msword")}
    )
    assert resp.status_code == 400


def test_get_nonexistent_resume_returns_404(client):
    resp = client.get("/api/resumes/999")
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "not_found"


def test_health_endpoint(client):
    resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}
