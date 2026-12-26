from __future__ import annotations

import uuid
from datetime import datetime, time
from decimal import Decimal

from sqlalchemy import (
    BigInteger, Boolean, CheckConstraint, DateTime, Float, ForeignKey, Identity, Index, Integer, Numeric, String, Text, Time,
    UniqueConstraint, func, text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base

Money = Numeric(10, 2)
DIETS = ("veg", "jain", "eggetarian", "nonveg")
DISH_DIETS = ("jain", "veg", "egg", "nonveg")
ORDER_FLOW = ("PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED")
ORDER_STATUSES = ORDER_FLOW + ("CANCELLED",)


def _in(col: str, values) -> str:
    return f"{col} IN ({', '.join(repr(v) for v in values)})"


def pk():
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


PUBLIC_IDS = ("official", "demo")


def public_id(row) -> str:
    """The id clients see. The challenge dataset's own ids (R001, D0001) are kept; anything else uses its UUID."""
    return row.external_id if row.source in PUBLIC_IDS else str(row.id)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class User(TimestampMixin, Base):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = pk()
    email: Mapped[str] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str | None] = mapped_column(String(255))
    is_eval: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))

    profile: Mapped["UserProfile"] = relationship(back_populates="user", uselist=False, cascade="all, delete-orphan")
    dietary: Mapped["DietaryPreference"] = relationship(uselist=False, cascade="all, delete-orphan")
    allergens: Mapped[list["Allergen"]] = relationship(secondary="user_allergens", order_by="Allergen.code")
    addresses: Mapped[list["Address"]] = relationship(cascade="all, delete-orphan", order_by="Address.created_at")


class AccessToken(Base):
    __tablename__ = "access_tokens"
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    kind: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (CheckConstraint(_in("kind", ("web", "mcp", "eval")), name="ck_token_kind"),)


class UserProfile(TimestampMixin, Base):
    __tablename__ = "user_profiles"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    full_name: Mapped[str] = mapped_column(String(120), default="")
    phone: Mapped[str | None] = mapped_column(String(20))
    city: Mapped[str] = mapped_column(String(80), default="Hyderabad")
    default_budget: Mapped[Decimal | None] = mapped_column(Money)
    user: Mapped[User] = relationship(back_populates="profile")
    __table_args__ = (CheckConstraint("default_budget IS NULL OR default_budget > 0", name="ck_profile_budget"),)


class Address(TimestampMixin, Base):
    __tablename__ = "addresses"
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    label: Mapped[str] = mapped_column(String(40), default="Home")
    line1: Mapped[str] = mapped_column(String(200))
    area: Mapped[str] = mapped_column(String(120), default="")
    city: Mapped[str] = mapped_column(String(80))
    pincode: Mapped[str | None] = mapped_column(String(10))
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    __table_args__ = (
        Index("uq_address_default", "user_id", unique=True, postgresql_where=text("is_default")),)


class DietaryPreference(TimestampMixin, Base):
    __tablename__ = "dietary_preferences"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    diet: Mapped[str] = mapped_column(String(16), default="nonveg")
    spice_preference: Mapped[int | None] = mapped_column(Integer)
    __table_args__ = (
        CheckConstraint(_in("diet", DIETS), name="ck_diet"),
        CheckConstraint("spice_preference BETWEEN 0 AND 3", name="ck_spice_pref"),)


class Allergen(Base):
    __tablename__ = "allergens"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(60), unique=True)
    name: Mapped[str] = mapped_column(String(80))


class UserAllergen(Base):
    __tablename__ = "user_allergens"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    allergen_id: Mapped[int] = mapped_column(ForeignKey("allergens.id", ondelete="RESTRICT"), primary_key=True)


class Cuisine(Base):
    __tablename__ = "cuisines"
    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    name: Mapped[str] = mapped_column(String(80))


