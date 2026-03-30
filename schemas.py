from pydantic import BaseModel, EmailStr
from typing import Optional
from datetime import datetime
from models import CommissionStatus, PurchaseStatus


# ─── Affiliate Schemas ───────────────────────────────────────────────────────

class AffiliateCreate(BaseModel):
    name: str
    email: EmailStr
    linkedin_url: Optional[str] = None
    commission_rate: Optional[float] = 20.0


class AffiliateResponse(BaseModel):
    id: int
    name: str
    email: str
    linkedin_url: Optional[str]
    referral_code: str
    commission_rate: float
    is_active: bool
    created_at: datetime

    class Config:
        from_attributes = True


class AffiliateStats(BaseModel):
    affiliate: AffiliateResponse
    total_sales: int
    total_revenue: float
    total_commission_earned: float
    pending_commission: float
    payable_commission: float
    paid_commission: float


# ─── Promo Code Validation ───────────────────────────────────────────────────

class PromoCodeValidate(BaseModel):
    code: str
    original_amount: float  # in USD


class PromoCodeResponse(BaseModel):
    valid: bool
    code: str
    affiliate_name: Optional[str] = None
    discount_percentage: Optional[float] = None
    discount_amount: Optional[float] = None
    final_amount: Optional[float] = None
    message: str


# ─── Purchase Schemas ────────────────────────────────────────────────────────

class PurchaseCreate(BaseModel):
    buyer_name: str
    buyer_email: EmailStr
    buyer_phone: Optional[str] = None
    referral_code: Optional[str] = None
    original_amount: float
    stripe_payment_intent_id: Optional[str] = None


class PurchaseResponse(BaseModel):
    id: int
    buyer_id: Optional[int]
    affiliate_id: Optional[int]
    referral_code_used: Optional[str]
    original_amount: float
    discount_applied: float
    final_amount: float
    status: PurchaseStatus
    created_at: datetime

    class Config:
        from_attributes = True


# ─── Commission Schemas ──────────────────────────────────────────────────────

class CommissionResponse(BaseModel):
    id: int
    affiliate_id: int
    purchase_id: int
    commission_amount: float
    status: CommissionStatus
    eligible_date: datetime
    paid_at: Optional[datetime]
    created_at: datetime

    class Config:
        from_attributes = True


# ─── Admin Schemas ───────────────────────────────────────────────────────────

class AdminLogin(BaseModel):
    username: str
    password: str


class PayoutRequest(BaseModel):
    affiliate_id: int
    commission_ids: Optional[list[int]] = None  # if None, pays all payable


class DashboardSummary(BaseModel):
    total_affiliates: int
    total_purchases: int
    total_revenue: float
    total_commission_pending: float
    total_commission_payable: float
    total_commission_paid: float
