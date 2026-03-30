from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func
from database import get_db
from datetime import datetime
import models, schemas
from utils.helpers import update_payable_commissions

router = APIRouter(prefix="/admin", tags=["Admin"])


# ─── Dashboard Summary ────────────────────────────────────────────────────────

@router.get("/dashboard", response_model=schemas.DashboardSummary)
def get_dashboard(db: Session = Depends(get_db)):
    """
    High-level overview for admin.
    """
    total_affiliates = db.query(models.Affiliate).count()
    total_purchases = db.query(models.Purchase).filter(
        models.Purchase.status == models.PurchaseStatus.SUCCESS
    ).count()

    total_revenue = db.query(func.sum(models.Purchase.final_amount)).filter(
        models.Purchase.status == models.PurchaseStatus.SUCCESS
    ).scalar() or 0.0

    pending = db.query(func.sum(models.Commission.commission_amount)).filter(
        models.Commission.status == models.CommissionStatus.PENDING
    ).scalar() or 0.0

    payable = db.query(func.sum(models.Commission.commission_amount)).filter(
        models.Commission.status == models.CommissionStatus.PAYABLE
    ).scalar() or 0.0

    paid = db.query(func.sum(models.Commission.commission_amount)).filter(
        models.Commission.status == models.CommissionStatus.PAID
    ).scalar() or 0.0

    return schemas.DashboardSummary(
        total_affiliates=total_affiliates,
        total_purchases=total_purchases,
        total_revenue=total_revenue,
        total_commission_pending=pending,
        total_commission_payable=payable,
        total_commission_paid=paid
    )


# ─── All Purchases (Backtracking) ────────────────────────────────────────────

@router.get("/purchases")
def list_all_purchases(
    affiliate_id: int = None,
    status: str = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    """
    Full purchase list. Filter by affiliate or status.
    This is the key backtracking view: buyer → code → affiliate.
    """
    query = db.query(models.Purchase)
    if affiliate_id:
        query = query.filter(models.Purchase.affiliate_id == affiliate_id)
    if status:
        query = query.filter(models.Purchase.status == status)

    purchases = query.offset(skip).limit(limit).all()

    result = []
    for p in purchases:
        result.append({
            "purchase_id": p.id,
            "buyer_email": p.buyer.email if p.buyer else None,
            "buyer_name": p.buyer.name if p.buyer else None,
            "affiliate_name": p.affiliate.name if p.affiliate else None,
            "affiliate_code": p.referral_code_used,
            "original_amount": p.original_amount,
            "discount_applied": p.discount_applied,
            "final_amount": p.final_amount,
            "status": p.status,
            "created_at": p.created_at
        })
    return result


# ─── All Commissions ──────────────────────────────────────────────────────────

@router.get("/commissions", response_model=list[schemas.CommissionResponse])
def list_commissions(
    status: str = None,
    affiliate_id: int = None,
    db: Session = Depends(get_db)
):
    query = db.query(models.Commission)
    if status:
        query = query.filter(models.Commission.status == status)
    if affiliate_id:
        query = query.filter(models.Commission.affiliate_id == affiliate_id)
    return query.all()


# ─── Trigger Payout ───────────────────────────────────────────────────────────

@router.post("/payout")
def trigger_payout(data: schemas.PayoutRequest, db: Session = Depends(get_db)):
    """
    Admin marks commission(s) as PAID for an affiliate.
    If commission_ids is provided → pay only those.
    If not → pay ALL payable commissions for that affiliate.
    """
    affiliate = db.query(models.Affiliate).filter(models.Affiliate.id == data.affiliate_id).first()
    if not affiliate:
        raise HTTPException(status_code=404, detail="Affiliate not found.")

    query = db.query(models.Commission).filter(
        models.Commission.affiliate_id == data.affiliate_id,
        models.Commission.status == models.CommissionStatus.PAYABLE
    )

    if data.commission_ids:
        query = query.filter(models.Commission.id.in_(data.commission_ids))

    commissions = query.all()
    if not commissions:
        raise HTTPException(status_code=404, detail="No payable commissions found.")

    total_paid = 0.0
    for c in commissions:
        c.status = models.CommissionStatus.PAID
        c.paid_at = datetime.utcnow()
        total_paid += c.commission_amount

    db.commit()

    return {
        "message": f"Payout successful for {affiliate.name}",
        "commissions_paid": len(commissions),
        "total_amount_paid": total_paid
    }


# ─── Manually Refresh Payable Status ─────────────────────────────────────────

@router.post("/refresh-commissions")
def refresh_commission_status(db: Session = Depends(get_db)):
    """
    Manually trigger the check that moves PENDING → PAYABLE.
    Normally this runs via a daily cron job.
    """
    count = update_payable_commissions(db)
    return {"message": f"{count} commission(s) marked as PAYABLE."}
