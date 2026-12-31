import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { defineConfig, type Plugin } from "vite";

const repo = (path: string) => fileURLToPath(new URL(`../${path}`, import.meta.url));

/** The incidents the map offers, in this order. The first is the one the opening scene plays. */
const SHOWN = [
  "postgres-queue-live",
  "postgres-which-session",
  "mosquitto-new-password",
  "redis-misconf",
  "graphile-worker-live",
  "etcd-space-exceeded",
  "held_lock-1",
];

/**
 * The site shows no number of its own for these two. The solved tables come from docs/view.html, which a
 * Python test keeps equal to results/, and the exam's scores from results/exam.json.
 */
function committedResults(): Plugin {
  const id = "virtual:results";
  return {
    name: "committed-results",
    resolveId: (source) => (source === id ? `\0${id}` : undefined),
    load(source) {
      if (source !== `\0${id}`) return;
      const line = readFileSync(repo("docs/view.html"), "utf8").match(/^const TABLES = (\[.*\]);?$/m);
      if (!line) throw new Error("docs/view.html holds no TABLES line any more");
      const all = JSON.parse(line[1]) as { name: string }[];
      const tables = SHOWN.map((name) => {
        const found = all.find((table) => table.name === name);
        if (!found) throw new Error(`docs/view.html has no incident ${name}`);
        return found;
      });
      const { scores } = JSON.parse(readFileSync(repo("results/exam.json"), "utf8"));
      return `export const tables = ${JSON.stringify(tables)};\nexport const scores = ${JSON.stringify(scores)};`;
    },
  };
}

export default defineConfig({
  // Relative, so that the built page works under any path, GitHub Pages included.
  base: "./",
  plugins: [committedResults()],
  build: { chunkSizeWarningLimit: 800 },
});
