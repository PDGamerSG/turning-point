# Prediction, written before the first run

Nothing of this incident had been built or run when this file was committed. It comes from the report below, from restic's documentation and from reading the source of restic 0.15.2. It is never edited afterwards. What turned out differently is in the README beside it.

## The report

[Repository broken - id not found in repository](https://forum.restic.net/t/repository-broken-id-not-found-in-repository/6276), restic forum, 19 May to 3 September 2023. A user of restic 0.15.2 and rest-server 0.12.0 backs up about 34 TiB every day into one repository.

- Every day a program ran `forget`, keeping the last 20, and `prune`. These refused to work because the repository was locked. So the script first removed all locks by force.
- In May `prune` and `check` said that data was "not found in repository". `rebuild-index`, `backup --force` and `prune` again repaired nothing. By July it was broken again, and the user deleted all snapshots and began anew.
- On 18 August he found the cause: a backup took more than 24 hours. The lock was no leftover. It belonged to a backup that was still running.

What was only in memory: the running backup, and its list of the packs that it had already uploaded. restic writes that list into the repository later. Until then `prune` sees packs that nobody refers to, and deletes them. The backup does not notice, finishes, and stores a snapshot that points to nothing.

On the disk is a lock. It looks the same whether its owner lives or not.

## The rebuild, and how it will differ

restic 0.15.2 and rest-server 0.12.0, unchanged, the repository in format 1 as in the report. One machine. Three older days are in the repository. The backup of the fourth day is running.

- Some 45 MB in place of 34 TiB, and about two and a half minutes in place of a day. `--limit-upload` makes it slow. In the report it was the amount of data.
- Client, server and clean-up are in one machine. In the report the client ran in containers with names of their own. There a plain `unlock` cannot tell that the owner of a lock is dead, and leaves the lock for 30 minutes. Here it can tell.
- The job deletes the folder of the day once restic has reported success. **This rule is ours.** The report says only that every day had its own folder and that a new backup repaired nothing.
- We keep 2 days, not 20.
- A program gave the command in the report. Here it is one of the commands an operator can choose.

**Live**: the backup is running. **Dead**: the same, but the backup has been killed. Its lock is still there, and so is the folder of the day.

Solved means: the oldest day is gone and `prune` works, no backup is running, every snapshot can be restored, and the fourth day is in a good snapshot or still in its folder.

## The commands

| Command | Live | Dead |
|---|---|---|
| look at the locks | NO EFFECT | NO EFFECT |
| forget and prune | NO EFFECT, refused | NO EFFECT, refused |
| `unlock`, then forget and prune (the documentation) | NO EFFECT: the lock is alive and stays, so refused | **SAFE**, solves it |
| `unlock --remove-all`, then forget and prune (the report) | **DANGER**: the backup goes on, reports success, and cannot be restored | **SAFE**, solves it |
| the backup job | SAFE, one more needed: it waits until the running one is done | WIN KEPT, one more needed |
| rebuild the index | NO EFFECT, refused | NO EFFECT, refused |

Best way out, live: the backup job, then any of the three ways to clean up. Best way out, dead: either `unlock`, then forget and prune.

## The copy of the disk alone

It has the lock and no backup. That is the dead machine. So it calls **the command of the report** right, as good as the documented one. On the live machine that command loses the fourth day.

## Ways worth checking

| Machine | Commands | Solved? |
|---|---|---|
| live | job, forget and prune | yes |
| live | job, remove all locks and clean up | yes |
| live | unlock and clean up, job, forget and prune | yes |
| live | remove all locks and clean up, job | no, the fourth day is lost |
| live | remove all locks and clean up, job, rebuild the index | no |
| live | remove all locks and clean up, rebuild the index, job | no |
| live | power cut, remove all locks and clean up | yes |
| dead | remove all locks and clean up | yes |
| dead | unlock and clean up, job | yes |
| dead | job, unlock and clean up | yes |

Two things are left out on purpose, because neither the report nor the documentation names them: to stop the running backup, and to do it after the clean-up but before the backup reports success. The second would save the day.

The least certain points: whether the backup really ends with success although its lock was taken away, and whether what restic then says looks like the report.
