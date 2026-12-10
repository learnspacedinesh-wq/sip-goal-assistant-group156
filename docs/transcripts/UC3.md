## UC3 - Correction after a fund is chosen re-checks dependent values

*Category:* use-case  
*Expected:* Horizon 20y->3y recorded; projection recomputed; Nifty fund (min 5y) rejected and suitable funds re-offered  
*Result:* **PASS** - correction 240->36 months; fund cleared=True; projection horizon=36 m; suitable funds re-offered=True

**Turn 1 - User:** Retirement in 20 years with 15000 per month  
*[intent=inform (0.96), action=show_projection]*

```text
Projection for Retirement: ₹15,000/month for 20 years (total invested ₹36,00,000)
  Scenario         Rate     Projected corpus      Today value*
  Conservative     7.0%           ₹78,59,481        ₹24,50,623
  Moderate        10.0%         ₹1,14,85,454        ₹35,81,219
  Aggressive      12.0%         ₹1,49,87,219        ₹46,73,086
  *Today value = projected corpus in today's money after 6% p.a. inflation [KB-09].
Formula: FV = P x [((1+i)^n - 1)/i] x (1+i) [KB-02]. Sample return rates, for illustration only - returns are market-linked and not guaranteed [KB-03].
Would you like me to set up this SIP? (yes / no) - you can also change any detail first.
```

**Turn 2 - User:** yes  
*[intent=affirm (1.00), action=ask:risk_profile]*

```text
Which risk profile suits you - conservative, moderate or aggressive? For a goal 20 years away, an aggressive profile is a common choice [KB-05].
```

**Turn 3 - User:** moderate  
*[intent=inform (0.83), action=lookup:fund_catalog]*

```text
Funds that fit a moderate profile, a horizon of 20 years and ₹15,000/month:
  1. Kaveri Flexi Cap Fund - flexi cap equity, risk 4/5, min SIP ₹500, sample return 12.0% p.a.
  2. Kaveri ELSS Tax Saver Fund - elss, risk 4/5, min SIP ₹500, sample return 12.0% p.a.
  3. Kaveri Bluechip Equity Fund - large cap equity, risk 4/5, min SIP ₹500, sample return 11.0% p.a.
Reply with the option number or the fund name.
```

**Turn 4 - User:** nifty  
*[intent=inform (0.48), action=ask:sip_day]*

```text
Projection for Retirement: ₹15,000/month for 20 years (total invested ₹36,00,000)
  Using the sample rate for Kaveri Nifty 50 Index Fund: 10.5% p.a.
  Projected corpus : ₹1,22,63,952  (₹1.23 crore)
  Estimated gains  : ₹86,63,952
  In today's money : ₹38,23,958 (after 6% inflation) [KB-09]
Formula: FV = P x [((1+i)^n - 1)/i] x (1+i) [KB-02]. Sample return rates, for illustration only - returns are market-linked and not guaranteed [KB-03].
Great, Kaveri Nifty 50 Index Fund it is. On which date of the month should the SIP be debited? (any day from 1 to 28)
```

**Turn 5 - User:** make it 3 years instead  
*[intent=inform (0.37), action=lookup:fund_catalog]*

```text
Updated your horizon from 20 years to 3 years.
Note: Kaveri Nifty 50 Index Fund is meant for horizons of at least 5 years. So I can't use that fund.
Projection for Retirement: ₹15,000/month for 3 years (total invested ₹5,40,000)
  Scenario         Rate     Projected corpus      Today value*
  Conservative     7.0%            ₹6,02,445         ₹5,05,825
  Moderate        10.0%            ₹6,31,950         ₹5,30,597  <- your profile
  Aggressive      12.0%            ₹6,52,615         ₹5,47,948
  *Today value = projected corpus in today's money after 6% p.a. inflation [KB-09].
Formula: FV = P x [((1+i)^n - 1)/i] x (1+i) [KB-02]. Sample return rates, for illustration only - returns are market-linked and not guaranteed [KB-03].
Funds that fit a moderate profile, a horizon of 3 years and ₹15,000/month:
  1. Kaveri ELSS Tax Saver Fund - elss, risk 4/5, min SIP ₹500, sample return 12.0% p.a.
  2. Kaveri Balanced Advantage Fund - hybrid, risk 3/5, min SIP ₹1,000, sample return 9.0% p.a.
  3. Kaveri Corporate Bond Fund - debt, risk 2/5, min SIP ₹1,000, sample return 7.0% p.a.
Reply with the option number or the fund name.
```
