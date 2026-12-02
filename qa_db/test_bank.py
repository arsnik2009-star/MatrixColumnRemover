from decimal import Decimal
from threading import Barrier, Thread
from pathlib import Path
import os

from alembic import command
from alembic.config import Config
import pytest
from sqlalchemy import create_engine, text

from bank5.web import create_app


@pytest.fixture(scope="session")
def database_url():
    url = os.environ["TEST_DATABASE_URL"]
    engine = create_engine(url)
    assert engine.url.get_backend_name() == "postgresql"
    assert engine.url.database == "lab5_bank_test"
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    command.upgrade(config, "head")
    command.downgrade(config, "0001")
    with engine.begin() as db:
        customer = db.execute(text("INSERT INTO customers (name) VALUES ('Migration test') "
                                   "RETURNING id")).scalar_one()
    command.upgrade(config, "head")
    with engine.begin() as db:
        row = db.execute(text("SELECT name, email FROM customers WHERE id = :id"),
                         {"id": customer}).one()
        assert tuple(row) == ("Migration test", None)
        db.execute(text("DELETE FROM customers WHERE id = :id"), {"id": customer})
    engine.dispose()
    return url


@pytest.fixture
def client(database_url):
    app = create_app(database_url)
    app.testing = True
    with app.extensions["bank_sessions"].begin() as db:
        db.execute(text("TRUNCATE operations, accounts, customers RESTART IDENTITY"))
    with app.test_client() as client:
        yield client
    app.extensions["bank_sessions"].kw["bind"].dispose()


def add_customer(client, name="Анна"):
    response = client.post("/api/customers", json={"name": name})
    assert response.status_code == 201
    return response.json["id"]


def add_account(client, customer, balance="0"):
    response = client.post("/api/accounts", json={"customer_id": customer,
                                                  "opening_balance": balance})
    assert response.status_code == 201
    return response.json["id"]


def test_customer_crud_and_referential_integrity(client):
    customer = add_customer(client)
    assert client.get("/api/customers").json[0]["name"] == "Анна"
    updated = client.put(f"/api/customers/{customer}", json={"name": "Анна Смирнова"})
    assert updated.status_code == 200
    assert client.get(f"/api/customers/{customer}").json["name"] == "Анна Смирнова"
    add_account(client, customer)
    assert client.delete(f"/api/customers/{customer}").status_code == 409
    free = add_customer(client, "Иван")
    assert client.delete(f"/api/customers/{free}").status_code == 204
    assert client.get(f"/api/customers/{free}").status_code == 404


def test_history_and_statistics_for_both_sides(client):
    source = add_account(client, add_customer(client), "100.00")
    target = add_account(client, add_customer(client, "Иван"))
    for amount in ("25.00", "5.00"):
        result = client.post("/api/transfers", json={
            "source_id": source, "target_id": target, "amount": amount,
        })
        assert result.status_code == 201
    assert client.get(f"/api/accounts/{source}").json["balance"] == "70.00"
    assert client.get(f"/api/accounts/{target}").json["balance"] == "30.00"
    history = f"/api/accounts/{source}/history"
    items = client.get(history + "?sort=asc").json["items"]
    assert [r["amount"] for r in items] == ["25.00", "5.00"]
    assert client.get(history + "?start=2000-01-01&end=2000-01-02").json["items"] == []
    assert client.get(history + "?sort=invalid").status_code == 400
    assert client.get(history + "?start=2026-02-01&end=2026-01-01").status_code == 400
    assert client.get(f"/api/accounts/{source}/stats").json["totals"]["outgoing"] == "30.00"
    assert client.get(f"/api/accounts/{target}/stats").json["totals"]["incoming"] == "30.00"


@pytest.mark.parametrize(("amount", "target_id", "status"), [
    ("101", 2, 409), ("0.005", 2, 400), ("10", 1, 400), ("5", 999, 404),
])
def test_failed_transfer_preserves_state(client, amount, target_id, status):
    source = add_account(client, add_customer(client), "100.00")
    add_account(client, add_customer(client, "Иван"))
    response = client.post("/api/transfers", json={
        "source_id": source, "target_id": target_id, "amount": amount,
    })
    assert response.status_code == status
    assert client.get(f"/api/accounts/{source}").json["balance"] == "100.00"
    assert client.get(f"/api/accounts/{source}/history").json["items"] == []


def test_concurrent_transfers_do_not_overspend(client):
    source = add_account(client, add_customer(client), "100.00")
    target = add_account(client, add_customer(client, "Иван"))
    barrier = Barrier(2)
    statuses = []

    def pay():
        with client.application.test_client() as thread_client:
            barrier.wait(timeout=10)
            statuses.append(thread_client.post("/api/transfers", json={
                "source_id": source, "target_id": target, "amount": "80",
            }).status_code)

    threads = [Thread(target=pay) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)
    assert sorted(statuses) == [201, 409]
    balances = [Decimal(client.get(f"/api/accounts/{i}").json["balance"]) for i in (source, target)]
    assert balances == [Decimal("20.00"), Decimal("80.00")]


def test_restart_keeps_history_and_dashboard_opens(client, database_url):
    account = add_account(client, add_customer(client), "10.00")
    deposit = client.post(f"/api/accounts/{account}/deposit", json={"amount": "0.01"})
    assert deposit.status_code == 201
    withdraw = client.post(f"/api/accounts/{account}/withdraw", json={"amount": "0.01"})
    assert withdraw.status_code == 201
    app = create_app(database_url)
    with app.test_client() as restarted:
        assert restarted.get(f"/api/accounts/{account}").json["balance"] == "10.00"
        assert len(restarted.get(f"/api/accounts/{account}/history").json["items"]) == 2
        assert "История операций" in restarted.get("/").get_data(as_text=True)
    app.extensions["bank_sessions"].kw["bind"].dispose()


def test_invalid_customer_validation(client):
    for payload in (None, [], {"name": " А "}, {"email": "bad"}):
        assert client.post("/api/customers", json=payload).status_code == 400
    assert client.get("/api/customers").json == []
