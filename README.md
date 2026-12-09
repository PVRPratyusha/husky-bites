# Husky Bites: MySQL implementation

**Live demo:** [husky-bites-nine.vercel.app](https://husky-bites-nine.vercel.app) (Flask app on Vercel, MySQL database on Railway)

A database for campus food trucks and fixed food stores. Customers can find the nearest, best-rated outlet that is open now, and vendors can analyse where and when they sell, what their supplies cost, and whether they make a profit.

## Requirements

- MySQL 8.0.16 or later (CHECK constraints are enforced from this version on)
- MySQL Workbench, or the `mysql` command-line client
- Python 3.8 or later, only to regenerate the data (standard library, nothing to install)

## Run order

| # | File | What it does |
|---|---|---|
| 1 | `schema.sql` | Drops and recreates the `husky_bites` database with all 22 tables |
| 2 | `data.sql` | Loads about 103,000 rows in one transaction (1–10 minutes) |
| 3 | `views.sql` | Creates 5 views (outlet summary, order details, vendor performance, menu item profile, customer activity) |
| 4 | `procedures.sql` | Creates 6 stored procedures (place, complete and cancel orders; refresh ratings; outlet search; vendor report) |
| 5 | `validation.sql` | Runs 24 business-rule checks; every result should be 0 |
| 6 | `queries.sql` | 27 analytical queries (Q0–Q26) |
| 7 | `procedures_demo.sql` | Optional: demonstrates and tests every procedure, then restores the data |

Load `schema.sql` and `data.sql` with the command-line client (Workbench's *Run SQL Script* tool fails on macOS with "expected str instance, bytes found"):

```
mysql -u root -p < schema.sql
mysql -u root -p < data.sql
```

(Leave out `-p` if root has no password. On a Homebrew installation the client is `/opt/homebrew/bin/mysql`.) Open the other files in Workbench and run them with the ⚡ button.

## Regenerating the data

```
python3 generate_data.py
```

This writes `data.sql` into the current folder. The seed is fixed (6700), so the same data is produced every time.

## Other documents

| File | Contents |
|---|---|
| `logical_model_addendum.md` | The 10 tables added to the Milestone 3 logical model, and every change to it |
| `challenges_log.md` | Problems met during implementation and how they were solved |
| Milestone 1–3 PDFs | Proposal, conceptual model (EER + UML), logical model |
