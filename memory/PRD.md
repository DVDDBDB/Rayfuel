# FuelTrack — Product Requirements

## Original problem statement
> "Is it possible for you to create an app which can read the fuel pump receipts if properly learnt and then automatically update the amount and the rate of fuel and also give an option of the dropdown of the vehicle number and the odometer and the automatically calculate and analyse the details such as the time of the refuelling and also the number of kms since the last refuelling and also the fuel economy by calculating the average amount spent divided by the total kilometers vehicle has run. Also want the total spent on fuel in a week, month and day and also total spent on a particular car. Also need to have the report of which is the most poorly run vehicle."

## User choices
- OCR: Gemini 3 Flash via Emergent LLM key
- Auth: JWT email/password
- Vehicle mgmt: Admin-only (regular users can only log refuels)
- Currency: INR (₹)
- Reports: daily/weekly/monthly spend + per-vehicle + fuel economy trend + cost per km + station-wise spend + worst vehicle

## Architecture
- **Backend** — FastAPI + Motor/MongoDB. All routes prefixed `/api`. JWT Bearer (`Authorization: Bearer <token>`) issued on register/login (7-day expiry). Admin seeded on startup from `.env`.
- **Frontend** — React + Tailwind + shadcn/ui + Recharts. Dark tactical theme (Cabinet Grotesk / Manrope / JetBrains Mono via Fontshare). Token stored in `localStorage["ft_token"]`.
- **AI** — `emergentintegrations.LlmChat` → Gemini `gemini-3-flash-preview` for receipt OCR (returns strict JSON schema).

## Personas
- **Admin** — Manages the vehicle roster + logs refuels + reads all reports.
- **Regular user** (family / driver) — Logs refuels for existing vehicles + reads dashboards.

## Core features implemented (28 Feb 2026 → 28 Jul 2026 timestamp env)
- ✅ JWT auth (register / login / me / logout) with bcrypt hashing + admin seeding
- ✅ RBAC — Vehicles CRUD is admin-only; refuels are user-scoped
- ✅ Vehicles: number-plate (unique, upper-cased), name, fuel_type (Petrol/Diesel/CNG/EV), initial odometer
- ✅ Refuels: vehicle dropdown, odometer, litres, rate, amount, station, fuel_type, refuelled_at, notes
- ✅ Derived metrics per refuel: `km_since_last`, `mileage` (km/l), `cost_per_km`
- ✅ Receipt OCR (`POST /api/ocr/receipt`, multipart image) → auto-fills amount/rate/litres/station/fuel_type/refuelled_at; also derives missing 3rd of {amount, rate, litres} locally
- ✅ Reports summary — day/week/month totals, per-vehicle aggregate (avg km/l, ₹/km, total km & spend), worst_vehicle, best_vehicle, 30-day daily spend, station-wise spend
- ✅ Economy trend per vehicle (`/api/reports/economy/{vehicle_id}`)
- ✅ Dashboard bento grid (4 stat cards + spend chart + worst/best/vehicle callouts + recent refuels)
- ✅ Reports page with per-vehicle bar chart, per-vehicle table, fuel economy trend (dual line: km/l vs ₹/km), station-wise horizontal bar chart, and prominent "Most Poorly Run Vehicle" callout
- ✅ Sonner toasts, empty states, animated fade-up entry
- ✅ 100% test agent pass — backend 19/19 pytest, frontend E2E all green

## Test credentials
See `/app/memory/test_credentials.md`.

## Prioritized backlog
- P1: Vehicle detail page with full history graph & CSV export
- P1: Migrate NewRefuel vehicle picker from native `<select>` to shadcn `Select` for design consistency
- P2: Password reset (forgot-password) flow
- P2: Multi-user drivers per vehicle + driver-wise reports
- P2: Fuel price alerts (spike notifications)
- P3: PWA + offline receipt capture with sync
