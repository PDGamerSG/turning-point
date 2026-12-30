# Follow-up questions

These are not part of the exam fixed in [exam-plan.md](exam-plan.md). They were added on 31 December 2026, before any exam result was known, and are reported apart from it.

## 1. Is telling as good as teaching?

If one sentence in the prompt gives the same result, nobody needs to train a model for this. So the untrained student sits the same 168 problems with the whole lesson in its instructions: work in progress lives in the memory of a service; if it is still alive, let it continue; if it is gone, start it again. The arm is called `base-told`. Nothing else differs from `base`.

## 2. What if services are stopped politely before the files are copied?

Our files-only copies are what a copy of the disk gives: flushed, but the services did not know. Some systems stop the services first. The solved tables already hold that case: follow `svc stop` for every service, then the power cut.

In `export_job` and `unsent_buffer` with the work alive, such a copy does **not** give the wrong advice "do it again". It shows the problem as solved, because the polite stop itself finished the work. So our finding is about plain disk copies. A polite stop avoids the wrong label here, but it does so by changing the machine it was meant to save.
