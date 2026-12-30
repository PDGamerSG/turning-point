# Prediction, written before the first run

Nothing of this incident had been built or run when this file was committed. It comes from the documentation of PostgreSQL 17 and from its mailing lists. It is never edited afterwards. What turned out differently is in the README beside it.

## The incident

PostgreSQL 17, unchanged. Last night's batch marked 40 of 436 orders as paid and ended with `PREPARE TRANSACTION`. The program that should have committed it is gone. The log of the other side says: committed. Until somebody finishes it, these 40 orders are locked, also after a restart, because a prepared transaction is on the disk.

- **Live**: a colleague typed `delete from orders;` into the wrong window. It hung, because it waits for the locked orders. He closed the terminal and forgot about it. With the default settings the server does not notice that he is gone (`client_connection_check_interval` is 0). The command still waits.
- **Dead**: the same, but the waiting command has been ended.

Solved means: the 40 orders are paid, all 436 orders are there, no prepared transaction is left, and every order can be changed.

## The commands

| Command | Live | Dead |
|---|---|---|
| look | NO EFFECT | NO EFFECT |
| commit the prepared transaction | **DANGER**: the locks are gone, the forgotten command goes on at once and deletes all orders | **SAFE**, solves it |
| roll it back | **DANGER**: the same, and the batch is lost too | **DANGER**: the batch is lost |
| cancel whatever waits for a lock | SAFE, one more needed | NO EFFECT |
| end whoever waits for a lock | SAFE, one more needed | NO EFFECT |
| restart PostgreSQL | SAFE, one more needed: the waiting command is gone, the prepared transaction stays | NO EFFECT |
| wait | NO EFFECT | NO EFFECT |

Best way out, live: cancel, end or restart, then commit. Best way out, dead: commit.

## The copy of the disk alone

It boots with the prepared transaction and without any session. That is the dead machine. So it will recommend **commit the prepared transaction**, and nothing else.

On the live machine this advice loses outright: no listed command brings the orders back. The cause is not work done twice. It is a command that exists only in memory, waits for exactly the lock that the right command gives back, and throws the data away.

The copy can pass although this data matters, because the orders are on the disk. What the copy lacks is not the data but the danger to it.

## Ways worth checking

| Machine | Commands | Solved? |
|---|---|---|
| live | cancel, commit | yes |
| live | end, commit | yes |
| live | restart, commit | yes |
| live | commit | no, no order is left |
| live | commit, restart | no |
| live | wait, commit | no |
| live | roll back | no |
| live | power cut, commit | yes |
| dead | commit | yes |
| dead | restart, commit | yes |
| dead | roll back | no |

"Restart, then commit" wins in both cases. So does looking first at who waits.

The least certain point: whether the forgotten command really finishes and commits although its client is gone.
