"""Tests for serving the built frontend and the standalone pages copied next to it."""

from fastapi.responses import FileResponse, RedirectResponse

from app.main import static_response


def make_static(tmp_path):
    static = tmp_path / "static"
    (static / "assets").mkdir(parents=True)
    (static / "index.html").write_text("route weather")
    (static / "favicon.svg").write_text("<svg/>")
    page = static / "morning-paper"
    (page / "data").mkdir(parents=True)
    (page / "index.html").write_text("morning paper")
    (page / "data" / "outlooks.json").write_text("{}")
    (tmp_path / "secret.txt").write_text("outside")
    return static


def test_root_serves_the_spa(tmp_path):
    static = make_static(tmp_path)
    response = static_response(static, "")
    assert isinstance(response, FileResponse)
    assert response.path == static.resolve() / "index.html"


def test_unknown_path_falls_back_to_the_spa(tmp_path):
    static = make_static(tmp_path)
    assert static_response(static, "trips/123").path == static.resolve() / "index.html"


def test_existing_file_is_served(tmp_path):
    static = make_static(tmp_path)
    assert static_response(static, "favicon.svg").path == static.resolve() / "favicon.svg"
    response = static_response(static, "morning-paper/data/outlooks.json")
    assert response.path == static.resolve() / "morning-paper" / "data" / "outlooks.json"


def test_page_folder_without_slash_redirects(tmp_path):
    static = make_static(tmp_path)
    response = static_response(static, "morning-paper")
    assert isinstance(response, RedirectResponse)
    assert response.status_code == 308
    assert response.headers["location"] == "/morning-paper/"


def test_page_folder_with_slash_serves_its_index(tmp_path):
    static = make_static(tmp_path)
    assert static_response(static, "morning-paper/").path == static.resolve() / "morning-paper" / "index.html"


def test_folder_without_index_falls_back_to_the_spa(tmp_path):
    static = make_static(tmp_path)
    assert static_response(static, "assets").path == static.resolve() / "index.html"


def test_paths_outside_the_static_folder_are_not_served(tmp_path):
    static = make_static(tmp_path)
    assert static_response(static, "../secret.txt").path == static.resolve() / "index.html"
