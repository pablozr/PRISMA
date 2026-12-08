import asyncio

import pytest

from integrations.sie_client import SIEClient


class Response:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


class HTTPClient:
    def __init__(self, get_payload=None):
        self.calls = []
        self.get_payload = {"data": [], "subset": [1, 10]} if get_payload is None else get_payload

    async def post(self, *args, **kwargs):
        self.calls.append(("post", args, kwargs))
        return Response({"access": "token"})

    async def get(self, *args, **kwargs):
        self.calls.append(("get", args, kwargs))
        return Response(self.get_payload)


def make_client(http_client):
    return SIEClient(http_client, "https://api.unirio.br/api/v2", "x", "y")


def test_sie_client_authenticates_and_fetches_project_range():
    http_client = HTTPClient()
    client = make_client(http_client)
    token = asyncio.run(client.fetch_access_token())
    payload = asyncio.run(client.fetch_project_range(token, 1000, 2000, 20000))
    assert token == "token"
    assert payload["data"] == []
    assert http_client.calls[0][2]["json"] == {"email": "x", "password": "y"}
    assert http_client.calls[1][2]["params"] == {
        "min": 0,
        "max": 20000,
        "id_projeto__gte": 1000,
        "id_projeto__lt": 2000,
    }
    assert http_client.calls[1][2]["headers"] == {"Authorization": "Bearer token"}


def test_fetch_max_project_id_requests_highest_id_first():
    http_client = HTTPClient({"data": [{"id_projeto": 18941}]})
    max_id = asyncio.run(make_client(http_client).fetch_max_project_id("token"))
    assert max_id == 18941
    assert http_client.calls[0][2]["params"] == {"min": 0, "max": 1, "order_by": "-id_projeto"}
    assert http_client.calls[0][2]["headers"] == {"Authorization": "Bearer token"}


def test_fetch_max_project_id_is_none_for_empty_report():
    assert asyncio.run(make_client(HTTPClient({"data": []})).fetch_max_project_id("token")) is None


def test_report_without_data_list_is_rejected():
    client = make_client(HTTPClient({"data": None}))
    with pytest.raises(RuntimeError, match="no data list"):
        asyncio.run(client.fetch_max_project_id("token"))
    with pytest.raises(RuntimeError, match="no data list"):
        asyncio.run(client.fetch_project_range("token", 0, 10, 100))
