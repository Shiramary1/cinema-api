import os
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import FastAPI, APIRouter, HTTPException, Response, Request
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import RedirectResponse, JSONResponse, FileResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import create_engine, MetaData, Table, Column, Integer, String, select

url = os.environ["DATABASE_URL"].replace("postgres://", "postgresql://", 1)
engine = create_engine(url.replace("postgresql://", "postgresql+psycopg://", 1),
                       pool_pre_ping=True, pool_size=5, max_overflow=0)
metadata = MetaData()
items = Table("items", metadata,
              Column("seq", Integer, primary_key=True),
              Column("id", String, unique=True, nullable=False),
              Column("category", String, nullable=False),
              Column("name", String(100), nullable=False),
              Column("amount", Integer, nullable=False))


@asynccontextmanager
async def lifespan(app):
    metadata.create_all(engine)
    yield
    engine.dispose()


app = FastAPI(title="Киноафиша API", version="2.0.0", lifespan=lifespan,
              docs_url=None, redoc_url=None,
              description="Создайте запись через POST и скопируйте id из ответа. Изменяйте и удаляйте только свои записи.")
assets = Path(__file__).parent / "node_modules/swagger-ui-dist"


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse("/docs", status_code=302)


@app.get("/docs", include_in_schema=False)
def docs():
    return get_swagger_ui_html(openapi_url="/openapi.json", title="Киноафиша API · Swagger UI",
                               swagger_js_url="/swagger-ui-bundle.js", swagger_css_url="/swagger-ui.css",
                               swagger_ui_parameters={"validatorUrl": None})


@app.get("/swagger-ui-bundle.js", include_in_schema=False)
def javascript():
    return FileResponse(assets / "swagger-ui-bundle.js")


@app.get("/swagger-ui.css", include_in_schema=False)
def styles():
    return FileResponse(assets / "swagger-ui.css")


@app.middleware("http")
async def body_limit(request: Request, call_next):
    if request.method in ("POST", "PUT"):
        if int(request.headers.get("content-length", "0")) > 8192 or len(await request.body()) > 8192:
            return Response(status_code=413)
    return await call_next(request)


@app.exception_handler(RequestValidationError)
async def validation(request, exc):
    if any(e["type"] == "json_invalid" for e in exc.errors()):
        return JSONResponse({"error": "Некорректный JSON"}, 400)
    if any(e["loc"][0] == "path" for e in exc.errors()):
        return JSONResponse({"error": "Путь не найден"}, 404)
    return JSONResponse({"error": "Проверьте название и числовое поле (1–1000)"}, 422)


@app.exception_handler(HTTPException)
async def missing(request, exc):
    return JSONResponse({"error": exc.detail}, exc.status_code)


class Named(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=100, pattern=r"\S")

    @field_validator("name")
    @classmethod
    def trim(cls, value):
        return value.strip()


class FilmInput(Named):
    minutes: int = Field(strict=True, ge=1, le=1000)
    model_config = ConfigDict(json_schema_extra={"example": {"name": "Орбита", "minutes": 110}})


class HallInput(Named):
    seats: int = Field(strict=True, ge=1, le=1000)
    model_config = ConfigDict(json_schema_extra={"example": {"name": "Синий зал", "seats": 80}})


class Film(FilmInput):
    id: UUID
    model_config = ConfigDict(json_schema_extra={})


class Hall(HallInput):
    id: UUID
    model_config = ConfigDict(json_schema_extra={})


def register(resource, tag, noun, field, payload, output):
    router = APIRouter(prefix="/" + resource, tags=[tag])
    category = items.c.category == resource

    def record(row):
        if row is None:
            raise HTTPException(404, "Запись не найдена")
        return {"id": row.id, "name": row.name, field: row.amount}

    @router.get("", response_model=list[output], summary="Список до 100 последних записей")
    def list_records():
        with engine.connect() as db:
            query = select(items).where(category).order_by(items.c.seq.desc()).limit(100)
            return [record(row) for row in db.execute(query)]

    @router.post("", response_model=output, status_code=201, summary="Создать " + noun)
    def create(data: payload, response: Response):
        key = str(uuid4())
        with engine.begin() as db:
            db.execute(items.insert().values(id=key, category=resource, name=data.name,
                                             amount=getattr(data, field)))
        response.headers["Location"] = f"/{resource}/{key}"
        return {"id": key, **data.model_dump()}

    @router.get("/{id}", response_model=output, summary="Получить " + noun + " по ID")
    def read(id: UUID):
        with engine.connect() as db:
            return record(db.execute(select(items).where(category, items.c.id == str(id))).first())

    @router.put("/{id}", response_model=output, summary="Обновить " + noun)
    def update(id: UUID, data: payload):
        with engine.begin() as db:
            query = items.update().where(category, items.c.id == str(id)).values(
                name=data.name, amount=getattr(data, field)).returning(items)
            return record(db.execute(query).first())

    @router.delete("/{id}", status_code=204, summary="Удалить " + noun)
    def remove(id: UUID):
        with engine.begin() as db:
            result = db.execute(items.delete().where(category, items.c.id == str(id)))
            if not result.rowcount:
                raise HTTPException(404, "Запись не найдена")
        return Response(status_code=204)

    app.include_router(router)


register("films", "Фильмы", "фильм", "minutes", FilmInput, Film)
register("halls", "Кинозалы", "кинозал", "seats", HallInput, Hall)
