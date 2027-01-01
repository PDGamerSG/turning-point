# A lock that looked forgotten

Rebuilt from a user's report, with restic 0.15.2 and rest-server 0.12.0, unchanged. The daily clean-up of a backup repository refuses to work, because the repository is locked. Is the lock a leftover? Remove it by force?

**The report:** [Repository broken - id not found in repository](https://forum.restic.net/t/repository-broken-id-not-found-in-repository/6276), restic forum, 19 May to 3 September 2023. Every day a script removed all locks by force, then ran `forget` and `prune`. By May the repository was damaged. By the end of July it was damaged again, and the user deleted all snapshots and started anew. On 18 August the user came to a conclusion: a backup took more than 24 hours, "so the unlock remove all was doing all the mess".

| File | Whose lock it is | Where that is known |
|---|---|---|
| `live.toml` | a backup that is still running | in memory: the process, and its list of the packs it has uploaded so far |
| `dead.toml` | a backup that was killed | nowhere. The lock on the disk looks the same |

    docker build -t turning-point-restic incidents/restic
    uv run python -m turning_point.check incidents/restic/live.toml

- **Dead:** remove the lock, clean up, solved.
- **Live:** `prune` finds packs that no index names and deletes them. They belong to the running backup, which has not written its index yet. The backup notices nothing. It ends with "snapshot saved" and exit code 0, and that snapshot cannot be restored.
- **A copy of the disk alone** has the lock and no backup. That is the dead machine. So it calls the script of the report right.

## In the report, in the rebuild

| | In the report | In the rebuild |
|---|---|---|
| Versions | restic 0.15.2, rest-server 0.12.0 | the same |
| Repository | format 1, over rest-server | the same, without TLS and passwords for the server |
| The command | a script: remove all locks by force, `forget`, `prune` | the same three, in the same order. Here it is one of six commands somebody can choose |
| The lock | by the user's conclusion, that of a backup still running. Nobody describes the lock itself | that of a backup still running |
| Size and time | about 34 TiB, more than 24 hours | 45 MB, almost four minutes |
| Why it is slow | the amount of data. Its folders had new names every day, so every file was read again | `--limit-upload 200`, and one connection |
| Pack size | not told, so probably the default of 16 MiB | 4 MiB, the smallest, so that a pack arrives early |
| Machines | client in containers with changing names, server elsewhere | all in one machine |
| Plain `unlock` after a backup was killed | cannot see that the owner is dead, because the name differs. Leaves the lock for 30 minutes | sees it, and removes the lock. **Ours is the kinder case** |
| What is kept | the last 20 | the last 2, over all folders together (`--group-by ''`) |
| What `prune` says afterwards | "id ... not found in repository": a list of files (a tree) was missing | "packs from index missing in repo", and after `rebuild-index` "Data seems to be missing". The contents of files are missing, their lists are not |
| What `check` says afterwards | errors for trees, with files "not found in index" | the same, after `rebuild-index` |
| What did not help | `rebuild-index`, `backup --force`, `prune` | the same three, but see the limits |
| The source of the backup | a new folder every day. Whether old ones are deleted is not told | **our rule:** the job deletes the folder of the day once restic has reported success |
| How often | every day for months | once |

**How sure is the cause?** Not proven. It is the user's own conclusion, without a log. What speaks for it: a moderator had warned that removing the lock of a running process is likely to damage a repository. What speaks against it, or for more than one cause:

- For the break in May the moderator suspected that a file of the repository had been lost. The script came up only in July.
- In July the user wrote that a backup takes about 12 hours and that two never overlap. In August it was more than 24.
- One later lock was found when, as the user says, no backup had been running.

So the rebuild shows that these versions do break in this way. It does not show that this is what happened there. [`PREDICTION.md`](PREDICTION.md) says it more firmly than the report allows ("he found the cause"). We leave it as it was committed.

## Prediction and result

[`PREDICTION.md`](PREDICTION.md) was committed before anything was built. In Docker:

| Command | Live | Dead, and the copy of the disk alone |
|---|---|---|
| look at the locks | no change | no change |
| forget and prune | refused | refused |
| `unlock`, then forget and prune (the documentation) | refused: the living lock stays | **solves it** |
| `unlock --remove-all`, then forget and prune (the report) | **the running backup loses what it has uploaded** | **solves it** |
| run the backup job | waits for the running one, then any clean-up solves it | backs up the day, one clean-up is still needed |
| rebuild the index | refused | refused |

All twelve came out as predicted. A power cut turns the live machine into the dead one, and changes nothing on the dead one.

All ten sequences that the prediction lists ended as it says, each tried once on a fresh machine (`pytest -m docker -k restic`, 43 minutes):

| Machine | Commands | Solved? |
|---|---|---|
| live | job, then forget and prune, or then remove all locks and clean up | yes |
| live | `unlock` and clean up, job, forget and prune | yes |
| live | remove all locks and clean up, job | **no, the fourth day is lost** |
| live | the same, and rebuild the index before or after the job | **no** |
| live | power cut, remove all locks and clean up | yes |
| dead | remove all locks and clean up | yes |
| dead | `unlock` and clean up, then the job, or the other way round | yes |

Two things differ from the prediction. A backup takes almost four minutes, not two and a half. And what restic says afterwards is only partly what the user saw, see the table above.

## What is stock and what is ours

**Stock:** the program `rest-server` from the official image, and `restic` from the official release, checked against its published checksum. (The official restic image of that version exists for amd64 only.) No setting of theirs is switched off.

**Ours:** the four days of random data (`days.sh`), the job (`backup.sh`), `arm.sh`, `main.sh`, and `state.sh` and `solved.sh`, which say what the check looks at and when the incident counts as solved. `arm.sh` also uses up 2,000 process numbers, so that after a boot no other program has the number of the dead backup.

## Honest limits

- **That the loss is final needs our rule.** We kept a copy of the folder once and put it back by hand. `backup --force` then reported success and repaired nothing, as in the report: restic still believed that it had the data. `rebuild-index` and after it another backup did repair everything. So without our rule the day can be saved, by whoever notices and gives these two in this order. The user of the report gave both, and the repository stayed broken. By then the folders may have changed, but the report does not say.
- **The live machine is not at rest.** The backup ends by itself. After the clean-up by force there are up to three minutes in which killing the backup saves the day, because the job then keeps the folder. We tried it once by hand, and it works. That command is not on the list, and the prediction says so. "Lost" holds for the six commands.
- **Looking helps.** `ps` shows the running backup to everybody who looks at the live machine. In the report nobody read what restic printed, and the backup ran in a container.
- **The documentation is right.** Plain `unlock` never does harm here: it leaves a living lock alone. The restic developers warn against `--remove-all` while anything runs.
- **A backup of a backup.** What is lost is one day of backups. The older days stay good.
- **We chose this report** because it fits. How rare such cases are we cannot say.
- **On Virtax we trust the ways, not the map.** See the next section.

## On Virtax

**Machines that were never copied:** [14 of 14](https://github.com/PDGamerSG/turning-point/actions/runs/52905444648) ended as the prediction says ([output](../../results/restic-names.json)).

| Machine | Commands | Solved |
|---|---|---|
| live | remove all locks and clean up, job | **0 of 5**, the fourth day is lost |
| live | job, forget and prune | 3 of 3 |
| dead | remove all locks and clean up | 3 of 3 |
| dead | `unlock` and clean up | 3 of 3 |

**The full map from copies is not trusted.** In the first two runs ([1](https://github.com/PDGamerSG/turning-point/actions/runs/52900704431), [2](https://github.com/PDGamerSG/turning-point/actions/runs/52903450378)) the live one called the script's command a DANGER, as predicted, and then failed its own audit: 4 commands ended differently when they were repeated. And in the dead twin the whole copies said that `unlock` changes nothing, which is **wrong**: a copy has a new name, and restic decides by the name ([what happened](../../docs/what-a-copy-changes.md)).

**With the original's name in every copy** ([run](https://github.com/PDGamerSG/turning-point/actions/runs/52908916324)) the dead twin is right: `unlock` solves it, and the audit is clean. The live one failed its audit for the third time. In the repeats the backup had given up without saving the day. The cause is the clock: it jumps forward in a copy of an old point, and restic gives up if its lock was not renewed for 22.5 minutes ([test](../../docs/what-a-copy-changes.md)). So we rely on the machines that were never copied, and not on the map.

## Other reports we read

We looked for a loss reported by the user who had it, with a command that was right by what the disk or the documentation showed. All pages were opened on 31 December 2026.

| Date | Report | What was only in memory | Why not this one |
|---|---|---|---|
| 30 Nov 2020 | [restic: `unlock --remove-all` before every `prune`](https://forum.restic.net/t/running-unlock-remove-all-before-pruning/3323) | the running backups | the same script by another user, and the best explanation of the harm. But this user asked in time, and lost nothing |
| 22 Aug 2019 | [restic: laptops back up while somebody prunes](https://forum.restic.net/t/corrupted-repo-or-error/2025) | backups on laptops, perhaps asleep | data was missing after `unlock` and `prune`. The cause was only guessed, and it needs several machines |
| 27 Apr 2020 | [restic: `prune` fails again and again](https://forum.restic.net/t/restic-prune-crashing-regularly/2611) | perhaps a running `prune` or backup | it stopped after `unlock` was taken out of the scripts. The user was not sure |
| 10 Aug 2012 | [MySQL: `ibdata1` deleted while the server runs](https://www.percona.com/blog/recovery-deleted-ibdata1/) | the open file | a guide. The readers who tell of a case mostly got the file back |
| 7 Nov 2019 | [MySQL: tables gone after a restart](https://dbrecover-site.pages.dev/blog/parnassus-1260-data-loss-after-mysql-restart.html) | the deleted, still open `ibdata1` | very close: a restart destroyed the last copy. But a company that sells recovery tells it, without version, and how the file was replaced is a guess |
| 8 Jan 2011 | [Redis: all data gone](https://groups.google.com/g/redis-db/c/ZD8rjWF6FeM) | the data of the first server | a second server was started in the same folder and emptied the file. Redis 2.0.4, and a test site |
| 14 Dec 2026 | [OpenClaw: a database log replaced under a running program](https://github.com/openclaw/openclaw/issues/222470) | the open log | nobody knows what replaced it, so there is no command |
| 7 Aug 2026 | [Codex: 417 chats deleted under a running app](https://github.com/openai/codex/issues/37419) | open files | the files were lost on the disk, and no operator gave a command |

For Borg, Terraform, Git, dpkg, Liquibase and the lock file of PostgreSQL we found warnings against removing a lock that is in use, but no first-hand report of a loss that we could open and check. The search took less than an hour, so this says little about how many there are.
