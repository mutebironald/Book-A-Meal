"""Database models.

Users are either customers or caterers. Caterers own meals and publish a weekly
menu (a set of meals per weekday). Customers order from today's menu; one order
is created per caterer, with a snapshot of each meal's name and price.
"""
from datetime import UTC, datetime

from sqlalchemy import CheckConstraint, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from werkzeug.security import check_password_hash, generate_password_hash

from .extensions import db

DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
ROLES = ("customer", "caterer")

# Allowed order status transitions, by who may perform them.
ORDER_STATUSES = ("pending", "preparing", "ready", "completed", "cancelled")
CATERER_TRANSITIONS = {
    "pending": {"preparing", "cancelled"},
    "preparing": {"ready", "cancelled"},
    "ready": {"completed"},
}
CUSTOMER_TRANSITIONS = {"pending": {"cancelled"}}


def utcnow():
    """Naive UTC now. Honours app.config["CLOCK"] so tests can freeze time."""
    from flask import current_app, has_app_context
    clock = current_app.config.get("CLOCK") if has_app_context() else None
    now = clock() if clock else datetime.now(UTC)
    return now.astimezone(UTC).replace(tzinfo=None)


def iso(dt):
    return dt.replace(tzinfo=UTC).isoformat().replace("+00:00", "Z") if dt else None


class User(db.Model):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("role in ('customer', 'caterer')", name="ck_user_role"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(16), default="customer")
    restaurant: Mapped[str | None] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)

    meals: Mapped[list["Meal"]] = relationship(back_populates="caterer", cascade="all, delete-orphan")

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    @property
    def is_caterer(self):
        return self.role == "caterer"

    def to_dict(self):
        data = {"id": self.id, "name": self.name, "email": self.email, "role": self.role,
                "created_at": iso(self.created_at)}
        if self.is_caterer:
            data["restaurant"] = self.restaurant
        return data


class Meal(db.Model):
    __tablename__ = "meals"
    __table_args__ = (
        UniqueConstraint("caterer_id", "name", name="uq_meal_caterer_name"),
        CheckConstraint("price > 0", name="ck_meal_price_positive"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    caterer_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    description: Mapped[str] = mapped_column(Text, default="")
    price: Mapped[int] = mapped_column()  # whole UGX
    image_url: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)

    caterer: Mapped[User] = relationship(back_populates="meals")
    menu_items: Mapped[list["MenuItem"]] = relationship(back_populates="meal", cascade="all, delete-orphan")

    def to_dict(self):
        return {"id": self.id, "name": self.name, "description": self.description,
                "price": self.price, "image_url": self.image_url,
                "created_at": iso(self.created_at)}


class MenuItem(db.Model):
    """A meal offered on a given weekday."""
    __tablename__ = "menu_items"
    __table_args__ = (UniqueConstraint("meal_id", "day", name="uq_menu_meal_day"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    meal_id: Mapped[int] = mapped_column(ForeignKey("meals.id", ondelete="CASCADE"), index=True)
    day: Mapped[str] = mapped_column(String(9), index=True)

    meal: Mapped[Meal] = relationship(back_populates="menu_items")

    def to_dict(self, include_caterer=True):
        data = {"id": self.id, "day": self.day, "meal": self.meal.to_dict()}
        if include_caterer:
            caterer = self.meal.caterer
            data["caterer"] = {"id": caterer.id, "restaurant": caterer.restaurant}
        return data


class Order(db.Model):
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    caterer_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    note: Mapped[str] = mapped_column(String(280), default="")
    total: Mapped[int] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)

    customer: Mapped[User] = relationship(foreign_keys=[customer_id])
    caterer: Mapped[User] = relationship(foreign_keys=[caterer_id])
    items: Mapped[list["OrderItem"]] = relationship(back_populates="order", cascade="all, delete-orphan")

    def to_dict(self):
        return {
            "id": self.id,
            "status": self.status,
            "note": self.note,
            "total": self.total,
            "created_at": iso(self.created_at),
            "updated_at": iso(self.updated_at),
            "customer": {"id": self.customer.id, "name": self.customer.name},
            "caterer": {"id": self.caterer.id, "restaurant": self.caterer.restaurant},
            "items": [item.to_dict() for item in self.items],
        }


class OrderItem(db.Model):
    __tablename__ = "order_items"
    __table_args__ = (CheckConstraint("quantity > 0", name="ck_item_quantity_positive"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), index=True)
    # Kept nullable so history survives a caterer deleting the meal.
    meal_id: Mapped[int | None] = mapped_column(ForeignKey("meals.id", ondelete="SET NULL"))
    meal_name: Mapped[str] = mapped_column(String(80))
    unit_price: Mapped[int] = mapped_column()
    quantity: Mapped[int] = mapped_column()

    order: Mapped[Order] = relationship(back_populates="items")

    def to_dict(self):
        return {"meal_id": self.meal_id, "name": self.meal_name, "unit_price": self.unit_price,
                "quantity": self.quantity, "subtotal": self.unit_price * self.quantity}
