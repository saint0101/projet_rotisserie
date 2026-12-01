import mimetypes


def test_webp_and_manifest_have_proper_content_types():
    assert mimetypes.guess_type("photo.webp")[0] == "image/webp"
    assert mimetypes.guess_type("manifest.webmanifest")[0] == "application/manifest+json"