class RestaurantCuisine(Base):
    __tablename__ = "restaurant_cuisines"
    restaurant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("restaurants.id", ondelete="CASCADE"), primary_key=True)
    cuisine_id: Mapped[int] = mapped_column(ForeignKey("cuisines.id", ondelete="RESTRICT"), primary_key=True, index=True)


class Restaurant(TimestampMixin, Base):
    __tablename__ = "restaurants"
    id: Mapped[uuid.UUID] = pk()
    source: Mapped[str] = mapped_column(String(40))  # "official" or "dev_seed"
    external_id: Mapped[str] = mapped_column(String(80))
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    city: Mapped[str] = mapped_column(String(80))
    area: Mapped[str] = mapped_column(String(120), default="")
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    fixed_distance_km: Mapped[float | None] = mapped_column(Float)
    rating: Mapped[Decimal | None] = mapped_column(Numeric(3, 2))
    rating_count: Mapped[int] = mapped_column(Integer, default=0)
    price_for_two: Mapped[Decimal | None] = mapped_column(Money)
    price_band: Mapped[int | None] = mapped_column(Integer)  # 1 cheapest .. 4, when the dataset publishes a band instead of a price
    is_pure_veg: Mapped[bool] = mapped_column(Boolean, default=False)
    accepting_orders: Mapped[bool] = mapped_column(Boolean, default=True)
    opens_at: Mapped[time | None] = mapped_column(Time)
    closes_at: Mapped[time | None] = mapped_column(Time)
    prep_minutes: Mapped[int] = mapped_column(Integer, default=20)

    cuisines: Mapped[list[Cuisine]] = relationship(secondary="restaurant_cuisines", order_by="Cuisine.name")
    dishes: Mapped[list["Dish"]] = relationship(back_populates="restaurant", cascade="all, delete-orphan")
    __table_args__ = (
        UniqueConstraint("source", "external_id", name="uq_restaurant_source"),
        Index("ix_restaurant_city_rating", func.lower(city), "rating"),
        CheckConstraint("rating BETWEEN 0 AND 5", name="ck_rating"),
        CheckConstraint("prep_minutes BETWEEN 0 AND 240", name="ck_prep"),
        CheckConstraint("price_band BETWEEN 1 AND 4", name="ck_price_band"),)

    @property
    def public_id(self) -> str:
        return public_id(self)


class Dish(TimestampMixin, Base):
    __tablename__ = "dishes"
    id: Mapped[uuid.UUID] = pk()
    restaurant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("restaurants.id", ondelete="CASCADE"))
    source: Mapped[str] = mapped_column(String(40))
    external_id: Mapped[str] = mapped_column(String(80))
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    category: Mapped[str] = mapped_column(String(80), default="")
    price: Mapped[Decimal] = mapped_column(Money)
    diet_type: Mapped[str | None] = mapped_column(String(16))  # NULL = dataset did not say
    spice_level: Mapped[int | None] = mapped_column(Integer)  # 0 none .. 3 hot
    prep_minutes: Mapped[int | None] = mapped_column(Integer)
    rating: Mapped[Decimal | None] = mapped_column(Numeric(3, 2))
    is_available: Mapped[bool] = mapped_column(Boolean, default=True)
    allergens_known: Mapped[bool] = mapped_column(Boolean, default=False)
    # [{code, name, type: one|many, choices: [{code, name, price, allergens?, diet_type?}]}]
    options: Mapped[list[dict]] = mapped_column(JSONB, default=list, server_default="[]")

    restaurant: Mapped[Restaurant] = relationship(back_populates="dishes")
    allergens: Mapped[list[Allergen]] = relationship(secondary="dish_allergens", order_by="Allergen.code")
    __table_args__ = (
        UniqueConstraint("source", "external_id", name="uq_dish_source"),
        Index("ix_dish_restaurant_category", "restaurant_id", "category"),
        Index("ix_dish_search", "is_available", "diet_type", "price"),
        Index("ix_dish_name", func.lower(name)),
        CheckConstraint("price > 0", name="ck_dish_price"),
        CheckConstraint(_in("diet_type", DISH_DIETS), name="ck_dish_diet"),
        CheckConstraint("spice_level BETWEEN 0 AND 3", name="ck_dish_spice"),)

    @property
    def public_id(self) -> str:
        return public_id(self)


