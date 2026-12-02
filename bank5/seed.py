"""Демонстрационные записи для пустой учебной базы."""
import os
from datetime import UTC, datetime, timedelta

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from bank5.models import Account, Customer, Operation


def seed(database_url):
    engine = create_engine(database_url)
    try:
        with Session(engine) as db, db.begin():
            if db.scalar(select(Customer.id).limit(1)) is not None:
                return False
            anna = Customer(name="Анна Смирнова")
            ivan = Customer(name="Иван Петров")
            db.add_all([anna, ivan])
            db.flush()
            first = Account(customer_id=anna.id, balance_cents=7000)
            second = Account(customer_id=ivan.id, balance_cents=3000)
            db.add_all([first, second])
            db.flush()
            time = datetime.now(UTC).replace(hour=10, minute=0, second=0, microsecond=0)
            db.add_all([
                Operation(kind="transfer", source_id=first.id, target_id=second.id,
                          amount_cents=2500, created_at=time - timedelta(days=1, hours=1)),
                Operation(kind="transfer", source_id=first.id, target_id=second.id,
                          amount_cents=500, created_at=time - timedelta(days=1)),
            ])
            return True
    finally:
        engine.dispose()


if __name__ == "__main__":
    created = seed(os.environ["DATABASE_URL"])
    print("Тестовые данные добавлены." if created else "В базе уже есть клиенты.")
