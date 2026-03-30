from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from database import engine, Base
from routers import affiliates, purchases, admin
from utils.helpers import update_payable_commissions
from database import SessionLocal
import asyncio

# ─── Create all DB tables on startup ─────────────────────────────────────────
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Spairo Affiliate & Promo Code System",
    description="Tracks LinkedIn affiliate referrals, promo code usage, purchases, and commission payouts.",
    version="1.0.0"
)

# ─── CORS (update origins for production) ────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Replace with frontend URL in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─── Register Routers ─────────────────────────────────────────────────────────
app.include_router(affiliates.router)
app.include_router(purchases.router)
app.include_router(admin.router)


# ─── Background: daily commission refresh ────────────────────────────────────
@app.on_event("startup")
async def startup_event():
    """
    On startup, run once. In production, replace with a daily cron / Celery beat.
    """
    asyncio.create_task(daily_commission_refresh())


async def daily_commission_refresh():
    import asyncio
    while True:
        await asyncio.sleep(86400)  # every 24 hours
        db = SessionLocal()
        try:
            count = update_payable_commissions(db)
            print(f"[CRON] {count} commission(s) marked as PAYABLE.")
        finally:
            db.close()


# ─── Health Check ─────────────────────────────────────────────────────────────
@app.get("/", tags=["Health"])
def root():
    return {"status": "ok", "service": "Spairo Affiliate System"}


@app.get("/health", tags=["Health"])
def health():
    return {"status": "healthy"}
