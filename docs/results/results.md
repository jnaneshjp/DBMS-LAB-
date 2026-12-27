# Results

Measured on 26 December 2026 on 13th Gen Intel(R) Core(TM) i7-1360P, with PostgreSQL 16 in Docker. All data is synthetic.

## What the first rules missed

Standard rings, seed 42, 105,307 payments: 167 of 189 ring accounts were HIGH.

| Below HIGH | Role | Score | Rules that fired |
|---|---|---|---|
| 22 | MIDDLE | 35 | PASS_THROUGH |

## First rules and improved rules

Seeds 101 to 105 added together, about 105,000 payments each. Payments per dataset: 104,236 to 105,619. The rules were not changed after these results.

| Rings | Rules | Precision at HIGH | Recall at HIGH | Recall at MEDIUM or above | F1 | Innocent at HIGH | Innocent at MEDIUM or above |
|---|---|---|---|---|---|---|---|
| Standard | First | 100.0% | 87.8% | 100.0% | 0.935 | 0 | 504 |
| Standard | Improved | 100.0% | 100.0% | 100.0% | 1.000 | 0 | 689 |
| Slow | First | 100.0% | 17.9% | 19.9% | 0.304 | 0 | 504 |
| Slow | Improved | 100.0% | 100.0% | 100.0% | 1.000 | 0 | 689 |
| Old accounts | First | 100.0% | 32.7% | 100.0% | 0.493 | 0 | 504 |
| Old accounts | Improved | 100.0% | 81.6% | 100.0% | 0.899 | 0 | 681 |
| Small withdrawals | First | 100.0% | 84.2% | 98.1% | 0.914 | 0 | 504 |
| Small withdrawals | Improved | 100.0% | 100.0% | 100.0% | 1.000 | 0 | 690 |
| No shared device | First | 100.0% | 86.5% | 100.0% | 0.928 | 0 | 504 |
| No shared device | Improved | 100.0% | 100.0% | 100.0% | 1.000 | 0 | 684 |
| All together | First | none | 0.0% | 0.0% | 0.000 | 0 | 505 |
| All together | Improved | none | 0.0% | 100.0% | 0.000 | 0 | 689 |

### What still beats the improved rules

| Rings | Accounts below HIGH | Role | Score | Rules that fired |
|---|---|---|---|---|
| Old accounts | 126 | MIDDLE | 35 | PASS_THROUGH |
| Old accounts | 63 | FIRST | 35 | PASS_THROUGH |
| All together | 607 | MIDDLE | 35 | PASS_THROUGH |
| All together | 200 | FIRST | 35 | PASS_THROUGH |
| All together | 197 | COLLECTOR | 35 | PASS_THROUGH |
| All together | 3 | COLLECTOR | 50 | AMOUNT_ZSCORE + PASS_THROUGH |

## The full dataset

30,205 accounts, 1,085,485 payments, 40 standard rings, seed 42.

| Rings | Rules | Precision at HIGH | Recall at HIGH | Recall at MEDIUM or above | F1 | Innocent at HIGH | Innocent at MEDIUM or above |
|---|---|---|---|---|---|---|---|
| Full, standard | First | 100.0% | 91.1% | 100.0% | 0.954 | 0 | 606 |
| Full, standard | Improved | 100.0% | 100.0% | 100.0% | 1.000 | 0 | 641 |

`trace_funds` reached 203 of 203 ring accounts, and every account of 40 of 40 rings. The rings withdrew ₹7,711,000, and the trace marks ₹7,711,000 of it as stolen.

## Speed

1,085,785 payments. The middle of three runs. Indexes dropped for the slow side: txn_from_time, txn_to_time.

| Query | Without indexes | With indexes | Times faster |
|---|---|---|---|
| Trace of one theft | 1,102.8 ms, 124,257 blocks | 1.79 ms, 485 blocks | 616 |
| Check of one payment, all six rules | 955.88 ms, 173,497 blocks | 1.12 ms, 107 blocks | 853 |

Posting one payment, with detection and commit: median 5.08 ms, 95th percentile 8.92 ms, over 300 payments.
