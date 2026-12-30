# How the lessons are made, and one change after the exam plan was fixed

Written on 31 December 2026, 02:40 Indian time. No adapter had been trained, and no exam result had been looked at.

**As first planned.** The untrained student makes four attempts at each of 96 practice problems (`export_job`, `unsent_buffer`, `held_lock`, `wrong_config`, seeds 100 to 123). Every step it stands before is looked up in the solved table of that problem.

**What we saw.** With 64 of the 96 problems collected, `unsent_buffer` gave 81 lessons "send what is held" and only 11 "send it again from the log". The student rarely gets as far as the second decision by itself. Trained on that, it could learn a habit in place of a judgement.

**What we changed.** Every solved practice problem gets four more attempts in which the student is led. The rule: at a step where the lesson from whole copies and the lesson from files-only copies are the same, a fixed coin decides whether that lesson is carried out in place of the student's own choice (one half). Where the two lessons differ, the student always decides alone. So the leading never favours one arm, and both arms still get the same conversations.

**Does the exam plan allow it?** The plan fixes that both adapters learn from the same conversations, in the same number and order, on practice seeds and four kinds. It does not say how the conversations come about. The exam itself is untouched. We name this change wherever the result is shown.

**Kept of each attempt.** At most two lessons where the arms part, two other commands, one look and one stop; every conversation once.
