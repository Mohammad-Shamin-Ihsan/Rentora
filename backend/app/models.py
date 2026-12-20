"""
ORM models for every table Rentora's backend uses. This is the schema's
single source of truth going forward — db_init.py's hand-written
CREATE TABLE statements are replaced by Base.metadata.create_all() driven
from these classes, so the schema is never defined in two places that can
drift apart.

Column types and constraints mirror exactly what db_init.py already created
(which is more current than sql/schema.sql — e.g. products.seller_id and the
wider waiting_lists status set only exist in db_init.py). No business logic
lives here; these are just typed table definitions and relationships.
"""
import uuid
from datetime import date, datetime, timezone
from sqlalchemy import (
    Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index,
    Integer, Numeric, String, Text, UniqueConstraint, text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Category(Base):
    __tablename__ = "categories"

    id:          Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    name:        Mapped[str]       = mapped_column(String(255), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)


class Profile(Base):
    __tablename__ = "profiles"

    id:            Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    full_name:      Mapped[str]       = mapped_column(String(255), nullable=False)
    email:          Mapped[str]       = mapped_column(String(255), unique=True, nullable=False)
    password_hash:  Mapped[str]       = mapped_column(String(255), nullable=False)
    role:           Mapped[str]       = mapped_column(String(50), nullable=False, server_default=text("'customer'"))
    phone_number:   Mapped[str | None] = mapped_column(String(50), nullable=True)
    created_at:     Mapped[datetime]  = mapped_column(DateTime(timezone=True), server_default=text("now()"))

    __table_args__ = (
        CheckConstraint(
            "role IN ('customer', 'seller', 'admin', 'warehouse_staff', 'cargo_manager')",
            name="profiles_role_check",
        ),
    )


class Product(Base):
    __tablename__ = "products"

    id:                        Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    seller_id:                  Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True)
    title:                      Mapped[str]       = mapped_column(String(255), nullable=False)
    brand:                      Mapped[str | None] = mapped_column(String(255), nullable=True)
    description:                Mapped[str | None] = mapped_column(Text, nullable=True)
    category_id:                 Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("categories.id", ondelete="SET NULL"), nullable=True)
    rental_price_per_day:        Mapped[float]     = mapped_column(Numeric(10, 2), nullable=False)
    security_deposit:            Mapped[float]     = mapped_column(Numeric(10, 2), nullable=False)
    condition:                   Mapped[str | None] = mapped_column(String(50), server_default=text("'good'"))
    status:                      Mapped[str]       = mapped_column(String(50), nullable=False, server_default=text("'available'"))
    average_rating:               Mapped[float | None] = mapped_column(Numeric(3, 2), server_default=text("0.00"))
    review_count:                 Mapped[int | None]   = mapped_column(Integer, server_default=text("0"))
    images:                       Mapped[list[str]]    = mapped_column(ARRAY(Text), server_default=text("'{}'"))
    technical_specifications:     Mapped[dict]         = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    created_at:                   Mapped[datetime]      = mapped_column(DateTime(timezone=True), server_default=text("now()"))

    category: Mapped["Category | None"] = relationship()
    seller:   Mapped["Profile | None"]   = relationship()

    __table_args__ = (
        CheckConstraint("status IN ('available', 'booked', 'maintenance', 'unavailable')", name="products_status_check"),
        Index("idx_products_category_id", "category_id"),
        Index("idx_products_status", "status"),
        Index("idx_products_seller_id", "seller_id"),
    )


class ProductAvailability(Base):
    __tablename__ = "product_availability"

    id:         Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    product_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    start_date: Mapped[date]      = mapped_column(Date, nullable=False)
    end_date:   Mapped[date]      = mapped_column(Date, nullable=False)
    status:     Mapped[str]       = mapped_column(String(50), nullable=False)

    __table_args__ = (
        CheckConstraint("status IN ('maintenance', 'unavailable')", name="product_availability_status_check"),
        Index("idx_product_availability_product_id", "product_id"),
    )


