## UC4 - End-to-end SIP set-up with lookup, confirmation and mock write

*Category:* use-case  
*Expected:* Confirmation shown before write; SIP created in store; reply SIP ID matches the store record  
*Result:* **PASS** - confirmation asked, then tool:create_sip; store record SIP100047 (INV1001, ₹12000, day 7); ID in reply=SIP100047

**Turn 1 - User:** Save for a house in 10 years, 12000 monthly, target 25 lakh  
*[intent=inform (0.87), action=show_projection]*

```text
Projection for House / home down-payment: ₹12,000/month for 10 years (total invested ₹14,40,000)
  Scenario         Rate     Projected corpus      Today value*
  Conservative     7.0%           ₹20,89,134        ₹11,66,561
  Moderate        10.0%           ₹24,78,624        ₹13,84,051
  Aggressive      12.0%           ₹27,88,069        ₹15,56,843
Target ₹25 lakh: reached only in the Aggressive scenario.
At 10.0% you would need about ₹12,103/month, or about 10 years 1 month at ₹12,000/month.
  *Today value = projected corpus in today's money after 6% p.a. inflation [KB-09].
Formula: FV = P x [((1+i)^n - 1)/i] x (1+i) [KB-02]. Sample return rates, for illustration only - returns are market-linked and not guaranteed [KB-03].
Would you like me to set up this SIP? (yes / no) - you can also change any detail first.
```

**Turn 2 - User:** yes  
*[intent=affirm (1.00), action=ask:risk_profile]*

```text
Which risk profile suits you - conservative, moderate or aggressive? For a goal 10 years away, an aggressive profile is a common choice [KB-05].
```

**Turn 3 - User:** moderate  
*[intent=inform (0.83), action=lookup:fund_catalog]*

```text
Funds that fit a moderate profile, a horizon of 10 years and ₹12,000/month:
  1. Kaveri Flexi Cap Fund - flexi cap equity, risk 4/5, min SIP ₹500, sample return 12.0% p.a.
  2. Kaveri ELSS Tax Saver Fund - elss, risk 4/5, min SIP ₹500, sample return 12.0% p.a.
  3. Kaveri Bluechip Equity Fund - large cap equity, risk 4/5, min SIP ₹500, sample return 11.0% p.a.
Reply with the option number or the fund name.
```

**Turn 4 - User:** 1  
*[intent=inform (0.36), action=ask:sip_day]*

```text
Projection for House / home down-payment: ₹12,000/month for 10 years (total invested ₹14,40,000)
  Using the sample rate for Kaveri Flexi Cap Fund: 12.0% p.a.
  Projected corpus : ₹27,88,069  (₹27.88 lakh)
  Estimated gains  : ₹13,48,069
  In today's money : ₹15,56,843 (after 6% inflation) [KB-09]
Target ₹25 lakh is reached at this rate.
Formula: FV = P x [((1+i)^n - 1)/i] x (1+i) [KB-02]. Sample return rates, for illustration only - returns are market-linked and not guaranteed [KB-03].
Great, Kaveri Flexi Cap Fund it is. On which date of the month should the SIP be debited? (any day from 1 to 28)
```

**Turn 5 - User:** on the 7th  
*[intent=inform (0.69), action=ask:investor_id]*

```text
Please share your investor ID so I can check your KYC (format INV + 4 digits, e.g. INV1001).
```

**Turn 6 - User:** INV1001  
*[intent=inform (0.75), action=confirm:create_sip]*

```text
Please review your SIP before I submit it:
  Investor        : INV1001 (Asha Verma)
  Fund            : Kaveri Flexi Cap Fund (F08)
  Monthly amount  : ₹12,000
  Debit date      : 7th of every month (first debit expected 2027-01-07)
  Goal            : House / home down-payment in 10 years (target ₹25 lakh)
  Projected corpus: ₹27,88,069 at a sample 12.0% p.a. (not guaranteed)
Shall I register this SIP? Reply 'yes' to confirm, 'no' to cancel, or tell me what to change.
```

**Turn 7 - User:** yes  
*[intent=affirm (1.00), action=tool:create_sip]*

```text
Done - the SIP service has registered your SIP. Here is the confirmation it returned:
  SIP ID      : SIP100047
  Status      : ACTIVE
  Fund        : Kaveri Flexi Cap Fund
  Amount      : ₹12,000 on the 7th of every month
  First debit : 2027-01-07
You can check it any time with "show SIP100047", or say e.g. "make it 10000" to change it.
```
