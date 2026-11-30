"""Movies API — учебный проект (FastAPI).

Эндпоинты:
  GET    /movies               — LIST (список, фильтр по жанру, пагинация)
  GET    /movies/{id}          — DETAIL (один фильм)
  POST   /movies               — создать
  PUT    /movies/{id}          — изменить
  DELETE /movies/{id}          — удалить
  GET    /movies/{id}/rating   — рейтинг из ВНЕШНЕГО сервиса (может дать 502/503/504)
  GET    /debug/error/{code}   — вручную вызвать ошибку (для демонстрации в Swagger)
"""
from typing import Optional

import httpx
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

app = FastAPI(title="Movies API", version="1.0")

# Адрес «внешнего» сервиса рейтингов (в реальной жизни — IMDb/Кинопоиск и т.п.)
RATING_SERVICE_URL = "http://127.0.0.1:9999/rating"


# ---------------------------------------------------------------- модели
class MovieIn(BaseModel):
    title: str
    genre: str = "drama"
    year: int = Field(ge=1888, le=2100)


# «База данных» в памяти
movies_db: dict[int, dict] = {}
current_id = 1


def seed():
    """Стартовые данные, чтобы LIST/DETAIL не были пустыми."""
    global current_id
    movies_db.clear()
    current_id = 1
    for title, genre, year in [
        ("Inception", "sci-fi", 2010),
        ("The Godfather", "crime", 1972),
        ("Interstellar", "sci-fi", 2014),
        ("Forrest Gump", "drama", 1994),
        ("The Dark Knight", "action", 2008),
    ]:
        movies_db[current_id] = {"id": current_id, "title": title, "genre": genre, "year": year}
        current_id += 1


seed()


# ---------------------------------------------------------------- обработка ошибок
@app.exception_handler(Exception)
async def unhandled_error(request: Request, exc: Exception):
    """Любая непойманная ошибка -> аккуратный JSON с кодом 500."""
    return JSONResponse(status_code=500, content={"detail": "Внутренняя ошибка сервера"})


# ---------------------------------------------------------------- LIST / DETAIL
@app.get("/movies")
def list_movies(
    genre: Optional[str] = None,
    limit: int = Query(10, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    """LIST — список фильмов."""
    items = list(movies_db.values())
    if genre:
        items = [m for m in items if m["genre"] == genre]
    return {"total": len(items), "items": items[offset: offset + limit]}


@app.get("/movies/{movie_id}")
def get_movie(movie_id: int):
    """DETAIL — один фильм по id."""
    if movie_id not in movies_db:
        raise HTTPException(status_code=404, detail="Фильм не найден!")
    return movies_db[movie_id]


# ---------------------------------------------------------------- CRUD
@app.post("/movies", status_code=201)
def create_movie(movie: MovieIn):
    global current_id
    if not movie.title.strip():
        raise HTTPException(status_code=400, detail="Название не может быть пустым!")
    new = {"id": current_id, **movie.model_dump()}
    movies_db[current_id] = new
    current_id += 1
    return new


@app.put("/movies/{movie_id}")
def update_movie(movie_id: int, movie: MovieIn):
    if movie_id not in movies_db:
        raise HTTPException(status_code=404, detail="Фильм не найден!")
    if not movie.title.strip():
        raise HTTPException(status_code=400, detail="Название не может быть пустым!")
    movies_db[movie_id].update(movie.model_dump())
    return movies_db[movie_id]


@app.delete("/movies/{movie_id}", status_code=204)
def delete_movie(movie_id: int):
    if movie_id not in movies_db:
        raise HTTPException(status_code=404, detail="Фильм не найден!")
    del movies_db[movie_id]


# ---------------------------------------------------------------- внешний сервис (502 / 503 / 504)
def fetch_external_rating(title: str) -> dict:
    """Запрос к внешнему сервису. Вынесено в функцию, чтобы в тестах подменять."""
    response = httpx.get(RATING_SERVICE_URL, params={"title": title}, timeout=3)
    response.raise_for_status()
    return response.json()


@app.get("/movies/{movie_id}/rating")
def get_rating(movie_id: int):
    if movie_id not in movies_db:
        raise HTTPException(status_code=404, detail="Фильм не найден!")
    try:
        data = fetch_external_rating(movies_db[movie_id]["title"])
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="Внешний сервис не ответил вовремя")
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 503:
            raise HTTPException(status_code=503, detail="Внешний сервис временно недоступен")
        raise HTTPException(status_code=502, detail="Внешний сервис вернул ошибку")
    except httpx.RequestError:
        raise HTTPException(status_code=502, detail="Не удалось связаться с внешним сервисом")
    return {"movie": movies_db[movie_id]["title"], "rating": data.get("rating")}


# ---------------------------------------------------------------- демонстрация ошибок
@app.get("/debug/error/{code}")
def debug_error(code: int):
    """Вручную вызвать ошибку. 500 — настоящее необработанное исключение."""
    if code == 500:
        raise RuntimeError("boom")
    if code in (400, 401, 403, 404, 502, 503, 504):
        raise HTTPException(status_code=code, detail=f"Тестовая ошибка {code}")
    raise HTTPException(status_code=422, detail="Поддерживаются: 400,401,403,404,500,502,503,504")
