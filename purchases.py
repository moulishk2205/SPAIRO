from fastapi import APIRouter, Depends, HTTPException, Request, Header
from sqlalchemy.orm import Session
from database import get_db
import models, schemas, stripe
from utils.helpers import (
    validate_promo_code, calculate_discount,
    calculate_commission, get_eligible_date
)
from datetime import datetime
import os

router = APIRouter(tags=["Purchases"])

stripe.api_key = os.getenv("STRIPE_SECRET_KEY")
STRIPE_WEBHOOK_SECRET = os.getenv("STRIPE_WEBHOOK_SECRET")


# ─── 1. Validate Promo Code ───────────────────────────────────────────────────

@router.post("/validate-code", response_model=schemas.PromoCodeResponse)
def validate_code(data: schemas.PromoCodeValidate, db: Session = Depends(get_db)):
    """
    Call this BEFORE checkout to show the buyer their discount.
    Frontend calls this when user types in a promo code.
    """
    affiliate = validate_promo_code(data.code, db)
    if not affiliate:
        return schemas.PromoCodeResponse(
            valid=False,
            code=data.code,
            message="Invalid or expired promo code."
        )

    discount_info = calculate_discount(data.original_amount, affiliate.commission_rate)

    return schemas.PromoCodeResponse(
        valid=True,
        code=data.code,
        affiliate_name=affiliate.name,
        discount_percentage=discount_info["discount_percentage"],
        discount_amount=discount_info["discount_amount"],
        final_amount=discount_info["final_amount"],
        message=f"Code applied! You save ${discount_info['discount_amount']:.2f}"
    )


# ─── 2. Create Purchase (Manual / Non-Stripe Flow) ────────────────────────────

@router.post("/purchases", response_model=schemas.PurchaseResponse)
def create_purchase(data: schemas.PurchaseCreate, db: Session = Depends(get_db)):
    """
    Use this if Spairo manually confirms purchases or uses a custom checkout.
    For Stripe, use the webhook below instead.
    """
    # Upsert buyer
    buyer = db.query(models.Buyer).filter(models.Buyer.email == data.buyer_email).first()
    if not buyer:
        buyer = models.Buyer(
            name=data.buyer_name,
            email=data.buyer_email,
            phone=data.buyer_phone
        )
        db.add(buyer)
        db.flush()

    affiliate = None
    discount_applied = 0.0
    final_amount = data.original_amount

    if data.referral_code:
        affiliate = validate_promo_code(data.referral_code, db)
        if affiliate:
            discount_info = calculate_discount(data.original_amount, affiliate.commission_rate)
            discount_applied = discount_info["discount_amount"]
            final_amount = discount_info["final_amount"]

    purchase = models.Purchase(
        stripe_payment_intent_id=data.stripe_payment_intent_id,
        buyer_id=buyer.id,
        affiliate_id=affiliate.id if affiliate else None,
        referral_code_used=data.referral_code if affiliate else None,
        original_amount=data.original_amount,
        discount_applied=discount_applied,
        final_amount=final_amount,
        status=models.PurchaseStatus.SUCCESS
    )
    db.add(purchase)
    db.flush()

    # Create commission if affiliate exists
    if affiliate:
        commission_amount = calculate_commission(final_amount, affiliate.commission_rate)
        commission = models.Commission(
            affiliate_id=affiliate.id,
            purchase_id=purchase.id,
            commission_amount=commission_amount,
            status=models.CommissionStatus.PENDING,
            eligible_date=get_eligible_date(datetime.utcnow())
        )
        db.add(commission)

    db.commit()
    db.refresh(purchase)
    return purchase


# ─── 3. Stripe Webhook ────────────────────────────────────────────────────────