class DishAllergen(Base):
    __tablename__ = "dish_allergens"
    dish_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dishes.id", ondelete="CASCADE"), primary_key=True)
    allergen_id: Mapped[int] = mapped_column(ForeignKey("allergens.id", ondelete="RESTRICT"), primary_key=True, index=True)


class Cart(TimestampMixin, Base):
    """One live cart per user. `version` grows on every change so an old preview can never match again."""
    __tablename__ = "carts"
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    restaurant_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("restaurants.id", ondelete="SET NULL"))
    version: Mapped[int] = mapped_column(Integer, default=1)
    # Extra limits stated for this order only. They can tighten the profile, never loosen it.
    session_diet: Mapped[str | None] = mapped_column(String(16))
    session_allergens: Mapped[list[str]] = mapped_column(ARRAY(String(60)), default=list, server_default="{}")
    session_budget: Mapped[Decimal | None] = mapped_column(Money)

    restaurant: Mapped[Restaurant | None] = relationship()
    items: Mapped[list["CartItem"]] = relationship(cascade="all, delete-orphan", order_by="CartItem.created_at")
    __table_args__ = (CheckConstraint(_in("session_diet", DIETS), name="ck_cart_diet"),)


class CartItem(TimestampMixin, Base):
    __tablename__ = "cart_items"
    id: Mapped[uuid.UUID] = pk()
    cart_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("carts.id", ondelete="CASCADE"))
    dish_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dishes.id", ondelete="CASCADE"), index=True)
    quantity: Mapped[int] = mapped_column(Integer)
    options: Mapped[list[str]] = mapped_column(ARRAY(String(60)), default=list, server_default="{}")
    options_key: Mapped[str] = mapped_column(String(400), default="", server_default="")
    dish: Mapped[Dish] = relationship()
    __table_args__ = (
        UniqueConstraint("cart_id", "dish_id", "options_key", name="uq_cart_dish"),
        CheckConstraint("quantity BETWEEN 1 AND 20", name="ck_cart_qty"),)


class OrderConfirmation(Base):
    __tablename__ = "order_confirmations"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    cart_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("carts.id", ondelete="CASCADE"))
    cart_hash: Mapped[str] = mapped_column(String(64))
    total: Mapped[Decimal] = mapped_column(Money)
    budget: Mapped[Decimal | None] = mapped_column(Money)
    needs_budget_approval: Mapped[bool] = mapped_column(Boolean, default=False)
    needs_high_value_approval: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Order(TimestampMixin, Base):
    __tablename__ = "orders"
    id: Mapped[uuid.UUID] = pk()
    code: Mapped[str] = mapped_column(String(16), unique=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    restaurant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("restaurants.id", ondelete="RESTRICT"), index=True)
    # Unique: the database itself guarantees one confirmation can create at most one order.
    confirmation_id: Mapped[str] = mapped_column(ForeignKey("order_confirmations.id", ondelete="CASCADE"), unique=True)
    status: Mapped[str] = mapped_column(String(20), default="PLACED")
    subtotal: Mapped[Decimal] = mapped_column(Money)
    packaging_fee: Mapped[Decimal] = mapped_column(Money)
    delivery_fee: Mapped[Decimal] = mapped_column(Money)
    tax: Mapped[Decimal] = mapped_column(Money)
    total: Mapped[Decimal] = mapped_column(Money)
    prep_minutes: Mapped[int] = mapped_column(Integer)
    eta_minutes: Mapped[int] = mapped_column(Integer)
    distance_km: Mapped[float] = mapped_column(Float)
    delivery_address: Mapped[dict] = mapped_column(JSONB)
    payment_method: Mapped[str] = mapped_column(String(32), default="CASH_ON_DELIVERY_SIMULATED")
    simulation_speed: Mapped[float] = mapped_column(Float)
    placed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    cancel_reason: Mapped[str | None] = mapped_column(String(300))

    restaurant: Mapped[Restaurant] = relationship()
    items: Mapped[list["OrderItem"]] = relationship(cascade="all, delete-orphan", order_by="OrderItem.position")
    events: Mapped[list["OrderStatusEvent"]] = relationship(
        cascade="all, delete-orphan", order_by="OrderStatusEvent.occurred_at")
    __table_args__ = (
        Index("ix_order_user_placed", "user_id", "placed_at"),
        Index("ix_order_active", "status", postgresql_where=text("status NOT IN ('DELIVERED','CANCELLED')")),
        CheckConstraint(_in("status", ORDER_STATUSES), name="ck_order_status"),
        CheckConstraint("total >= 0", name="ck_order_total"),)


