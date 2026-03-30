import random
import string
from datetime import datetime, timedelta
from sqlalchemy.orm import Session
import models
import os


PAYOUT_HOLD_DAYS = int(os.getenv("PAYOUT_HOLD_DAYS", 21))


# ─── Referral Code Generator ─────────────────────────────────────────────────

def generate_referral_code(name: str, db: Session) -> str:
    """
    Generates a unique referral code like: ARUN-X9K2
    Retries if code already exists in DB.
    """
    def make_code(name: str) -> str:
        prefix = name[:4].upper().replace(" ", "")
        suffix = ''.join(random.choices(string.ascii_uppercase + string.digits, k=4))
        return f"{prefix}-{suffix}"

    for _ in range(10):  # retry up to 10 times
        code = make_code(name)
        existing = db.query(models.Affiliate).filter(
            models.Affiliate.referral_code == code
        ).first()
        if not existing:
            return code

    raise ValueError("Could not generate a unique referral code. Try again.")


# ─── Promo Code Validator ─────────────────────────────────────────────────────

def validate_promo_code(code: str, db: Session):
    """
    Returns the affiliate if code is valid and active, else None.
    """
    affiliate = db.query(models.Affiliate).filter(
        models.Affiliate.referral_code == code,
        models.Affiliate.is_active == True
    ).first()
    return affiliate


# ─── Discount Calculator ──────────────────────────────────────────────────────

def calculate_discount(original_amount: float, commission_rate: float) -> dict:
    """
    Discount = same % as commission rate (or customize as needed).
    E.g. if affiliate gets 20% commission → buyer also gets 20% off.
    You can decouple these if needed.
    """
    discount_amount = round((commission_rate / 100) * original_amount, 2)
    final_amount = round(original_amount - discount_amount, 2)
    return {
        "discount_percentage": commission_rate,
        "discount_amount": discount_amount,
        "final_amount": final_amount
    }


# ─── Commission Calculator ───────────────────────────────────────────────────

def calculate_commission(final_amount: float, commission_rate: float) -> float:
    """
    Commission is calculated on the FINAL (post-discount) amount.
    """
    return round((commission_rate / 100) * final_amount, 2)


# ─── Payout Eligibility ───────────────────────────────────────────────────────

def get_eligible_date(purchase_date: datetime) -> datetime:
    return purchase_date + timedelta(days=PAYOUT_HOLD_DAYS)


# ─── Update Payable Commissions ──────────────────────────────────────────────

def update_payable_commissions(db: Session) -> int:
    """
    Called by scheduler / cron. Marks PENDING commissions as PAYABLE
    if their eligible_date has passed.
    Returns count of updated records.
    """
    now = datetime.utcnow()
    commissions = db.query(models.Commission).filter(
        models.Commission.status == models.CommissionStatus.PENDING,
        models.Commission.eligible_date <= now
    ).all()

    count = 0
    for c in commissions:
        c.status = models.CommissionStatus.PAYABLE
        count += 1

    db.commit()
    return count
