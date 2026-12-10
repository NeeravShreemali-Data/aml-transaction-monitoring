# Data profile

Source: [IBM Transactions for Anti Money Laundering (AML)](https://www.kaggle.com/datasets/ealtman2019/ibm-transactions-for-anti-money-laundering-aml),
HI-Small files, licensed under the Community Data License Agreement – Sharing 1.0. The data comes
from a multi-agent simulation of individuals, companies and banks, some of them criminal
([IBM](https://github.com/IBM/AML-Data)); it is not real banking data.

## Files

| File | Rows | Notes |
| --- | --- | --- |
| HI-Small_Trans.csv | 5,078,345 transactions | 475,664,283 bytes; matches the published size |
| HI-Small_accounts.csv | 518,581 accounts | 518,573 distinct account numbers, so the key is bank plus account |
| HI-Small_Patterns.txt | 3,209 transactions in 370 laundering attempts | 8 typologies |

## What the data contains

| Fact | Value |
| --- | --- |
| Laundering transactions | 5,177 (0.10%) |
| Dates | 1-18 September 2022; almost all activity on 1-10 September |
| 11-18 September | 1,108 transactions, 655 of them laundering |
| Currencies | 15 |
| Payment formats | Cheque, Credit Card, ACH, Cash, Reinvestment, Wire, Bitcoin |
| Self-transfers (same account both sides) | 591,212, of which 11 are laundering |
| Transactions that change currency | 72,170, of which 69,979 are self-transfers (in-wallet conversions) |
| Exact duplicate rows | 9 (kept: the data cannot say whether they are real repeats) |
| Account keys in transactions that are missing from the accounts file | 0 |

## Laundering by payment format

| Format | Laundering transactions | Share of that format |
| --- | --- | --- |
| ACH | 4,483 | 0.75% |
| Cheque | 324 | 0.02% |
| Credit Card | 206 | 0.02% |
| Cash | 108 | 0.02% |
| Bitcoin | 56 | 0.04% |
| Reinvestment | 0 | 0% |
| Wire | 0 | 0% |

87% of laundering is ACH, and wires never are. This is how the simulator generates laundering,
not a fact about real banks, so the recommended model leaves payment formats out.

## Laundering attempts in the pattern file

| Typology | Attempts |
| --- | --- |
| Cycle | 54 |
| Gather-scatter | 51 |
| Bipartite | 49 |
| Fan-out | 48 |
| Scatter-gather | 44 |
| Stack | 43 |
| Random | 41 |
| Fan-in | 40 |

Not every laundering transaction is in the pattern file: in the test days, 960 of the 2,523
laundering transactions belong to no listed pattern.

## Exchange rates implied by the data

Units of each currency per US dollar: the median rate of transactions paid in US dollars and
received in that currency.

| Currency | Per US dollar | Observations |
| --- | --- | --- |
| Australian Dollar | 1.4128 | 1,391 |
| Bitcoin | 0.000084214764 | 1,496 |
| Brazil Real | 5.6465 | 757 |
| Canadian Dollar | 1.3193 | 1,531 |
| Euro | 0.8534 | 15,838 |
| Mexican Peso | 21.1431 | 911 |
| Ruble | 77.804 | 1,934 |
| Rupee | 73.444 | 2,310 |
| Saudi Riyal | 3.7511 | 838 |
| Shekel | 3.377 | 2,204 |
| Swiss Franc | 0.915 | 2,507 |
| UK Pound | 0.7742 | 2,489 |
| Yen | 105.4 | 2,027 |
| Yuan | 6.6976 | 2,547 |

## Limits

- Synthetic: the labels are complete, while real banks never learn about most laundering.
- American-style dollar amounts and a simulated world, not Canadian customers.
- Ten days of main activity: enough to tune and test, too short for seasonality.
