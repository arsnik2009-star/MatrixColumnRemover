from datetime import UTC, date, datetime, time
from decimal import Decimal
import re

import pandas as pd
from sqlalchemy import or_, select

from bank5.models import Account, Operation
from src.errors import AccountNotFoundError, InsufficientFundsError, InvalidIntegrationDataError

MAX_CENTS = 2 ** 63 - 1


def money(cents):
    return f"{Decimal(cents) / 100:.2f}"


def cents(raw, *, opening=False):
    if not isinstance(raw, str) or not re.fullmatch(r"[0-9]{1,17}(\.[0-9]{1,10})?", raw):
        raise InvalidIntegrationDataError("Сумма должна быть десятичной строкой")
    scaled = Decimal(raw) * 100
    if scaled > MAX_CENTS or scaled != scaled.to_integral_value() or (not opening and scaled == 0):
        raise InvalidIntegrationDataError("Проверьте диапазон и точность суммы до копейки")
    return int(scaled)


def operation_data(op):
    return {"id": op.id, "kind": op.kind, "source_id": op.source_id, "target_id": op.target_id,
            "amount": money(op.amount_cents),
            "created_at": op.created_at.astimezone(UTC).isoformat()}


def apply_operation(sessions, kind, source_id, target_id, amount):
    if source_id is not None and source_id == target_id:
        raise InvalidIntegrationDataError("Счета должны различаться")
    ids = {i for i in (source_id, target_id) if i is not None}
    with sessions.begin() as db:
        query = (select(Account).where(Account.id.in_(ids))
                 .order_by(Account.id).with_for_update())
        accounts = {row.id: row for row in db.scalars(query)}
        if accounts.keys() != ids:
            raise AccountNotFoundError("Счёт не найден")
        if source_id is not None:
            source = accounts[source_id]
            if source.balance_cents < amount:
                raise InsufficientFundsError("Недостаточно средств")
            source.balance_cents -= amount
        if target_id is not None:
            target = accounts[target_id]
            if target.balance_cents > MAX_CENTS - amount:
                raise InvalidIntegrationDataError(
                    "Остаток получателя выходит за допустимый диапазон"
                )
            target.balance_cents += amount
        op = Operation(kind=kind, source_id=source_id, target_id=target_id, amount_cents=amount)
        db.add(op)
        db.flush()
        return operation_data(op)


def parse_filters(args):
    sort = args.get("sort", "desc")
    if sort not in ("asc", "desc"):
        raise InvalidIntegrationDataError("Сортировка должна быть asc или desc")
    start, end = args.get("start"), args.get("end")
    try:
        start = date.fromisoformat(start) if start else None
        end = date.fromisoformat(end) if end else None
    except ValueError as error:
        raise InvalidIntegrationDataError(
            "Даты должны иметь формат ГГГГ-ММ-ДД"
        ) from error
    if start and end and start >= end:
        raise InvalidIntegrationDataError("Конец периода должен быть позже начала")
    return start, end, sort


def read_history(db, account_id, start, end, sort):
    if db.get(Account, account_id) is None:
        raise AccountNotFoundError("Счёт не найден")
    query = select(Operation).where(
        or_(Operation.source_id == account_id, Operation.target_id == account_id)
    )
    if start:
        query = query.where(Operation.created_at >= datetime.combine(start, time.min, tzinfo=UTC))
    if end:
        query = query.where(Operation.created_at < datetime.combine(end, time.min, tzinfo=UTC))
    order = (Operation.created_at, Operation.id)
    if sort == "desc":
        order = tuple(column.desc() for column in order)
    return list(db.scalars(query.order_by(*order)))


def summarize(operations, account_id):
    rows = [{"day": op.created_at.astimezone(UTC).date().isoformat(),
             "incoming": Decimal(op.amount_cents if op.target_id == account_id else 0),
             "outgoing": Decimal(op.amount_cents if op.source_id == account_id else 0)}
            for op in operations]
    if not rows:
        return {"totals": {"count": 0, "incoming": "0.00", "outgoing": "0.00"},
                "days": [], "busiest_day": None}
    frame = pd.DataFrame(rows)
    groups = frame.groupby("day", sort=True).agg(
        count=("incoming", "size"), incoming=("incoming", "sum"), outgoing=("outgoing", "sum")
    )
    days = [{"date": date, "count": int(row["count"]), "incoming": money(row["incoming"]),
             "outgoing": money(row["outgoing"])} for date, row in groups.iterrows()]
    return {"totals": {"count": len(rows), "incoming": money(sum(frame["incoming"])),
                       "outgoing": money(sum(frame["outgoing"]))},
            "days": days, "busiest_day": str(groups["count"].idxmax())}
