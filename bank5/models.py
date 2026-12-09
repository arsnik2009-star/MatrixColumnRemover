from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Identity, Index, String
from sqlalchemy import func, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Customer(Base):
    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    email: Mapped[str | None] = mapped_column(String(254))


class Account(Base):
    __tablename__ = "accounts"
    __table_args__ = (
        CheckConstraint("balance_cents >= 0", name="ck_nonnegative_balance"),
        Index("ix_accounts_customer", "customer_id"),
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"))
    balance_cents: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))


class Operation(Base):
    __tablename__ = "operations"
    __table_args__ = (
        CheckConstraint("amount_cents > 0", name="ck_positive_amount"),
        CheckConstraint(
            "(kind = 'transfer' AND source_id IS NOT NULL AND target_id IS NOT NULL "
            "AND source_id <> target_id) OR "
            "(kind = 'deposit' AND source_id IS NULL AND target_id IS NOT NULL) OR "
            "(kind = 'withdraw' AND source_id IS NOT NULL AND target_id IS NULL)",
            name="ck_operation_accounts",
        ),
        Index("ix_operations_source_time", "source_id", "created_at"),
        Index("ix_operations_target_time", "target_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    kind: Mapped[str] = mapped_column(String(8))
    source_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"))
    target_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"))
    amount_cents: Mapped[int] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CreditApplication(Base):
    __tablename__ = "credit_applications"
    __table_args__ = (
        CheckConstraint("monthly_income >= 0", name="ck_credit_income_nonnegative"),
        CheckConstraint("employment_months >= 0", name="ck_credit_months_nonnegative"),
        Index("ix_credit_applications_customer", "customer_id"),
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id", ondelete="CASCADE"))
    monthly_income: Mapped[int] = mapped_column(BigInteger)
    employment_months: Mapped[int]
