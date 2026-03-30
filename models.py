from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Enum, Boolean
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from database import Base
import enum


class CommissionStatus(str, enum.Enum):
    PENDING = "pending"
    PAYABLE = "payable"
    PAID = "paid"


class PurchaseStatus(str, enum.Enum):
    SUCCESS = "success"
    PENDING = "pending"
    FAILED = "failed"
    REFUNDED = "refunded"


class Affiliate(Base):
    __tablename__ = "affiliates"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    email = Column(String, unique=True, nullable=False, index=True)
    linkedin_url = Column(String, nullable=True)
    referral_code = Column(String, unique=True, nullable=False, index=True)
    commission_rate = Column(Float, default=20.0)  # percentage
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    purchases = relationship("Purchase", back_populates="affiliate")
    commissions = relationship("Commission", back_populates="affiliate")


class Buyer(Base):
    __tablename__ = "buyers"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    email = Column(String, unique=True, nullable=False, index=True)
    phone = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    purchases = relationship("Purchase", back_populates="buyer")


class Purchase(Base):
    __tablename__ = "purchases"

    id = Column(Integer, primary_key=True, index=True)
    stripe_payment_intent_id = Column(String, unique=True, nullable=True, index=True)
    buyer_id = Column(Integer, ForeignKey("buyers.id"), nullable=True)
    affiliate_id = Column(Integer, ForeignKey("affiliates.id"), nullable=True)
    referral_code_used = Column(String, nullable=True)
    original_amount = Column(Float, nullable=False)   # in USD
    discount_applied = Column(Float, default=0.0)     # in USD
    final_amount = Column(Float, nullable=False)      # in USD
    status = Column(Enum(PurchaseStatus), default=PurchaseStatus.PENDING)
    course_start_date = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    buyer = relationship("Buyer", back_populates="purchases")
    affiliate = relationship("Affiliate", back_populates="purchases")
    commission = relationship("Commission", back_populates="purchase", uselist=False)


class Commission(Base):
    __tablename__ = "commissions"

    id = Column(Integer, primary_key=True, index=True)
    affiliate_id = Column(Integer, ForeignKey("affiliates.id"), nullable=False)
    purchase_id = Column(Integer, ForeignKey("purchases.id"), nullable=False)
    commission_amount = Column(Float, nullable=False)   # in USD
    status = Column(Enum(CommissionStatus), default=CommissionStatus.PENDING)
    eligible_date = Column(DateTime(timezone=True), nullable=False)  # purchase_date + 21 days
    paid_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    affiliate = relationship("Affiliate", back_populates="commissions")
    purchase = relationship("Purchase", back_populates="commission")
