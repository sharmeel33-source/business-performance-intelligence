# Data-quality report

Produced by the pipeline. SYNTHETIC and REAL are listed separately.

## SYNTHETIC

| Table | Rule | Rows | Action |
|---|---|---|---|
| products | duplicate rows | 0 | removed |
| products | category spelling | 12 | standardised |
| customers | duplicate rows | 30 | removed |
| customers | segment spelling | 120 | standardised |
| customers | missing state | 45 | region set to Unknown |
| orders | duplicate rows | 0 | removed |
| orders | unreadable order date | 90 | order and its lines removed |
| orders | delivery before order | 80 | delivery date blanked |
| sales | duplicate rows | 400 | removed |
| sales | missing or non-positive quantity | 180 | removed |
| sales | line without a usable order | 224 | removed |

## REAL

| Table | Rule | Rows | Action |
|---|---|---|---|
| online_retail | rows as downloaded | 1,067,371 | sheets appended |
| online_retail | exact duplicate rows | 34,335 | removed |
| online_retail | cancellation lines | 19,104 | removed from sales |
| online_retail | zero or negative quantity or price | 6,019 | removed |
| online_retail | non-product codes (postage, fees, manual) | 4,699 | removed |
| online_retail | missing customer ID | 226,637 | kept for sales only |
| online_retail | valid sales lines | 1,003,214 | used |
