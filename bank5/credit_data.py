"""Чтение и запись учебных заявок в банковской БД."""
import os

from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from bank5.models import CreditApplication, Customer


def database_engine(url):
    url = url or os.environ.get("DATABASE_URL")
    if not url:
        raise ValueError("Укажи подключение в DATABASE_URL.")
    try:
        return create_engine(url)
    except SQLAlchemyError as exc:
        raise ValueError("Проверь строку подключения DATABASE_URL.") from exc


def validate_id(value):
    if type(value) is not int or not 1 <= value <= 2**31 - 1:
        raise ValueError("ID должен быть положительным целым числом.")


def create_application(customer_id, income, months, url=None):
    validate_id(customer_id)
    engine = database_engine(url)
    try:
        with Session(engine) as db, db.begin():
            if db.get(Customer, customer_id) is None:
                raise ValueError("Клиент не найден.")
            row = CreditApplication(customer_id=customer_id, monthly_income=income,
                                    employment_months=months)
            db.add(row)
            db.flush()
            return row.id
    except SQLAlchemyError as exc:
        raise ValueError("Не удалось записать заявку. Проверь подключение и данные.") from exc
    finally:
        engine.dispose()


def read_application(application_id, url=None):
    validate_id(application_id)
    engine = database_engine(url)
    try:
        with Session(engine) as db:
            row = db.get(CreditApplication, application_id)
            if row is None:
                raise ValueError("Заявка не найдена.")
            return row.monthly_income, row.employment_months
    except SQLAlchemyError as exc:
        raise ValueError("Не удалось прочитать заявку. Проверь подключение и миграции.") from exc
    finally:
        engine.dispose()
