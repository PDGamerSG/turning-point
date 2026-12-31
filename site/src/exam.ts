import { scores } from "virtual:results";

const ARMS = [
  { arm: "whole", name: "Taught by whole copies" },
  { arm: "files", name: "Taught by disk copies" },
  { arm: "base", name: "Not taught" },
] as const;

const PRACTISED = ["export_job", "unsent_buffer", "held_lock", "wrong_config"];
const NEW = ["poison_job", "leader_lease", "sign_off"];

const get = (arm: string, group: string) => {
  const found = scores.find((score) => score.arm === arm && score.group === group);
  if (!found) throw new Error(`results/exam.json has no ${group} for ${arm}`);
  return found;
};
/** Several kinds taken together, with the same 95% range (Wilson) as in turning_point/stats.py. */
function together(arm: string, kinds: string[]) {
  const all = kinds.map((kind) => get(arm, kind));
  const passes = all.reduce((sum, one) => sum + one.passes, 0);
  const runs = all.reduce((sum, one) => sum + one.runs, 0);
  const [share, z] = [passes / runs, 1.96];
  const spread = (z * z) / runs;
  const middle = (share + spread / 2) / (1 + spread);
  const half = (z * Math.sqrt((share * (1 - share)) / runs + spread / (4 * runs))) / (1 + spread);
  return { passes, runs, low: Math.max(0, middle - half), high: Math.min(1, middle + half) };
}
const percent = (share: number) => `${(share * 100).toFixed(1)}%`;

export function startExam() {
  for (const plot of document.querySelectorAll<HTMLElement>("[data-group]")) {
    const kinds = plot.dataset.group === "practised" ? PRACTISED : NEW;
    plot.replaceChildren(
      ...ARMS.map(({ arm, name }) => {
        const { passes, runs, low, high } = together(arm, kinds);
        const row = document.createElement("div");
        row.className = "bar";
        row.dataset.arm = arm;
        row.tabIndex = 0;
        row.innerHTML = `
          <span class="who">${name}</span>
          <span class="track">
            <span class="fill" style="width:${percent(passes / runs)}"></span>
            <span class="range" style="left:${percent(low)};width:${percent(high - low)}"></span>
          </span>
          <span class="score">${passes} of ${runs}</span>
          <span class="tip">95% range: ${Math.round(low * 100)}% to ${Math.round(high * 100)}%</span>`;
        return row;
      }),
    );
  }
  const body = document.querySelector<HTMLElement>("#kinds tbody")!;
  body.innerHTML = [...PRACTISED, ...NEW].map(
    (kind) =>
      `<tr><th scope="row"><code>${kind}</code></th>${ARMS.map(({ arm }) => {
        const { passes, runs } = get(arm, kind);
        return `<td>${passes} of ${runs}</td>`;
      }).join("")}</tr>`,
  ).join("");
}
