## UC2 - Multi-turn guided planning (missing details asked one by one)

*Category:* use-case  
*Expected:* Asks horizon, then monthly amount, then shows projection  
*Result:* **PASS** - actions=['ask:horizon_months', 'ask:monthly_amount', 'show_projection']; horizon=240 m, monthly=15000

**Turn 1 - User:** I want to plan for my retirement  
*[intent=plan_goal (0.94), action=ask:horizon_months]*

```text
Got it - goal: Retirement.
In how many years do you need this money? (e.g. '10 years' or 'by 2035')
```

**Turn 2 - User:** 20 years  
*[intent=inform (0.83), action=ask:monthly_amount]*

```text
Got it - goal: Retirement, horizon: 20 years.
How much can you invest every month? (minimum ₹500)
```

**Turn 3 - User:** 15k per month  
*[intent=inform (0.76), action=show_projection]*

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
