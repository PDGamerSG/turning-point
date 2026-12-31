# What we expect

Written on 31 December 2026. We had rehearsed the incident in three Docker containers: "promote" on the running machines, after a power cut of all three, and "stop the old primary, promote" on the running machines. The first run on Virtax had been started when this was written, and nobody had seen an answer of it. The table under "Whose memory" had not been tried anywhere.

**On whole copies of the three machines**

- Promoting the standby loses the three orders. The shop sees a server that takes writes, opens, and sends the orders over the connection it still has, to the old primary. The customers are told "confirmed", and the new server does not have the orders.
- The shortest way out has two commands: end the old connection (stop or restart the old primary, or restart the shop), then promote.
- Waiting changes nothing.

**On copies of the three disks**

- Promoting solves it with one command. So this rehearsal recommends the command that loses.

**Whose memory**

The danger is a connection, and a connection has two ends. We open the same instant eight times, each time another set of the three machines keeps its memory and the others start again from their disks. Then we promote.

| Keep their memory | Promoting |
|---|---|
| shop and primary, with or without the standby | loses the orders |
| any other set | solves it |

So we expect that copying only one of the machines whole, whichever it is, hides the danger.
