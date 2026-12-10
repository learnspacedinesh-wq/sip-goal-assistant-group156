## UC1 - Goal stated with several details in one message

*Category:* use-case  
*Expected:* All 4 details extracted in one turn; projection shown with gap analysis; moderate corpus equals formula value  
*Result:* **PASS** - 4 slots in 1 turn: goal=child_education, target=2500000, horizon=144 m, monthly=8000; action=show_projection; moderate corpus=2229932.2 (formula 2229932.2)

**Turn 1 - User:** I want to save 25 lakh for my daughter's education in 12 years, I can invest 8000 a month  
*[intent=inform (0.60), action=show_projection]*

```text
Projection for Child's education: ₹8,000/month for 12 years (total invested ₹11,52,000)
  Scenario         Rate     Projected corpus      Today value*
  Conservative     7.0%           ₹18,08,046         ₹8,98,543
  Moderate        10.0%           ₹22,29,932        ₹11,08,208
  Aggressive      12.0%           ₹25,78,017        ₹12,81,196
Target ₹25 lakh: reached only in the Aggressive scenario.
At 10.0% you would need about ₹8,969/month, or about 12 years 10 months at ₹8,000/month.
  *Today value = projected corpus in today's money after 6% p.a. inflation [KB-09].
Formula: FV = P x [((1+i)^n - 1)/i] x (1+i) [KB-02]. Sample return rates, for illustration only - returns are market-linked and not guaranteed [KB-03].
Would you like me to set up this SIP? (yes / no) - you can also change any detail first.
```
