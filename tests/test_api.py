from app import create_app


def test_dashboard_route_renders():
    app = create_app()
    client = app.test_client()
    res = client.get("/")
    assert res.status_code == 200
    assert b"Monitor de Disponibilidad General" in res.data


def test_invalid_date_filter_returns_400():
    app = create_app()
    client = app.test_client()
    res = client.get("/api/summary?start_date=not-a-date")
    assert res.status_code == 400
    data = res.get_json()
    assert data["error"] == "invalid_parameters"


def test_invalid_range_order_returns_400():
    app = create_app()
    client = app.test_client()
    res = client.get("/api/timeseries?start_date=2026-02-10&end_date=2026-02-01")
    assert res.status_code == 400


def test_invalid_granularity_returns_400():
    app = create_app()
    client = app.test_client()
    res = client.get("/api/timeseries?granularity=999m")
    assert res.status_code == 400
