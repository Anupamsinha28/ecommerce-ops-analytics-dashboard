# E-Commerce Operations & Customer Analytics Dashboard (Olist Brazil)

End-to-end analytics engineering, PostgreSQL star-schema modeling, statistical hypothesis testing, and multi-page Power BI specification built on the **Olist Brazilian E-Commerce Dataset** (`99,441` orders across `9` relational tables, `R$ 15.42M` delivered GMV).

---

## Key Business Metrics & Findings

| Metric | Value | Notes |
|---|---|---|
| **Delivered GMV** | **R$ 15,419,773.75** | `96,478` delivered orders (`99,441` total) |
| **Average Order Value (AOV)** | **R$ 159.83** | Delivered order grain (`price + freight_value`) |
| **On-Time Delivery Rate** | **93.23%** | Delivered on or before estimated date (`12.56` avg days) |
| **Overall Freight Ratio** | **14.26%** | Total freight `R$ 2.20M` / Delivered GMV |
| **Repeat Purchase Rate** | **3.12%** | `2,997` repeat customers out of `96,096` unique customers |
| **Average Review Score** | **4.09 / 5** | `4.16 / 5` on delivered orders |
| **Cancellation Rate** | **1.24%** | `1,234` canceled or unavailable orders |

### Statistical Findings & Paired Recommendations

1. **Delivery Delays Drive 6.75x Higher Low-Review Risk**
   - *Test:* Chi-Square ($\chi^2 = 15,086.67, p < 10^{-300}$, Cramér's $V = 0.3968$, $n = 95,824$) & Welch's t-test ($t = 56.12, p < 10^{-300}$, Cohen's $d = 0.6451$).
   - *Finding:* Late deliveries suffer a **62.36% low-review rate (1–2 stars)** vs. **9.23%** for on-time orders. Low-review orders average `-5.12` days relative to estimated delivery vs. `-13.13` days for 4–5 star orders.
   - *Recommendation:* Introduce dynamic route-level SLA buffers, automated proactive delay notifications with partial freight vouchers before breach, and seller search-ranking penalties for chronic late dispatchers.

2. **Freight Burden Has Modest Overall Impact Compared to SLA**
   - *Test:* Welch's t-test ($t = 5.41, p = 6.35 \times 10^{-8}$, Cohen's $d = 0.0534$).
   - *Finding:* Low-review orders average a `21.39%` order freight ratio vs. `20.72%` for satisfied orders—statistically significant but a much smaller effect size than delivery delays.
   - *Recommendation:* Target free-shipping cart thresholds and regional micro-fulfillment specifically at heavy, low-ASP categories rather than broad freight subsidies.

3. **Voucher Payments Show ~3x Higher Cancellation Risk**
   - *Test:* Chi-Square ($\chi^2 = 153.06, p = 5.76 \times 10^{-33}$, Cramér's $V = 0.0388$, $n = 99,437$).
   - *Finding:* Cancellation rates vary significantly by payment type: **voucher (`3.62%`)**, **boleto (`1.24%`)**, **credit_card (`1.15%`)**, **debit_card (`0.85%`)**.
   - *Recommendation:* Trigger automated expiry reminders for unpaid boleto/voucher checkouts and instant fallback payment options on declined authorizations.

---

## Architecture & Repository Structure

```text
├── data/
│   ├── raw/                  # 9 Olist CSV files (downloaded via script, gitignored)
│   └── processed/            # 9 cleaned star-schema CSVs (gitignored)
├── src/
│   ├── etl/
│   │   ├── download_data.py  # Automated Kaggle / mirror dataset downloader
│   │   ├── build_star_schema.py # Multi-table cleaning, Haversine distance, star schema
│   │   └── load_postgres.py  # PostgreSQL bulk COPY loader
│   ├── analysis/
│   │   ├── statistical_analysis.py       # EDA, Chi-Square, Welch's t-tests, charts
│   │   └── build_interactive_dashboard.py # 4-page HTML dashboard preview
│   └── run_pipeline.py       # Single CLI entrypoint
├── sql/
│   ├── 01_schema.sql         # PostgreSQL star-schema DDL + indexes
│   ├── 02_analytics_views.sql # Monthly KPI, seller, and category/region views
│   └── 03_kpi_cohort_seller_queries.sql # CTEs, window functions, cohorts, rankings
├── powerbi/
│   ├── dax_measures.dax      # Complete DAX KPI library
│   ├── olist_theme.json      # Executive Power BI theme
│   └── dashboard_spec.md     # Star-schema relationships & 4-page layout guide
├── notebooks/
│   └── 01_eda_and_hypothesis_testing.ipynb
├── reports/
│   ├── figures/              # Generated matplotlib/seaborn charts
│   ├── statistical_findings.md
│   └── dashboard_preview.html # Open in browser for interactive 4-page preview
├── docs/
│   └── interview_prep.md     # Resume-mapped interview Q&A guide
├── docker-compose.yml        # Optional local PostgreSQL 16 container
├── requirements.txt
└── tests/
    └── test_etl.py           # Unit tests for grain, Haversine, and ETL logic
```

---

## Quickstart

### 1. Create Environment & Install Dependencies
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Run End-to-End Pipeline (Download -> ETL -> SciPy Tests -> Dashboard Preview)
```powershell
python -m src.run_pipeline
```
Open `reports/dashboard_preview.html` in any browser to inspect all 4 dashboard pages interactively.

### 3. Load Star Schema into PostgreSQL
Copy `.env.example` to `.env` with your PostgreSQL credentials (or start `docker compose up -d`), then run:
```powershell
python -m src.etl.load_postgres
```
Run the analytical views and CTE/window queries in `sql/02_analytics_views.sql` and `sql/03_kpi_cohort_seller_queries.sql`.

### 4. Build the Power BI `.pbix` Dashboard
Follow [powerbi/dashboard_spec.md](powerbi/dashboard_spec.md) to connect Power BI Desktop to your `olist_ecommerce` PostgreSQL database (or `data/processed/*.csv`), import `powerbi/olist_theme.json`, and paste measures from `powerbi/dax_measures.dax`.

### 5. Run Tests
```powershell
pytest -v
```
