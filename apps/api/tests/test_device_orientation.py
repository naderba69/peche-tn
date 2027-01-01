"""Owner-device orientation path: Overpass geometry fetched by the browser.

The server computes the orientation from the supplied elements only when the owner's
device key is valid. No upstream call is made and nothing is cached.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from spotdata.api import routes
from spotdata.main import app

KEY = "test-owner-key-123"
# Synthetic east-west coast at lat 36.001 (not real OSM data).
SYNTHETIC_WAY: dict[str, Any] = {
    "type": "way",
    "id": 1,
    "tags": {"natural": "coastline"},
    "geometry": [{"lat": 36.001, "lon": 10.0}, {"lat": 36.001, "lon": 10.02}],
}


def _set_key(monkeypatch: pytest.MonkeyPatch, value: str | None) -> None:
    monkeypatch.setattr(routes, "settings", SimpleNamespace(device_access_key=value))


def _body(**extra: Any) -> dict[str, Any]:
    return {"latitude": 36.0, "longitude": 10.01, **extra}


def test_device_elements_are_rejected_without_the_device_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _set_key(monkeypatch, KEY)
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/spots/orientation",
            json=_body(device_elements=[SYNTHETIC_WAY], device_radius_m=3000),
        )
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "device_key_invalid"


def test_device_elements_are_rejected_when_feature_is_disabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _set_key(monkeypatch, None)
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/spots/orientation",
            json=_body(device_elements=[SYNTHETIC_WAY], device_radius_m=3000),
            headers={"X-Device-Key": KEY},
        )
    assert response.status_code == 403


def test_valid_device_key_computes_orientation_from_supplied_geometry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _set_key(monkeypatch, KEY)
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/spots/orientation",
            json=_body(device_elements=[SYNTHETIC_WAY], device_radius_m=3000),
            headers={"X-Device-Key": KEY},
        )
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "resolved"
    assert payload["evidence"]["server"] == "device-browser-overpass"
    # Spot lies on land south of the coast, so the sea (seaward normal) is north: about 0 degrees.
    assert min(payload["orientation_deg"], 360 - payload["orientation_deg"]) < 5


def test_unsupported_device_radius_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    _set_key(monkeypatch, KEY)
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/spots/orientation",
            json=_body(device_elements=[SYNTHETIC_WAY], device_radius_m=777),
            headers={"X-Device-Key": KEY},
        )
    assert response.status_code == 422


def test_server_path_without_device_elements_is_unchanged(monkeypatch: pytest.MonkeyPatch) -> None:
    _set_key(monkeypatch, KEY)
    with TestClient(app) as client:
        response = client.post("/api/v1/spots/orientation", json=_body())
    # No device elements: the existing server-side resolver runs (no device key needed).
    assert response.status_code == 200