@router.post("/webhook/stripe")
async def stripe_webhook(
    request: Request,
    stripe_signature: str = Header(None),
    db: Session = Depends(get_db)
):
    """
    Stripe sends payment events here automatically.
    Set this URL in Stripe Dashboard → Webhooks.
    Listen for: payment_intent.succeeded
    """
    payload = await request.body()

    try:
        event = stripe.Webhook.construct_event(
            payload, stripe_signature, STRIPE_WEBHOOK_SECRET
        )
    except stripe.error.SignatureVerificationError:
        raise HTTPException(status_code=400, detail="Invalid Stripe signature.")

    if event["type"] == "payment_intent.succeeded":
        intent = event["data"]["object"]
        _handle_successful_payment(intent, db)

    elif event["type"] == "payment_intent.payment_failed":
        intent = event["data"]["object"]
        _handle_failed_payment(intent, db)

    elif event["type"] == "charge.refunded":
        charge = event["data"]["object"]
        _handle_refund(charge, db)

    return {"status": "ok"}


def _handle_successful_payment(intent: dict, db: Session):
    """
    On Stripe payment success:
    - Extract metadata (referral_code, buyer_email, etc.)
    - Create purchase + commission records
    NOTE: Pass metadata in Stripe PaymentIntent creation on frontend.
    Example metadata: { referral_code: "ARUN-X9K2", buyer_email: "...", buyer_name: "..." }
    """
    metadata = intent.get("metadata", {})
    referral_code = metadata.get("referral_code")
    buyer_email = metadata.get("buyer_email")
    buyer_name = metadata.get("buyer_name", "Unknown")
    buyer_phone = metadata.get("buyer_phone")
    original_amount = intent["amount"] / 100  # Stripe stores cents
    payment_intent_id = intent["id"]

    # Skip if already processed
    existing = db.query(models.Purchase).filter(
        models.Purchase.stripe_payment_intent_id == payment_intent_id
    ).first()
    if existing:
        return

    buyer = None
    if buyer_email:
        buyer = db.query(models.Buyer).filter(models.Buyer.email == buyer_email).first()
        if not buyer:
            buyer = models.Buyer(name=buyer_name, email=buyer_email, phone=buyer_phone)
            db.add(buyer)
            db.flush()

    affiliate = None
    discount_applied = 0.0
    final_amount = original_amount

    if referral_code:
        affiliate = validate_promo_code(referral_code, db)
        if affiliate:
            discount_info = calculate_discount(original_amount, affiliate.commission_rate)
            discount_applied = discount_info["discount_amount"]
            final_amount = discount_info["final_amount"]

    purchase = models.Purchase(
        stripe_payment_intent_id=payment_intent_id,
        buyer_id=buyer.id if buyer else None,
        affiliate_id=affiliate.id if affiliate else None,
        referral_code_used=referral_code if affiliate else None,
        original_amount=original_amount,
        discount_applied=discount_applied,
        final_amount=final_amount,
        status=models.PurchaseStatus.SUCCESS
    )
    db.add(purchase)
    db.flush()

    if affiliate:
        commission_amount = calculate_commission(final_amount, affiliate.commission_rate)
        commission = models.Commission(
            affiliate_id=affiliate.id,
            purchase_id=purchase.id,
            commission_amount=commission_amount,
            status=models.CommissionStatus.PENDING,
            eligible_date=get_eligible_date(datetime.utcnow())
        )
        db.add(commission)

    db.commit()


def _handle_failed_payment(intent: dict, db: Session):
    purchase = db.query(models.Purchase).filter(
        models.Purchase.stripe_payment_intent_id == intent["id"]
    ).first()
    if purchase:
        purchase.status = models.PurchaseStatus.FAILED
        db.commit()


def _handle_refund(charge: dict, db: Session):
    payment_intent_id = charge.get("payment_intent")
    if payment_intent_id:
        purchase = db.query(models.Purchase).filter(
            models.Purchase.stripe_payment_intent_id == payment_intent_id
        ).first()
        if purchase:
            purchase.status = models.PurchaseStatus.REFUNDED
            # Also void the commission
            if purchase.commission:
                purchase.commission.status = models.CommissionStatus.PENDING  # freeze
            db.commit()