class Booking(Base):
    __tablename__ = "bookings"

    id:                Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    product_id:         Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    customer_id:        Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False)
    start_date:          Mapped[date]      = mapped_column(Date, nullable=False)
    end_date:            Mapped[date]      = mapped_column(Date, nullable=False)
    total_rental_fee:    Mapped[float]     = mapped_column(Numeric(10, 2), nullable=False)
    tax:                 Mapped[float]     = mapped_column(Numeric(10, 2), nullable=False)
    security_deposit:    Mapped[float]     = mapped_column(Numeric(10, 2), nullable=False)
    total_amount:        Mapped[float]     = mapped_column(Numeric(10, 2), nullable=False)
    status:              Mapped[str]       = mapped_column(String(50), nullable=False, server_default=text("'pending'"))
    created_at:           Mapped[datetime]  = mapped_column(DateTime(timezone=True), server_default=text("now()"))

    product:  Mapped["Product"] = relationship()
    customer: Mapped["Profile"] = relationship()

    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'confirmed', 'active', 'late', 'completed', 'cancelled')",
            name="bookings_status_check",
        ),
        Index("idx_bookings_product_id", "product_id"),
        Index("idx_bookings_customer_id", "customer_id"),
        Index("idx_bookings_status", "status"),
    )


class Payment(Base):
    __tablename__ = "payments"

    id:                     Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    booking_id:              Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False)
    amount:                  Mapped[float]     = mapped_column(Numeric(10, 2), nullable=False)
    type:                    Mapped[str]       = mapped_column(String(50), nullable=False)
    status:                  Mapped[str]       = mapped_column(String(50), nullable=False)
    transaction_reference:    Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at:               Mapped[datetime]  = mapped_column(DateTime(timezone=True), server_default=text("now()"))

    booking: Mapped["Booking"] = relationship()

    __table_args__ = (
        CheckConstraint(
            "type IN ('rental_fee', 'security_deposit', 'import_fee', 'late_fee', 'damage_penalty', 'refund')",
            name="payments_type_check",
        ),
        CheckConstraint("status IN ('completed', 'escrow', 'refunded')", name="payments_status_check"),
        Index("idx_payments_booking_id", "booking_id"),
    )


class Review(Base):
    __tablename__ = "reviews"

    id:           Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    product_id:    Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    customer_id:    Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False)
    booking_id:     Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("bookings.id", ondelete="CASCADE"), unique=True, nullable=False)
    rating:         Mapped[int]       = mapped_column(Integer, nullable=False)
    review_text:     Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at:      Mapped[datetime]  = mapped_column(DateTime(timezone=True), server_default=text("now()"))
    # touched by the existing fn_reviews_set_updated_at DB trigger (see db_init.py), not by the ORM
    updated_at:      Mapped[datetime]  = mapped_column(DateTime(timezone=True), server_default=text("now()"))

    product:  Mapped["Product"] = relationship()
    customer: Mapped["Profile"] = relationship()
    booking:  Mapped["Booking"] = relationship()

    __table_args__ = (
        CheckConstraint("rating BETWEEN 1 AND 5", name="reviews_rating_check"),
        Index("idx_reviews_product_id", "product_id"),
        Index("idx_reviews_customer_id", "customer_id"),
    )


class WaitingListEntry(Base):
    __tablename__ = "waiting_lists"

    id:          Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    product_id:   Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    customer_id:   Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False)
    status:        Mapped[str]       = mapped_column(String(50), nullable=False, server_default=text("'waiting'"))
    joined_at:      Mapped[datetime]  = mapped_column(DateTime(timezone=True), server_default=text("now()"))

    product:  Mapped["Product"] = relationship()
    customer: Mapped["Profile"] = relationship()

    __table_args__ = (
        CheckConstraint("status IN ('waiting', 'notified', 'fulfilled', 'expired')", name="waiting_lists_status_check"),
        Index("idx_waiting_lists_product_id", "product_id"),
        Index("idx_waiting_lists_status", "status"),
    )


