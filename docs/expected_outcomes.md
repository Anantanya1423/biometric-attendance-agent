# Expected Outcomes and How to Measure Them

| Outcome | Where it is demonstrated | How to measure in a real pilot |
|---|---|---|
| Working prototype that answers attendance queries correctly | Query Agent + RAG (`backend/attendance_agent.py`) | Test set of queries with known answers; report % correct |
| Automatic alerts for students nearing shortage | Notifier Agent ("send alerts") | Alerts sent vs. students who actually fell short |
| Fewer repetitive manual queries at the college office | Impact tab in the web demo | Weekly office query count before vs. during pilot |
| Faster dispute resolution with a clear audit trail | Dispute workflow + audit log | Median time from dispute raised to resolved, before vs. after |
| Better transparency for students | Student view: own record, absent days, dispute status | Short student survey after pilot |

Note: the demo uses synthetic data. Numbers in the web demo (e.g. "minutes saved") are illustrative counters, not experimental results.
