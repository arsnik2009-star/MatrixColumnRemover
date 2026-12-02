import os
import re

from flask import Flask, jsonify, render_template, request, url_for
from sqlalchemy import create_engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from bank5.models import Account, Customer
from bank5.services import (
    apply_operation, cents, money, operation_data, parse_filters, read_history, summarize,
)
from src.errors import AccountNotFoundError, IntegrationError, InvalidIntegrationDataError


def payload():
    if not request.is_json:
        raise InvalidIntegrationDataError("Требуется объект JSON")
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise InvalidIntegrationDataError("Требуется объект JSON")
    return data


def customer_fields(data):
    name = data.get("name")
    email = data.get("email")
    if not isinstance(name, str) or not 2 <= len(name.strip()) <= 80:
        raise InvalidIntegrationDataError("Имя должно содержать от 2 до 80 символов")
    if email is not None and (
        not isinstance(email, str) or len(email) > 254
        or re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email) is None
    ):
        raise InvalidIntegrationDataError("Некорректный адрес электронной почты")
    return {"name": name.strip(), "email": email}


def identifier(value):
    if type(value) is not int or not 1 <= value <= 2 ** 31 - 1:
        raise InvalidIntegrationDataError("Нужен положительный целочисленный ID")
    return value


def customer_data(row):
    return {"id": row.id, "name": row.name, "email": row.email}


def account_data(row, name):
    return {"id": row.id, "customer_id": row.customer_id, "owner": name,
            "balance": money(row.balance_cents)}


def create_app(database_url=None):
    app = Flask(__name__)
    app.json.ensure_ascii = False
    engine = create_engine(database_url or os.environ["DATABASE_URL"], pool_pre_ping=True)
    sessions = sessionmaker(bind=engine, expire_on_commit=False)
    app.extensions["bank_sessions"] = sessions

    @app.errorhandler(IntegrationError)
    def domain_error(error):
        return jsonify(error=error.code, message=str(error)), error.status_code

    @app.get("/")
    def dashboard():
        return render_template("dashboard.html")

    @app.get("/docs")
    def swagger():
        return render_template("swagger.html", specification=url_for("static", filename="api.json"))

    @app.get("/api/customers")
    def customers():
        with sessions() as db:
            return jsonify([customer_data(row) for row in db.scalars(
                select(Customer).order_by(Customer.id)
            )])

    @app.post("/api/customers")
    def add_customer():
        values = customer_fields(payload())
        with sessions.begin() as db:
            row = Customer(**values)
            db.add(row)
            db.flush()
            return jsonify(customer_data(row)), 201, {"Location": url_for("customer", id=row.id)}

    @app.route("/api/customers/<int:id>", methods=["GET", "PUT", "DELETE"])
    def customer(id):
        try:
            with sessions.begin() as db:
                row = db.get(Customer, identifier(id))
                if row is None:
                    return jsonify(error="customer_not_found", message="Клиент не найден"), 404
                if request.method == "DELETE":
                    db.delete(row)
                    return "", 204
                if request.method == "PUT":
                    values = customer_fields(payload())
                    row.name, row.email = values["name"], values["email"]
                return jsonify(customer_data(row))
        except IntegrityError:
            return jsonify(error="customer_has_accounts", message="У клиента есть счета"), 409

    @app.get("/api/accounts")
    def accounts():
        with sessions() as db:
            query = select(Account, Customer.name).join(Customer).order_by(Account.id)
            return jsonify([account_data(row, name) for row, name in db.execute(query)])

    @app.get("/api/accounts/<int:id>")
    def account(id):
        with sessions() as db:
            query = (select(Account, Customer.name).join(Customer)
                     .where(Account.id == identifier(id)))
            result = db.execute(query).one_or_none()
            if result is None:
                raise AccountNotFoundError("Счёт не найден")
            return jsonify(account_data(*result))

    @app.post("/api/accounts")
    def add_account():
        data = payload()
        customer_id = identifier(data.get("customer_id"))
        amount = cents(data.get("opening_balance", "0"), opening=True)
        with sessions.begin() as db:
            owner = db.get(Customer, customer_id)
            if owner is None:
                return jsonify(error="customer_not_found", message="Клиент не найден"), 404
            row = Account(customer_id=customer_id, balance_cents=amount)
            db.add(row)
            try:
                db.flush()
            except IntegrityError as error:
                # The customer may have been deleted after we read it.
                raise AccountNotFoundError("Клиент не найден") from error
            return jsonify(account_data(row, owner.name)), 201

    @app.post("/api/transfers")
    def transfer():
        data = payload()
        source, target = identifier(data.get("source_id")), identifier(data.get("target_id"))
        return jsonify(apply_operation(sessions, "transfer", source, target,
                                       cents(data.get("amount")))), 201

    @app.post("/api/accounts/<int:id>/<any(deposit,withdraw):kind>")
    def change_balance(id, kind):
        account_id = identifier(id)
        source, target = (None, account_id) if kind == "deposit" else (account_id, None)
        return jsonify(apply_operation(sessions, kind, source, target,
                                       cents(payload().get("amount")))), 201

    @app.get("/api/accounts/<int:id>/<any(history,stats):view>")
    def history(id, view):
        account_id = identifier(id)
        filters = parse_filters(request.args)
        with sessions() as db:
            operations = read_history(db, account_id, *filters)
            if view == "stats":
                return jsonify(summarize(operations, account_id))
            return jsonify(items=[operation_data(op) for op in operations])

    return app
