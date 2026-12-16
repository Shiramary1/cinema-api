"""Проверки обработчиков без HTTP-сервера и подключения к PostgreSQL."""
import os
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest
from fastapi import HTTPException, Response
from pydantic import ValidationError

with patch.dict(os.environ, DATABASE_URL="sqlite:///unused.db"):
    import main


def routes(router):
    for route in router.routes:
        nested = getattr(route, "original_router", None)
        if nested is not None:
            yield from routes(nested)
        else:
            yield route


@pytest.fixture(params=["films", "halls"])
def api(request, monkeypatch):
    resource = request.param
    field, model = {
        "films": ("minutes", main.FilmInput),
        "halls": ("seats", main.HallInput),
    }[resource]
    path = "/" + resource
    handlers = {}
    for route in routes(main.app):
        if route.path in (path, path + "/{id}"):
            for method in route.methods:
                handlers[method if route.path == path else method + "_ID"] = route.endpoint

    engine = MagicMock()
    monkeypatch.setattr(main, "engine", engine)
    db = engine.connect.return_value.__enter__.return_value
    engine.begin.return_value.__enter__.return_value = db
    key = uuid4()
    data = {"name": "Орбита", field: 90}
    return SimpleNamespace(
        call=handlers, db=db, result=db.execute.return_value, key=key,
        row=SimpleNamespace(id=str(key), name="Орбита", amount=90),
        data=model(**data), expected=dict(data, id=str(key)),
        model=model, field=field, resource=resource, path=path,
    )


def check_query(api, operation, by_id=True):
    api.db.execute.assert_called_once()
    statement = api.db.execute.call_args.args[0]
    compiled = statement.compile()
    assert str(compiled).startswith(operation)
    assert api.resource in compiled.params.values()
    if by_id:
        assert str(api.key) in compiled.params.values()
    return compiled.params


def test_list(api):
    api.db.execute.return_value = [api.row]
    assert api.call["GET"]() == [api.expected]
    assert 100 in check_query(api, "SELECT", False).values()


def test_empty_list(api):
    api.db.execute.return_value = []
    assert api.call["GET"]() == []


def test_create(api, monkeypatch):
    monkeypatch.setattr(main, "uuid4", lambda: api.key)
    response = Response()
    assert api.call["POST"](api.data, response) == api.expected
    assert response.headers["Location"] == f"{api.path}/{api.key}"
    params = check_query(api, "INSERT")
    assert (params["name"], params["amount"]) == ("Орбита", 90)


def test_get_by_id(api):
    api.result.first.return_value = api.row
    assert api.call["GET_ID"](api.key) == api.expected
    check_query(api, "SELECT")


def test_update(api):
    changed = api.model(name="Новый", **{api.field: 120})
    api.result.first.return_value = SimpleNamespace(id=str(api.key), name="Новый", amount=120)
    assert api.call["PUT_ID"](api.key, changed) == dict(changed.model_dump(), id=str(api.key))
    params = check_query(api, "UPDATE")
    assert (params["name"], params["amount"]) == ("Новый", 120)


def test_delete(api):
    api.result.rowcount = 1
    response = api.call["DELETE_ID"](api.key)
    assert response.status_code == 204
    assert response.body == b""
    check_query(api, "DELETE")


@pytest.mark.parametrize("method", ["GET_ID", "PUT_ID", "DELETE_ID"])
def test_missing_record(api, method):
    api.result.first.return_value = None
    api.result.rowcount = 0
    args = (api.key, api.data) if method == "PUT_ID" else (api.key,)
    with pytest.raises(HTTPException) as exc:
        api.call[method](*args)
    assert exc.value.status_code == 404


@pytest.mark.parametrize("value", [0, 1001, -1, True, 1.5, "12", None])
def test_invalid_amount(api, value):
    with pytest.raises(ValidationError):
        api.model(name="Тест", **{api.field: value})


@pytest.mark.parametrize("name", ["", "   ", "a" * 101])
def test_invalid_name(api, name):
    with pytest.raises(ValidationError):
        api.model(name=name, **{api.field: 80})


@pytest.mark.parametrize("value", [1, 1000])
def test_bounds_and_trim(api, value):
    obj = api.model(name="  Тест  ", **{api.field: value})
    assert obj.model_dump() == {"name": "Тест", api.field: value}


def test_extra_field(api):
    with pytest.raises(ValidationError):
        api.model(**api.data.model_dump(), id=str(api.key))
