# Spairo Affiliate & Promo Code System
### Backend API — FastAPI + PostgreSQL + Stripe

---

## What This Does

| Feature | Endpoint |
|---|---|
| Create affiliate + auto-generate code | `POST /affiliates/` |
| Validate promo code at checkout | `POST /validate-code` |
| Record a purchase (manual) | `POST /purchases` |
| Stripe webhook (auto) | `POST /webhook/stripe` |
| Admin dashboard summary | `GET /admin/dashboard` |
| Backtrack buyer → affiliate | `GET /admin/purchases` |
| View all commissions | `GET /admin/commissions` |
| Trigger payout | `POST /admin/payout` |
| Refresh payable status | `POST /admin/refresh-commissions` |

---

## Setup

### 1. Clone & Install

```bash
cd affiliate_system
pip install -r requirements.txt
```

### 2. Configure Environment

```bash
cp .env.example .env
# Fill in your DB URL, Stripe keys
```

### 3. Start PostgreSQL

Make sure PostgreSQL is running and the database exists:

```sql
CREATE DATABASE affiliate_db;
```

### 4. Run the Server

```bash
uvicorn main:app --reload
```

API docs: http://localhost:8000/docs

---

## Stripe Integration

### What to do in Stripe Dashboard
1. Go to Stripe Dashboard → Developers → Webhooks
2. Add endpoint: `https://yourdomain.com/webhook/stripe`
3. Select event: `payment_intent.succeeded`
4. Copy the signing secret → paste into `.env` as `STRIPE_WEBHOOK_SECRET`

### What to do in Frontend (Spairo's site)
When creating a Stripe PaymentIntent, pass metadata:

```javascript
const paymentIntent = await stripe.paymentIntents.create({
  amount: finalAmount * 100, // in cents
  currency: "usd",
  metadata: {
    referral_code: "ARUN-X9K2",   // from user input
    buyer_email: "user@email.com",
    buyer_name: "John Doe",
    buyer_phone: "+91XXXXXXXXXX"
  }
});
```

> This is the ONLY change needed on Spairo's website side.

---

## System Flow

```
Affiliate onboarded → Unique code generated (e.g. ARUN-X9K2)
         ↓
Affiliate shares code on LinkedIn
         ↓
Buyer enters code at checkout → validate-code API called
         ↓
Discount applied → Stripe PaymentIntent created with metadata
         ↓
Payment success → Stripe webhook hits /webhook/stripe
         ↓
Purchase + Commission record created (status: PENDING)
         ↓
After 21 days → Commission status: PAYABLE
         ↓
Admin triggers payout → Commission status: PAID
```

---

## API Examples

### Create Affiliate
```bash
POST /affiliates/
{
  "name": "Arun Kumar",
  "email": "arun@linkedin.com",
  "linkedin_url": "https://linkedin.com/in/arun",
  "commission_rate": 20
}
```

Response:
```json
{
  "id": 1,
  "name": "Arun Kumar",
  "referral_code": "ARUN-X9K2",
  "commission_rate": 20.0,
  "is_active": true
}
```

---

### Validate Promo Code
```bash
POST /validate-code
{
  "code": "ARUN-X9K2",
  "original_amount": 650.00
}
```

Response:
```json
{
  "valid": true,
  "affiliate_name": "Arun Kumar",
  "discount_percentage": 20.0,
  "discount_amount": 130.0,
  "final_amount": 520.0,
  "message": "Code applied! You save $130.00"
}
```

---

### Admin Payout
```bash
POST /admin/payout
{
  "affiliate_id": 1
}
```

Response:
```json
{
  "message": "Payout successful for Arun Kumar",
  "commissions_paid": 3,
  "total_amount_paid": 312.00
}
```

---

## Notes

- Commission rate = buyer discount rate by default. You can decouple these in `utils/helpers.py → calculate_discount()`
- Payout hold period = 21 days (configurable via `PAYOUT_HOLD_DAYS` in `.env`)
- Daily cron runs automatically in background (or call `POST /admin/refresh-commissions` manually)
