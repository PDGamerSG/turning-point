import gsap from "gsap";
import "number-flow";
import type NumberFlow from "number-flow";
import { tables, type Position } from "virtual:results";
import type { Stage } from "./scene";

const table = tables[0];
const find = (say: string) => table.moves.findIndex((move) => move.say === say);
const COMMIT = find("commit the prepared transaction");
const END = find("end whoever waits for a lock");

type Side = "whole" | "disk";
const from: Record<Side, number> = { whole: 0, disk: table.positions[0].cut };

const read = (position: Position, what: string) =>
  Number(position.shows.state?.find((line) => line.startsWith(`${what}: `))?.split(": ")[1]);

/** Where these commands lead, according to the solved table. */
function lead(side: Side, moves: number[]): Position {
  const at = moves.reduce((here, move) => table.positions[here].after[move] ?? here, from[side]);
  return table.positions[at];
}

export function startHero(still: boolean) {
  const hero = document.querySelector<HTMLElement>(".hero")!;
  const canvas = hero.querySelector("canvas")!;
  const frame = hero.querySelector<HTMLElement>(".frame")!;
  const buttons = [...hero.querySelectorAll<HTMLButtonElement>("[data-try]")];
  const rewind = hero.querySelector<HTMLButtonElement>("[data-rewind]")!;
  const after = hero.querySelector<HTMLElement>(".after")!;
  const sides = { whole: panel("whole"), disk: panel("disk") };
  let stage: Stage | undefined;
  let intro: gsap.core.Timeline | undefined;
  let playing: gsap.core.Timeline | undefined;

  function panel(side: Side) {
    const root = hero.querySelector<HTMLElement>(`[data-side="${side}"]`)!;
    const flow = root.querySelector<NumberFlow>("number-flow")!;
    const count = read(table.positions[from[side]], "orders");
    flow.update(count);
    return { root, flow, verdict: root.querySelector<HTMLElement>(".verdict")! };
  }

  function show(side: Side, position: Position | null) {
    const { root, flow, verdict } = sides[side];
    const start = table.positions[from[side]];
    root.dataset.outcome = position ? (position.passes ? "solved" : "lost") : "";
    flow.update(read(position ?? start, "orders"));
    verdict.textContent = !position
      ? "Not solved yet"
      : position.passes
        ? `Solved. ${read(position, "paid")} orders paid, none lost.`
        : "Lost. No command on the list brings them back.";
  }

  function act(moves: number[]) {
    intro?.progress(1);
    playing?.progress(1);
    buttons.forEach((button) => (button.disabled = true));
    const line = gsap.timeline({ defaults: { ease: "power2.inOut" } });
    playing = line;
    let at = 0;
    for (const move of moves) {
      if (move === END) {
        if (stage) line.to(stage.whole, { lifted: 1, duration: 0.8, ease: "power2.in" }, at);
        at += 0.95;
        continue;
      }
      if (stage) line.to([stage.whole, stage.disk], { committed: 1, duration: 0.45 }, at);
      if (lead("whole", moves).passes) {
        line.call(() => show("whole", lead("whole", moves)), [], at + 0.4);
      } else {
        const free = at + 0.35;
        if (stage) line.to(stage.whole, { sweep: 3.6, duration: 3.6, ease: "none" }, free);
        line.call(() => show("whole", lead("whole", moves)), [], free + 0.9);
      }
      line.call(() => show("disk", lead("disk", moves)), [], at + 0.4);
    }
    line.call(() => {
      after.textContent = lead("whole", moves).passes
        ? "The order of the commands decided it. The copy of the disk could not tell you: there was nothing in it to end."
        : "The copy of the disk was solved, so it recommends exactly this command. On five machines that were never copied, it lost every order too.";
      hero.classList.add("done");
      rewind.focus({ preventScroll: true });
    });
    if (still || !stage) line.progress(1);
  }

  function back() {
    playing?.progress(1);
    playing = undefined;
    show("whole", null);
    show("disk", null);
    after.textContent = "";
    hero.classList.remove("done");
    buttons.forEach((button) => (button.disabled = false));
    buttons[0].focus({ preventScroll: true });
    if (!stage) return;
    const start = { committed: 0, sweep: 0, lifted: 0 };
    playing = gsap
      .timeline()
      .to(stage.whole, { sweep: 0, duration: 1.1, ease: "power1.inOut" })
      .to([stage.whole, stage.disk], { ...start, duration: 0.5, ease: "power2.out" }, ">-0.15");
    if (still) playing.progress(1);
  }

  buttons[0].addEventListener("click", () => act([COMMIT]));
  buttons[1].addEventListener("click", () => act([END, COMMIT]));
  rewind.addEventListener("click", back);
  show("whole", null);
  show("disk", null);

  // The words and buttons work without the scene, so it may come later, or not at all.
  const ready = Promise.all([import("./scene"), document.fonts.load('400 92px "Commit Mono"')]);
  ready
    .then(([{ createScene }]) => {
      const made = createScene(canvas, frame, still);
      const early = hero.classList.contains("done") || playing !== undefined;
      stage = made;
      hero.classList.add("lit");
      intro = gsap
        .timeline({ delay: 0.5 })
        .to(made.view, { apart: 1, duration: 1.5, ease: "expo.inOut" })
        .to(made.disk, { waiting: 0.25, duration: 0.07, repeat: 5, yoyo: true, ease: "none" }, ">-0.1")
        .to(made.disk, { waiting: 0, duration: 0.15 })
        .add(() => hero.classList.add("split"), 1.2);
      if (still || early) intro.progress(1);
      const follow = () => (made.scrolled = Math.min(1, Math.max(0, scrollY / hero.offsetHeight)));
      addEventListener("scroll", follow, { passive: true });
      follow();
    })
    .catch(() => hero.classList.add("flat", "split"));
}
