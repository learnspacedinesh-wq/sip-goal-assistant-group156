## UC5 - Modify an existing SIP with an ambiguous reference

*Category:* use-case  
*Expected:* Lists both SIPs of INV1002, user picks #2, re-projection + confirmation, amount updated to ₹3,000  
*Result:* **PASS** - listed 2 SIPs for choice; confirmed; SIP100046 amount now ₹3000 (history [2000, 3000])

**Turn 1 - User:** I want to increase my SIP  
*[intent=modify_sip (0.94), action=ask:modify_id]*

```text
Which SIP would you like to change? Please give the SIP ID (e.g. SIP100045) or your investor ID.
```

**Turn 2 - User:** INV1002  
*[intent=inform (0.88), action=clarify:sip_choice]*

```text
INV1002 has 2 active SIPs - which one do you want to change?
  1. SIP100045 - Kaveri Nifty 50 Index Fund, ₹5,000/month on the 5th, status ACTIVE
  2. SIP100046 - Kaveri Corporate Bond Fund, ₹2,000/month on the 10th, status ACTIVE
```

**Turn 3 - User:** 2  
*[intent=inform (0.54), action=ask:modify_change]*

```text
Found it: SIP100046 - Kaveri Corporate Bond Fund, ₹2,000/month on the 10th, status ACTIVE.
What would you like to change - the monthly amount or the debit date?
```

**Turn 4 - User:** make it 3000  
*[intent=unknown (0.18), action=confirm:modify_sip]*

```text
Please review the change to SIP100046 (Kaveri Corporate Bond Fund):
  Monthly amount : ₹2,000 -> ₹3,000
  Projection for the remaining 2 years 1 month at 7.0% p.a.: ₹53,975 -> ₹80,962 (sample rate, not guaranteed)
Shall I submit this change? Reply 'yes' to confirm or 'no' to cancel.
```

**Turn 5 - User:** yes  
*[intent=affirm (1.00), action=tool:modify_sip]*

```text
Done - the SIP service updated SIP100046 (Kaveri Corporate Bond Fund): amount ₹2,000 -> ₹3,000.
Current record: ₹3,000/month on the 10th, status ACTIVE.
```