class Notification(Base):
    __tablename__ = "notifications"

    id:         Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id:     Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False)
    title:        Mapped[str]       = mapped_column(String(255), nullable=False)
    message:      Mapped[str]       = mapped_column(Text, nullable=False)
    is_read:       Mapped[bool]      = mapped_column(Boolean, nullable=False, server_default=text("false"))
    created_at:    Mapped[datetime]  = mapped_column(DateTime(timezone=True), server_default=text("now()"))

    __table_args__ = (
        Index("idx_notifications_user_id", "user_id"),
        Index("idx_notifications_is_read", "is_read"),
    )


class ImportRequest(Base):
    __tablename__ = "import_requests"

    id:                               Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    customer_id:                       Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False)
    product_name:                      Mapped[str]       = mapped_column(String(255), nullable=False)
    product_description:                Mapped[str | None] = mapped_column(Text, nullable=True)
    preferred_rental_duration_days:      Mapped[int]       = mapped_column(Integer, nullable=False)
    estimated_budget:                    Mapped[float]     = mapped_column(Numeric(10, 2), nullable=False)
    additional_requirements:             Mapped[str | None] = mapped_column(Text, nullable=True)
    status:                              Mapped[str]       = mapped_column(String(50), nullable=False, server_default=text("'pending'"))
    admin_notes:                          Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at:                           Mapped[datetime]  = mapped_column(DateTime(timezone=True), server_default=text("now()"))

    customer: Mapped["Profile"] = relationship()

    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'more_info_needed', 'completed')",
            name="import_requests_status_check",
        ),
        Index("idx_import_requests_customer_id", "customer_id"),
        Index("idx_import_requests_status", "status"),
    )


class CargoShipment(Base):
    __tablename__ = "cargo_shipments"

    id:                 Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    import_request_id:   Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("import_requests.id", ondelete="CASCADE"), nullable=False)
    status:               Mapped[str]       = mapped_column(String(50), nullable=False, server_default=text("'purchased'"))
    tracking_notes:        Mapped[str | None] = mapped_column(Text, nullable=True)
    cargo_manager_id:      Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True)
    created_at:             Mapped[datetime]  = mapped_column(DateTime(timezone=True), server_default=text("now()"))
    # touched by the existing fn_cargo_shipments_set_updated_at DB trigger (see db_init.py), not by the ORM
    updated_at:             Mapped[datetime]  = mapped_column(DateTime(timezone=True), server_default=text("now()"))

    import_request: Mapped["ImportRequest"] = relationship()
    cargo_manager:   Mapped["Profile | None"] = relationship()

    __table_args__ = (
        CheckConstraint(
            "status IN ('purchased', 'in_transit', 'customs_cleared', 'arrived')",
            name="cargo_shipments_status_check",
        ),
        Index("idx_cargo_shipments_import_request_id", "import_request_id"),
    )


class ReturnInspection(Base):
    __tablename__ = "returns_and_inspections"

    id:                     Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    booking_id:              Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("bookings.id", ondelete="CASCADE"), unique=True, nullable=False)
    warehouse_staff_id:       Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=False)
    return_date:              Mapped[date]      = mapped_column(Date, nullable=False)
    condition_on_return:       Mapped[str]       = mapped_column(String(50), nullable=False)
    needs_maintenance:         Mapped[bool]      = mapped_column(Boolean, nullable=False, server_default=text("false"))
    damage_description:        Mapped[str | None] = mapped_column(Text, nullable=True)
    damage_penalty_amount:      Mapped[float]     = mapped_column(Numeric(10, 2), nullable=False, server_default=text("0.00"))
    late_fee_amount:             Mapped[float]     = mapped_column(Numeric(10, 2), nullable=False, server_default=text("0.00"))
    created_at:                  Mapped[datetime]  = mapped_column(DateTime(timezone=True), server_default=text("now()"))

    booking:          Mapped["Booking"] = relationship()
    warehouse_staff:   Mapped["Profile"] = relationship()

    __table_args__ = (
        CheckConstraint(
            "condition_on_return IN ('new', 'excellent', 'good', 'fair', 'damaged')",
            name="returns_and_inspections_condition_check",
        ),
        Index("idx_returns_and_inspections_booking_id", "booking_id"),
    )


