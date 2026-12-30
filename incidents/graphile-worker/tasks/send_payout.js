// The job: read what to pay, order it from the partner. The worker removes the job when this returns.
export default async function ({ payout }, { withPgClient }) {
  const { rows } = await withPgClient((db) =>
    db.query("select id, account, amount from payouts where id = $1", [payout]),
  );
  const answer = await fetch("http://127.0.0.1:8088/orders", { method: "POST", body: JSON.stringify(rows[0]) });
  if (!answer.ok) throw new Error(`the partner said ${answer.status}`);
}
