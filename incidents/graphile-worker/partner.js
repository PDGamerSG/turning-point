// The payment partner. It carries out every order that it has received, one after the other or side by side,
// also when the caller has hung up. An order takes 90 seconds and is written down when it is done.
import { appendFileSync, readFileSync } from "node:fs";
import { createServer } from "node:http";
import { setTimeout as sleep } from "node:timers/promises";

const FILE = "/srv/partner/done", SECONDS = 90;
const open = new Set();

async function order(request, response) {
  let body = "";
  for await (const part of request) body += part;
  const { id, amount } = JSON.parse(body);
  open.add(response);
  // Second by second, so that a machine that was held for an hour does not come back with the order done.
  for (let left = SECONDS; left > 0; left--) await sleep(1000);
  appendFileSync(FILE, `${id} ${amount}\n`, { flush: true });
  open.delete(response);
  response.writeHead(201).end();
}

function now(response) {
  const callers = [...open].filter((one) => !one.destroyed).length;
  const done = readFileSync(FILE, "utf8").split("\n").length - 1;
  response.end(JSON.stringify({ done, working_on: open.size, callers }));
}

createServer((request, response) =>
  request.url === "/orders" ? order(request, response) : now(response),
).listen(8088, "127.0.0.1");