class DemandAnalytics(Base):
    __tablename__ = "demand_analytics"

    id:             Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    search_term:     Mapped[str]       = mapped_column(String(255), nullable=False)
    was_available:    Mapped[bool]      = mapped_column(Boolean, nullable=False)
    searched_at:      Mapped[datetime]  = mapped_column(DateTime(timezone=True), server_default=text("now()"))

    __table_args__ = (
        Index("idx_demand_analytics_search_term", "search_term"),
    )


class Wishlist(Base):
    __tablename__ = "wishlists"

    id:           Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    customer_id:   Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False)
    product_id:    Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    created_at:     Mapped[datetime]  = mapped_column(DateTime(timezone=True), server_default=text("now()"))

    customer: Mapped["Profile"] = relationship()
    product:  Mapped["Product"] = relationship()

    __table_args__ = (
        UniqueConstraint("customer_id", "product_id", name="wishlists_customer_product_unique"),
        Index("idx_wishlists_customer_id", "customer_id"),
    )


# ---------------------------------------------------------------------
# Chatbot tables (Phase 6) — new, not part of the pre-existing schema.
# ---------------------------------------------------------------------

class Conversation(Base):
    __tablename__ = "chat_conversations"

    id:         Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id:    Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False)
    created_at: Mapped[datetime]  = mapped_column(DateTime(timezone=True), server_default=text("now()"))

    messages: Mapped[list["ChatMessage"]] = relationship(back_populates="conversation", cascade="all, delete-orphan")

    __table_args__ = (
        Index("idx_chat_conversations_user_id", "user_id"),
    )


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id:              Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    conversation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("chat_conversations.id", ondelete="CASCADE"), nullable=False)
    role:            Mapped[str]       = mapped_column(String(20), nullable=False)
    content:         Mapped[str]       = mapped_column(Text, nullable=False)
    tool_calls:       Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at:       Mapped[datetime]  = mapped_column(DateTime(timezone=True), server_default=text("now()"))

    conversation: Mapped["Conversation"] = relationship(back_populates="messages")
    task:         Mapped["ChatTask | None"] = relationship(back_populates="message", uselist=False)

    __table_args__ = (
        CheckConstraint("role IN ('system', 'user', 'assistant', 'tool')", name="chat_messages_role_check"),
        Index("idx_chat_messages_conversation_id", "conversation_id"),
    )


class ChatTask(Base):
    __tablename__ = "chat_tasks"

    id:              Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    conversation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("chat_conversations.id", ondelete="CASCADE"), nullable=False)
    message_id:       Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("chat_messages.id", ondelete="CASCADE"), nullable=False)
    status:           Mapped[str]       = mapped_column(String(20), nullable=False, server_default=text("'queued'"))
    result:            Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    error:              Mapped[str | None]  = mapped_column(Text, nullable=True)
    created_at:          Mapped[datetime]  = mapped_column(DateTime(timezone=True), server_default=text("now()"))
    updated_at:           Mapped[datetime]  = mapped_column(DateTime(timezone=True), server_default=text("now()"), onupdate=lambda: datetime.now(timezone.utc))

    message:      Mapped["ChatMessage"] = relationship(back_populates="task")
    conversation: Mapped["Conversation"] = relationship()

    __table_args__ = (
        CheckConstraint("status IN ('queued', 'processing', 'completed', 'failed')", name="chat_tasks_status_check"),
        UniqueConstraint("message_id", name="uq_chat_tasks_message_id"),
        Index("idx_chat_tasks_status", "status"),
    )