class OrderItem(Base):
    __tablename__ = "order_items"
    id: Mapped[uuid.UUID] = pk()
    order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), index=True)
    dish_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("dishes.id", ondelete="SET NULL"))
    position: Mapped[int] = mapped_column(Integer)
    dish_name: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(80), default="")
    diet_type: Mapped[str | None] = mapped_column(String(16))
    unit_price: Mapped[Decimal] = mapped_column(Money)
    quantity: Mapped[int] = mapped_column(Integer)
    options: Mapped[list[dict]] = mapped_column(JSONB, default=list, server_default="[]")  # as bought: code, name, price
    dish: Mapped[Dish | None] = relationship()
    line_total: Mapped[Decimal] = mapped_column(Money)


class OrderStatusEvent(Base):
    __tablename__ = "order_status_events"
    id: Mapped[uuid.UUID] = pk()
    order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(20))
    note: Mapped[str] = mapped_column(String(300), default="")
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        UniqueConstraint("order_id", "status", name="uq_order_status"),
        CheckConstraint(_in("status", ORDER_STATUSES), name="ck_event_status"),)


class Favourite(Base):
    __tablename__ = "favourites"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    dish_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dishes.id", ondelete="CASCADE"), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DishView(Base):
    __tablename__ = "dish_views"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    dish_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dishes.id", ondelete="CASCADE"), primary_key=True)
    viewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class FavouriteRestaurant(Base):
    __tablename__ = "favourite_restaurants"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    restaurant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("restaurants.id", ondelete="CASCADE"), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class RecentSearch(Base):
    __tablename__ = "recent_searches"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    text: Mapped[str] = mapped_column(String(80), primary_key=True)
    searched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ToolRun(Base):
    """One tool execution by the in-app Genie or an MCP client. Deliberately not linked to a user."""
    __tablename__ = "tool_runs"
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    source: Mapped[str] = mapped_column(String(8))
    tool: Mapped[str] = mapped_column(String(40))
    ok: Mapped[bool] = mapped_column(Boolean)
    error_code: Mapped[str | None] = mapped_column(String(40))
    ms: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    __table_args__ = (CheckConstraint(_in("source", ("mcp", "agent")), name="ck_tool_run_source"),)


class Conversation(TimestampMixin, Base):
    __tablename__ = "conversations"
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(120), default="New wish")
    context: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")


class ConversationMessage(Base):
    __tablename__ = "conversation_messages"
    id: Mapped[uuid.UUID] = pk()
    conversation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"))
    seq: Mapped[int] = mapped_column(Integer)
    role: Mapped[str] = mapped_column(String(16))
    content: Mapped[str] = mapped_column(Text, default="")
    payload: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        UniqueConstraint("conversation_id", "seq", name="uq_message_seq"),
        CheckConstraint(_in("role", ("user", "assistant", "tool")), name="ck_message_role"),)
