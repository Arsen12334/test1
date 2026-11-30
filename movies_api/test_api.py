"""Тесты Movies API.

Первая строка docstring попадает в отчёт Word (колонка «Что проверяет»).
"""
import httpx
import pytest

import main


# =========================================================== ПОЗИТИВНЫЕ
@pytest.mark.positive
def test_list_movies(client):
    """LIST: GET /movies возвращает 200 и список фильмов"""
    r = client.get("/movies")
    assert r.status_code == 200
    data = r.json()
    assert data["total"] == 5
    assert isinstance(data["items"], list)


@pytest.mark.positive
def test_list_filter_by_genre(client):
    """LIST: фильтр ?genre=sci-fi возвращает только sci-fi"""
    r = client.get("/movies", params={"genre": "sci-fi"})
    assert r.status_code == 200
    assert r.json()["total"] == 2
    assert all(m["genre"] == "sci-fi" for m in r.json()["items"])


@pytest.mark.positive
def test_list_pagination(client):
    """LIST: пагинация limit=2&offset=1 возвращает 2 записи"""
    r = client.get("/movies", params={"limit": 2, "offset": 1})
    assert r.status_code == 200
    assert len(r.json()["items"]) == 2
    assert r.json()["items"][0]["id"] == 2


@pytest.mark.positive
def test_detail_movie(client):
    """DETAIL: GET /movies/1 возвращает 200 и нужный фильм"""
    r = client.get("/movies/1")
    assert r.status_code == 200
    assert r.json()["title"] == "Inception"


@pytest.mark.positive
def test_create_movie(client):
    """POST /movies создаёт фильм (201) и он появляется в списке"""
    payload = {"title": "Matrix", "genre": "sci-fi", "year": 1999}
    r = client.post("/movies", json=payload)
    assert r.status_code == 201
    assert r.json()["title"] == "Matrix"
    assert client.get("/movies").json()["total"] == 6


@pytest.mark.positive
def test_update_movie(client):
    """PUT /movies/1 обновляет данные фильма"""
    r = client.put("/movies/1", json={"title": "Начало", "genre": "sci-fi", "year": 2010})
    assert r.status_code == 200
    assert r.json()["title"] == "Начало"


@pytest.mark.positive
def test_delete_movie(client):
    """DELETE /movies/1 удаляет фильм (204), после чего DETAIL даёт 404"""
    assert client.delete("/movies/1").status_code == 204
    assert client.get("/movies/1").status_code == 404


@pytest.mark.positive
def test_rating_success(client, monkeypatch):
    """Рейтинг из внешнего сервиса: сервис отвечает — получаем 200"""
    monkeypatch.setattr(main, "fetch_external_rating", lambda title: {"rating": 8.8})
    r = client.get("/movies/1/rating")
    assert r.status_code == 200
    assert r.json()["rating"] == 8.8


# =========================================================== НЕГАТИВНЫЕ
@pytest.mark.negative
def test_detail_not_found(client):
    """404: DETAIL несуществующего фильма"""
    r = client.get("/movies/99999")
    assert r.status_code == 404
    assert r.json()["detail"]


@pytest.mark.negative
def test_detail_invalid_id_type(client):
    """422: id не число (/movies/abc)"""
    assert client.get("/movies/abc").status_code == 422


@pytest.mark.negative
def test_update_not_found(client):
    """404: PUT несуществующего фильма"""
    r = client.put("/movies/999", json={"title": "X", "genre": "drama", "year": 2000})
    assert r.status_code == 404


@pytest.mark.negative
def test_delete_not_found(client):
    """404: DELETE несуществующего фильма"""
    assert client.delete("/movies/999").status_code == 404


@pytest.mark.negative
def test_create_empty_title(client):
    """400: пустое название (только пробелы)"""
    r = client.post("/movies", json={"title": "   ", "genre": "drama", "year": 2000})
    assert r.status_code == 400


@pytest.mark.negative
def test_create_invalid_year_type(client):
    """422: год — строка вместо числа"""
    r = client.post("/movies", json={"title": "X", "genre": "drama", "year": "abc"})
    assert r.status_code == 422


@pytest.mark.negative
def test_create_year_out_of_range(client):
    """422: год вне допустимого диапазона (1500)"""
    r = client.post("/movies", json={"title": "X", "genre": "drama", "year": 1500})
    assert r.status_code == 422


@pytest.mark.negative
def test_create_missing_field(client):
    """422: не передан обязательный параметр title"""
    assert client.post("/movies", json={"year": 2000}).status_code == 422


@pytest.mark.negative
def test_list_invalid_limit(client):
    """422: limit=0 нарушает ограничение (минимум 1)"""
    assert client.get("/movies", params={"limit": 0}).status_code == 422


# ---------- серверные ошибки (502 / 503 / 504 / 500)
@pytest.mark.negative
def test_rating_movie_not_found(client):
    """404: рейтинг для несуществующего фильма"""
    assert client.get("/movies/999/rating").status_code == 404


@pytest.mark.negative
def test_rating_external_service_down_502(client):
    """502: внешний сервис недоступен (нет соединения)"""
    # реальный сервис на порту 9999 не запущен -> ConnectError -> 502
    r = client.get("/movies/1/rating")
    assert r.status_code == 502
    assert r.json()["detail"]


@pytest.mark.negative
def test_rating_external_bad_response_502(client, monkeypatch):
    """502: внешний сервис вернул 500"""
    def fake(title):
        req = httpx.Request("GET", "http://x")
        raise httpx.HTTPStatusError("err", request=req, response=httpx.Response(500, request=req))
    monkeypatch.setattr(main, "fetch_external_rating", fake)
    assert client.get("/movies/1/rating").status_code == 502


@pytest.mark.negative
def test_rating_external_503(client, monkeypatch):
    """503: внешний сервис временно недоступен"""
    def fake(title):
        req = httpx.Request("GET", "http://x")
        raise httpx.HTTPStatusError("err", request=req, response=httpx.Response(503, request=req))
    monkeypatch.setattr(main, "fetch_external_rating", fake)
    assert client.get("/movies/1/rating").status_code == 503


@pytest.mark.negative
def test_rating_external_timeout_504(client, monkeypatch):
    """504: внешний сервис не ответил вовремя (таймаут)"""
    def fake(title):
        raise httpx.ReadTimeout("timeout")
    monkeypatch.setattr(main, "fetch_external_rating", fake)
    assert client.get("/movies/1/rating").status_code == 504


@pytest.mark.negative
def test_unhandled_exception_500(client):
    """500: необработанное исключение превращается в аккуратный JSON"""
    r = client.get("/debug/error/500")
    assert r.status_code == 500
    assert r.json() == {"detail": "Внутренняя ошибка сервера"}


@pytest.mark.negative
@pytest.mark.parametrize("code", [400, 401, 403, 404, 502, 503, 504])
def test_debug_error_codes(client, code):
    """Эндпоинт /debug/error/{code} возвращает именно тот код, который просили"""
    assert client.get(f"/debug/error/{code}").status_code == code
