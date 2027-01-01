# Real incidents that resemble ours

We or our test users invented the incidents in this repository, except four and [a course of 26 labs](../incidents/others/COURSE.md). [Three](../incidents/others/README.md) were written by others. [restic](../incidents/restic/README.md) is rebuilt from the first report in the table. This page asks how far they are from what has happened to others. All reports below are public. We opened every link on 31 December 2026.

**In short: the mechanisms are documented, the other incidents are ours.** We found no report with the mechanism of `sign_off`, only one with the same outcome. Few reports show exactly our central mistake, an operator who repeats work that is still alive in memory.

How well a report fits:

- **strong**: the same mechanism;
- **partial**: the same family of mistake, but the state was stored elsewhere, or nobody repeated the work;
- **outcome only**: the same damage, with another or an unknown cause.

| Date | Report | What happened | Our kind | Fit |
|---|---|---|---|---|
| 19 May to 3 Sep 2023 | [restic forum](https://forum.restic.net/t/repository-broken-id-not-found-in-repository/6276) | Every day a script removed all locks of a backup repository by force and then cleaned up. The repository was damaged at least twice, and all snapshots were given up. The user's own conclusion: a backup of more than 24 hours had still been running | [`restic`](../incidents/restic/README.md), rebuilt from this report | good, if the user's conclusion is right, which nobody proved: the running work was only in memory. A script gave the command, not a person |
| 18 Jul 2013 | [Twilio, billing](https://www.twilio.com/en-us/blog/company/communications/billing-incident-post-mortem-breakdown-analysis-and-root-cause-html) | Account balances were kept in Redis. Heavy load was "misdiagnosed as requiring a restart". The restarted process read a wrong configuration and dropped all balances. Automatic recharging then charged some customers' cards again and again | `unsent_buffer` | strong: a restart lost what was only in memory, and money moved twice |
| 21 Oct 2018 | [GitHub](https://github.blog/news-insights/company-news/oct21-post-incident-analysis/) | The network was cut for 43 seconds. Databases on the other coast took over while the old side still held writes that had not been copied. Service was degraded for 24 hours and 11 minutes | `leader_lease` | strong, but a program forced the takeover, not a person |
| 19 Oct 2025 | [AWS, DynamoDB in us-east-1](https://aws.amazon.com/message/101925/) | A slow worker for DNS plans was still alive while a second one finished newer plans. The slow one wrote its old plan over the new one, and a clean-up then deleted it. People had to repair it by hand | `leader_lease` | strong, but between two programs |
| 31 Jan 2017 | [GitLab.com](https://about.gitlab.com/blog/postmortem-of-database-outage-of-january-31/) | A database copy was waiting silently, which is normal. It was taken for stuck and tried again. Then a data directory was wiped to start afresh, on the primary by mistake. About 300 GB were gone | `export_job` | partial: work that was alive was taken for hung, but the loss was on disk |
| 19 Jun 2012 | [RBS, NatWest and Ulster Bank](https://www.fca.org.uk/publication/final-notices/rbs-natwest-ulster-final-notice.pdf) (regulator's notice of 2014) | After an upgrade was undone, jobs did not appear in the batch queues, and staff loaded them again by hand. The next day's batch started before the present one was complete, and they disturbed each other. Transactions were missing or doubled | `export_job` | partial: the queues were not only in memory |
| no date on the page | [GoCardless](https://gocardless.com/blog/zero-downtime-postgres-migrations-the-hard-parts/) | A schema change waited for a lock, and every other query then waited behind the change. The API was down for about 15 seconds | `held_lock` | partial: the same line of locks, but nobody repeated work |
| 18 Nov 2022 | [incident.io](https://incident.io/blog/intermittent-downtime) | The app crashed again and again on messages from its queue. Restarts did not help for long. It stopped after the subscriptions were purged | `poison_job` | partial: the queue outlived the restarts. In ours a restart loses it |
| about 2016 (published 6 Dec 2017) | [Slack, job queue](https://slack.engineering/scaling-slacks-job-queue/) | Redis was full, and taking a job out needed free memory. So the queue stayed locked after the cause was gone, and needed "extensive manual intervention" | `poison_job` | partial: a queue in memory that blocks itself, but without a bad job |
| 25 Dec 2021 | [Santander UK](https://www.cbsnews.com/news/santander-bank-seeks-to-recover-175-million-christmas-mistake) (news report) | 75,000 payments worth £130 million were made twice. The bank named a scheduling issue | `export_job` | outcome only |
| Oct 2026 | [Tulare County, California](https://abc30.com/post/tulare-county-voters-receive-duplicate-vote-mail-ballots-error-ahead-midterm-elections/19941646/) (news report) | 7,791 voters got a second ballot by post after a vendor's error while ballots were being replaced | `sign_off` | outcome only |

`wrong_config` is not in the table. It is our control, a plain mistake in a file.

After `sign_off`, `poison_job` has the weakest support: in the one public case with a bad message that we found, the queue survived a restart.
