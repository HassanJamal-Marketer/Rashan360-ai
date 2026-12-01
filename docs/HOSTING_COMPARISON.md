# Rashan360 AI — Production Hosting Comparison Matrix

**Verification Date**: 2026-12-01  
**Requirement Focus**: Zero additional cost, persistent storage for SQLite (`/data/rashan360.db`), reliable public HTTPS, Docker compatibility, outbound Gemini API access, and Buildathon readiness.

---

## 1. Verified Hosting Comparison Matrix

| Platform | Free Tier Conditions | Card / Billing Required? | Compute & RAM | Persistent Volume Support | HTTPS & Docker | Cold Start / Timeout | Estimated Cost & Overage Risk |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Oracle Cloud (OCI) Always Free** | Permanent Always Free ARM `VM.Standard.A1.Flex` (`1,500` OCPU-hrs & `9,000` GB-hrs/mo ≈ 2 OCPU / 12 GB RAM 24/7) + `10 TB` egress | Card verification required for signup; stays `$0.00` unless upgraded | 2 OCPU, 12 GB RAM (ARM64) | **Yes** — up to `200 GB` Always Free Block Volume (local ext4, safe for SQLite!) | Docker + Caddy/Nginx Let's Encrypt HTTPS | **None** (always-on VM) | **`$0.00/mo`** within Always Free limits; ARM capacity availability can vary by region |
| **Google Compute Engine (Always Free)** | 1 non-preemptible `e2-micro` in `us-central1`, `us-east1`, or `us-west1` + `1 GB`/mo NA egress | **Yes** — active GCP billing account required | 2 shared vCPU, `1 GB` RAM | **Yes** — `30 GB` Standard Persistent Disk (`pd-standard`, local ext4, safe for SQLite) | Docker + Caddy/Nginx Let's Encrypt HTTPS | **None** (always-on VM) | **`$0.00/mo`** if strictly `pd-standard` ≤30 GB in eligible US region; **overages bill automatically** |
| **Google Cloud Run** | `2M` req/mo, `360k` vCPU-sec, `180k` GiB-sec, `1 GB` NA egress | **Yes** — active GCP billing account required | Serverless (configurable up to 4+ vCPU) | **No native block volume** (`gcsfuse` object mount is NOT safe for concurrent SQLite WAL writes) | Native HTTPS + Docker | Cold start on scale-to-zero; up to 60 min timeout | **`$0.00/mo`** within free tier, **ephemeral/demo-only for SQLite**; overages bill automatically |
| **Render** | Free Web Service (`750` hrs/mo) | No card for free tier; card required for paid disks | `0.1` CPU, `512 MB` RAM | **No on Free** (`$0.25/GB/mo` disk requires paid Web Service `$7+/mo`) | Native HTTPS + Docker | Spins down after `15 min` idle (~50–60s cold start) | `$0/mo` (**ephemeral demo-only**); `$7.25+/mo` for persistent disk |
| **Railway** | One-time `$5` / 30-day trial (no card), then Free plan (`$1/mo` usage credit, `0.5 GB` RAM) | No card for trial; card for Hobby (`$5/mo`) | Shared vCPU, `0.5 GB` RAM (Free) | Volume storage billed at `~$0.15/GB/mo` (consumes credit) | Native HTTPS + Docker | Minimal | `$0` during trial / `$1` cap; `$5+/mo` for sustained pilot |
| **Hugging Face Docker Spaces** | Free basic CPU Spaces have been restricted/tightened; PRO is `$9/mo` (`$2` compute credit) | Card for PRO / persistent storage | Varies by hardware flavor | Paid persistent storage add-on | Native HTTPS + Docker | Sleeps when idle | Free tier availability uncertain; PRO `$9/mo` |

---

## 2. Primary & Fallback Recommendations
- **Primary Recommendation (Persistent Household Pilot at `$0/mo`)**: **Oracle Cloud Always Free ARM VM** (or **Google Compute Engine `e2-micro` Always Free** if the owner prefers Google Cloud and already has GCP billing with strict budget alerts). Both provide a **real local block volume** required for safe single-worker SQLite WAL persistence, zero cold starts, Docker support, and automatic HTTPS via Caddy/Nginx.
- **Fallback Recommendation (Temporary Buildathon Demo Only)**: **Render Free Web Service** (no credit card required, instant GitHub Docker deploy, public HTTPS URL) — **explicitly classified as temporary demo-only** because free Render services lack persistent disks and reset SQLite on redeploy/restart.
- **Honest Disclosure**: No major PaaS currently provides a **zero-card, zero-cost, permanently persistent** container volume. Permanent household persistence at `$0/mo` requires either OCI Always Free or GCP `e2-micro` Always Free (both require identity/card verification at account creation).

---

## 3. Official Verification Sources (Verified 2026-12-01)
- Google Cloud Free Tier (Cloud Run & Compute Engine `e2-micro`): https://cloud.google.com/free/docs/free-cloud-features
- Google Cloud Run Pricing & Volumes: https://cloud.google.com/run/pricing
- Oracle Cloud Always Free Resources: https://www.oracle.com/cloud/free/
- Render Pricing & Persistent Disks: https://render.com/pricing and https://docs.render.com/disks
- Railway Pricing: https://railway.com/pricing
- Hugging Face Spaces Pricing: https://huggingface.co/pricing
