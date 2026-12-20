# Apple Hotel & Restaurant – POS, Inventory & Dashboard

One system for a guest house with a restaurant in Kathmandu: room check-in/out, restaurant POS with
kitchen tickets, stock control, and an owner dashboard. English + नेपाली, Bikram Sambat dates,
NPR (lakh grouping), eSewa / Khalti / Fonepay payment tracking.

**Stack:** Python FastAPI + SQLite (backend) · React + Vite (frontend). It runs on one PC in the
guest house; staff open it in a browser on their phones, tablets or the front-desk computer over
the same Wi-Fi. It keeps working when the internet is down (nothing is loaded from the web).

## Run it (Windows)

1. Install **Python 3.10+** and **Node.js 20+** on the computer that will act as the server.
2. Double-click **`setup.bat`** (once).
3. Double-click **`start.bat`**. It prints the addresses to use, e.g. `http://192.168.1.20:8000`
   for phones/tablets on the same Wi-Fi. Keep that window open.
   (If Windows Firewall asks, allow access on *Private networks*.)

Give the server PC a fixed IP in your router so the address never changes.

### Starter logins – change these first (Settings → Staff)

| Username | Password | Can use |
|---|---|---|
| owner | owner123 | everything, staff accounts |
| manager | manager123 | everything except staff accounts |
| reception | reception123 | rooms, restaurant |
| waiter | waiter123 | restaurant, kitchen screen |
| kitchen | kitchen123 | kitchen screen |
| store | store123 | stock |

## What it does

- **Dashboard (owner/manager):** today's sales vs yesterday, restaurant vs room revenue, occupancy,
  guests in house and what they owe, open bills, 7-day chart, best sellers, low-stock alerts,
  money collected today by cash / eSewa / Khalti / Fonepay.
- **Rooms (18 sample rooms – edit in Settings):** colour-coded board, check-in with ID/passport and
  advance, extra charges (laundry, extra bed…), change room, extend/shorten stay, check-out with
  split payment, printed invoice. Rooms go to *Cleaning* after check-out until housekeeping marks them clean.
- **Restaurant POS:** tables + takeaway, tap-to-order menu in English/Nepali, *Send to kitchen*,
  pay by cash (with change calculator) / eSewa / Khalti / Fonepay / card / bank (or split),
  **charge to room**, discounts (manager only), 80 mm receipt or A4 print.
- **Kitchen screen:** live tickets (Kitchen / Bar), Start → Ready → Served, turns amber/red when late.
- **Stock:** items with reorder levels, **categories and units you create yourself** (tap to choose; "+ New" adds one on the spot), purchases (stock in) with supplier bills, stock counts, wastage,
  full movement history. **Recipes** link menu items to stock – sending an order to the kitchen
  deducts the ingredients automatically (e.g. 1 Buff Momo = 0.15 kg buff + 0.1 kg flour).
- **Reports:** sales by day/method/category, sales register (bill no., sales, service charge, customer PAN – plus taxable value and VAT in VAT mode),
  stock report, all exportable to Excel (CSV). Quick range "This month (BS)".
- **Backups:** an automatic copy every day in `backend/data/backups/` (last 30 kept) plus a
  *Download backup* button (Settings → Backup). To restore: stop the server and replace
  `backend/data/apple.db` with a backup file.

## VAT-registered or PAN-only?

The system starts as **VAT registered** (13 %). If you are registered for PAN only, go to
**Settings → Business & tax → Registration type** and choose *PAN registered only (no VAT)*.
It applies to new bills; old bills keep how they were issued.

| | VAT registered | PAN only (no VAT) |
|---|---|---|
| Bill title | TAX INVOICE | INVOICE |
| VAT line on bill, POS, room bill | 13 % (editable) | never shown, never charged |
| Number printed | "VAT / PAN No." | "PAN" |
| Reports | VAT collected, Taxable + VAT columns, VAT sales register | Service-charge total, plain sales register |

Service charge (10 %) works in
both modes and can be switched off separately for restaurant and room bills.

## Billing rules (Settings → Business & tax)

- VAT mode: service charge on the amount, then VAT on (amount + service charge). PAN mode: service charge only.
- Bill numbers are continuous per fiscal year: `R-2083-84-00001` (restaurant), `H-2083-84-00001` (hotel).
  **On Shrawan 1 change the Fiscal year setting** (e.g. `2084/85`) and numbering restarts.
- Room nights are counted by calendar date (check-in 5th, check-out 6th = 1 night). The final bill counts
  the nights actually stayed, even if more were booked.
- Fill in your **PAN number** in Settings so it prints on every bill.

> ⚠️ **Check with your accountant:** this system prints invoices and keeps a sales register, but it is
> **not** connected to or certified by the Inland Revenue Department (IRD) billing system. Confirm whether your
> turnover requires IRD-approved billing software before using it as your only invoicing system. If your yearly
> turnover grows past the VAT threshold you will need to register for VAT and switch the setting.

## Project layout

```
backend/   FastAPI app (app/main.py, routers/, services/billing.py, seed.py) – data in backend/data/apple.db
frontend/  React app (src/pages/*, src/ne.js = Nepali translations)
setup.bat / start.bat / dev.bat
```

- API docs (interactive): `http://localhost:8000/docs`
- Backend self-test: `cd backend && .venv\Scripts\python tests\smoke_test.py`
- Development: `dev.bat` (API with auto-reload + React dev server on :5173)
- Add/fix a Nepali word: edit `frontend/src/ne.js` (key = the English text), then `npm run build`.
- Start with a clean database: stop the server and delete `backend/data/`. Sample rooms, menu, stock and
  the starter logins are created again on next start.

## Good to know / not included yet

- Single location, one server PC. No online booking / OTA (Booking.com etc.) sync.
- eSewa / Khalti / Fonepay payments are **recorded** (with the transaction ID) – staff confirm receipt on
  their own merchant app. Automatic payment verification would need merchant API access.
- Kitchen tickets show on the kitchen screen; there is no KOT printer output yet.
- Rate plans (seasonal / foreigner vs SAARC vs Nepali rates), housekeeping task lists, expenses/payroll and
  customer credit ("udhaar") accounts are natural next steps.
