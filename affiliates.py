from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func
from database import get_db
import models, schemas
from utils.helpers import generate_referral_code

router = APIRouter(prefix="/affiliates", tags=["Affiliates"])


@router.post("/", response_model=schemas.AffiliateResponse)
def create_affiliate(data: schemas.AffiliateCreate, db: Session = Depends(get_db)):
    """
    Onboard a new LinkedIn affiliate and auto-generate their unique referral code.
    """
    # Check email already exists
    existing = db.query(models.Affiliate).filter(models.Affiliate.email == data.email).first()
    if existing:
        raise HTTPException(status_code=400, detail="Affiliate with this email already exists.")

    code = generate_referral_code(data.name, db)

    affiliate = models.Affiliate(
        name=data.name,
        email=data.email,
        linkedin_url=data.linkedin_url,
        referral_code=code,
        commission_rate=data.commission_rate or 20.0
    )
    db.add(affiliate)
    db.commit()
    db.refresh(affiliate)
    return affiliate


@router.get("/", response_model=list[schemas.AffiliateResponse])
def list_affiliates(skip: int = 0, limit: int = 50, db: Session = Depends(get_db)):
    """
    List all affiliates (Admin use).
    """
    return db.query(models.Affiliate).offset(skip).limit(limit).all()


@router.get("/{affiliate_id}", response_model=schemas.AffiliateResponse)
def get_affiliate(affiliate_id: int, db: Session = Depends(get_db)):
    affiliate = db.query(models.Affiliate).filter(models.Affiliate.id == affiliate_id).first()
    if not affiliate:
        raise HTTPException(status_code=404, detail="Affiliate not found.")
    return affiliate


@router.get("/{affiliate_id}/stats", response_model=schemas.AffiliateStats)
def get_affiliate_stats(affiliate_id: int, db: Session = Depends(get_db)):
    """
    Full stats for a single affiliate — sales, revenue, commission breakdown.
    """
    affiliate = db.query(models.Affiliate).filter(models.Affiliate.id == affiliate_id).first()
    if not affiliate:
        raise HTTPException(status_code=404, detail="Affiliate not found.")

    purchases = db.query(models.Purchase).filter(
        models.Purchase.affiliate_id == affiliate_id,
        models.Purchase.status == models.PurchaseStatus.SUCCESS
    ).all()

    total_revenue = sum(p.final_amount for p in purchases)

    commissions = db.query(models.Commission).filter(
        models.Commission.affiliate_id == affiliate_id
    ).all()

    pending = sum(c.commission_amount for c in commissions if c.status == models.CommissionStatus.PENDING)
    payable = sum(c.commission_amount for c in commissions if c.status == models.CommissionStatus.PAYABLE)
    paid = sum(c.commission_amount for c in commissions if c.status == models.CommissionStatus.PAID)

    return schemas.AffiliateStats(
        affiliate=affiliate,
        total_sales=len(purchases),
        total_revenue=total_revenue,
        total_commission_earned=pending + payable + paid,
        pending_commission=pending,
        payable_commission=payable,
        paid_commission=paid
    )


@router.patch("/{affiliate_id}/deactivate")
def deactivate_affiliate(affiliate_id: int, db: Session = Depends(get_db)):
    """
    Deactivate an affiliate (their code stops working).
    """
    affiliate = db.query(models.Affiliate).filter(models.Affiliate.id == affiliate_id).first()
    if not affiliate:
        raise HTTPException(status_code=404, detail="Affiliate not found.")
    affiliate.is_active = False
    db.commit()
    return {"message": f"Affiliate {affiliate.name} deactivated."}
