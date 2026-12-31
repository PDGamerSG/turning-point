import "@fontsource-variable/hubot-sans/standard.css";
import "@fontsource/commit-mono/latin-400.css";
import "lenis/dist/lenis.css";
import "./style.css";
import gsap from "gsap";
import Lenis from "lenis";
import { startExam } from "./exam";
import { startHero } from "./hero";
import { startMap } from "./map";

const still = matchMedia("(prefers-reduced-motion: reduce)").matches;

const lenis = new Lenis({ autoRaf: false, anchors: true });
gsap.ticker.add((time) => lenis.raf(time * 1000));
gsap.ticker.lagSmoothing(0);

startHero(still);
startMap(still);
startExam();

for (const button of document.querySelectorAll<HTMLButtonElement>("[data-copy]")) {
  button.addEventListener("click", async () => {
    const text = button.parentElement!.querySelector("code")!.textContent!;
    try {
      await navigator.clipboard.writeText(text);
      button.textContent = "Copied";
    } catch {
      button.textContent = "Select and copy by hand";
    }
    setTimeout(() => (button.textContent = "Copy"), 1800);
  });
}

// The last scene: a machine whose memory you can lose. on, off, or started again without it.
const machine = document.querySelector<HTMLElement>("footer")!;
const power = machine.querySelector<HTMLButtonElement>("[data-power]")!;
const says = machine.querySelector<HTMLElement>("[data-says]")!;
const steps = {
  on: { next: "off", button: "Cut the power", says: "This machine is running. Not all of this is on its disk." },
  off: { next: "again", button: "Start it again", says: "Off. The disk is fine." },
  again: { next: "on", button: "Go back to the whole copy", says: "It started, and it looks healthy. The rest did not come back." },
} as const;
function set(step: keyof typeof steps) {
  machine.dataset.step = step;
  power.textContent = steps[step].button;
  says.textContent = steps[step].says;
}
power.addEventListener("click", () => set(steps[machine.dataset.step as keyof typeof steps].next));
set("on");
