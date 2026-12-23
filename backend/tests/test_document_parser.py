from app.services.document_parser import extract_text, split_into_chunks


def test_text_extraction_and_chunking():
    text = extract_text("notes.txt", b"Order RF-100. Refund requested. Customer support has not replied.")
    assert "RF-100" in text
    chunks = split_into_chunks(text, chunk_size=25, overlap=5)
    assert len(chunks) >= 2


def test_unsupported_file_type():
    try:
        extract_text("archive.exe", b"not allowed")
    except ValueError as exc:
        assert "Unsupported file type" in str(exc)
    else:
        raise AssertionError("Unsupported file type should fail")
