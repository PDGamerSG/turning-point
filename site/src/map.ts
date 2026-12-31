import gsap from "gsap";
import { tables, type Position, type Table } from "virtual:results";

const NS = "http://www.w3.org/2000/svg";

/** Shorter names than the tables have, for the picker. */
const NAMES: Record<string, string> = {
  "postgres-queue-live": "PostgreSQL, a forgotten delete",
  "postgres-which-session": "PostgreSQL, which session to end",
  "mosquitto-new-password": "Mosquitto, a new password",
  "redis-misconf": "Redis, every write refused",
  "graphile-worker-live": "Graphile Worker, a locked job",
  "etcd-space-exceeded": "etcd, out of space",
  "held_lock-1": "Orders behind a lock, our largest",
};

const REPOSITORY = "https://github.com/PDGamerSG/turning-point/blob/main";
const ABOUT: Record<string, string> = {
  "postgres-queue-live": `${REPOSITORY}/incidents/postgres-queue/README.md`,
  "postgres-which-session": `${REPOSITORY}/incidents/postgres/README.md`,
  "mosquitto-new-password": `${REPOSITORY}/incidents/mosquitto/README.md`,
  "redis-misconf": `${REPOSITORY}/incidents/redis/README.md`,
  "graphile-worker-live": `${REPOSITORY}/incidents/graphile-worker/README.md`,
  "etcd-space-exceeded": `${REPOSITORY}/incidents/etcd/README.md`,
  "held_lock-1": `${REPOSITORY}/docs/evidence.md#the-incidents-of-our-own`,
};

/** Room under the lowest dot, for the line that says what the map cost. */
const BELOW = 84;

interface Node {
  id: number;
  depth: number;
  x: number;
  y: number;
  element: SVGGElement;
}

type Fate = "can" | "open" | "lost";
/** Some positions were left open on purpose: nobody has shown that they can be won, nor that they are lost. */
const fate = (position: Position): Fate => (position.wins !== null ? "can" : position.lost ? "lost" : "open");
/**
 * Lines the tables list as plain state although a power cut would lose them. The same three tests as in by_rule()
 * of scripts/published_numbers.py: an order the partner still works on, and Redis settings changed at run time.
 */
const VOLATILE = [
  /^partner: .*(?<!not )still_working/,
  /^refuse_writes_if_it_fails: (?!yes$)/,
  /^snapshot_rule: (?!3600 1 300 100 60 10000$)/,
];
function lines(position: Position) {
  const state = position.shows.state ?? [];
  const volatile = (text: string) => VOLATILE.some((test) => test.test(text));
  return {
    memory: [...(position.shows.memory ?? []), ...state.filter(volatile)],
    disk: state.filter((text) => !volatile(text)),
  };
}
const holds = (position: Position) => lines(position).memory.length > 0;
const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;

function svg<K extends keyof SVGElementTagNameMap>(name: K, attributes: Record<string, string | number>) {
  const element = document.createElementNS(NS, name);
  for (const [key, value] of Object.entries(attributes)) element.setAttribute(key, String(value));
  return element;
}

/** How many commands away from the start is each position? Positions behind a power cut are left out. */
function depths(table: Table): Map<number, number> {
  const found = new Map([[0, 0]]);
  for (const at of found.keys())
    for (const next of Object.values(table.positions[at].after))
      if (next !== null && !found.has(next)) found.set(next, found.get(at)! + 1);
  return found;
}

export function startMap(still: boolean) {
  const root = document.querySelector<HTMLElement>(".map")!;
  const picker = root.querySelector<HTMLSelectElement>("select")!;
  const field = root.querySelector<HTMLElement>(".field")!;
  const chart = field.querySelector("svg")!;
  const story = root.querySelector<HTMLElement>(".story")!;
  const verdict = root.querySelector<HTMLElement>(".state b")!;
  const inMemory = root.querySelector<HTMLElement>("[data-memory]")!;
  const onDisk = root.querySelector<HTMLElement>("[data-disk]")!;
  const list = root.querySelector<HTMLElement>("[data-useful]")!;
  const rest = root.querySelector<HTMLElement>("[data-idle]")!;
  const again = root.querySelector<HTMLButtonElement>(".again")!;
  const size = root.querySelector<HTMLElement>(".size")!;
  const undecided = root.querySelector<HTMLElement>(".key .undecided")!;

  let table = tables[0];
  let at = 0;
  let nodes = new Map<number, Node>();
  let edges: SVGGElement;
  let preview: SVGPathElement;
  let ring: SVGCircleElement;
  let drawnOnce = false;

  for (const one of tables) picker.add(new Option(NAMES[one.name] ?? one.title, one.name));

  function path(from: Node, to: Node): string {
    const bend = from.depth === to.depth ? 46 : 0;
    const middle = (from.x + to.x) / 2;
    return bend
      ? `M${from.x} ${from.y}C${from.x + bend} ${from.y} ${to.x + bend} ${to.y} ${to.x} ${to.y}`
      : `M${from.x} ${from.y}C${middle} ${from.y} ${middle} ${to.y} ${to.x} ${to.y}`;
  }

  function draw(animate: boolean) {
    const { width, height } = chart.getBoundingClientRect();
    const line = Math.round(height * 0.58);
    field.style.setProperty("--line", `${line}px`);
    chart.setAttribute("viewBox", `0 0 ${width} ${height}`);
    chart.replaceChildren();
    const depth = depths(table);
    const last = Math.max(...depth.values());
    const many = depth.size > 40;
    const r = many ? 6.5 : width < 600 ? 9 : 12;

    const groups = new Map<string, number[]>();
    for (const [id, d] of depth) {
      const key = `${d}:${fate(table.positions[id])}`;
      groups.set(key, [...(groups.get(key) ?? []), id]);
    }
    nodes = new Map();
    // Half above the line and half below, like the mark of the project.
    const halves = svg("defs", {});
    halves.innerHTML = [
      ["half", "#f7f9fa", "#000"],
      ["half-memory", "#ffe100", "#000"],
      ["half-edge", "#14191d", "#98a3aa"],
    ]
      .map(
        ([id, over, under]) =>
          `<linearGradient id="${id}" x2="0" y2="1"><stop offset=".5" stop-color="${over}"/><stop offset=".5" stop-color="${under}"/></linearGradient>`,
      )
      .join("");
    edges = svg("g", { class: "edges" });
    const dots = svg("g", { class: "dots" });
    const inset = width < 600 ? 28 : 64;
    const column = (width - inset * 2) / Math.max(last, 1);
    for (const [key, ids] of groups) {
      const [d, side] = [Number(key.split(":")[0]), key.split(":")[1] as Fate];
      ids.sort((a, b) => (table.positions[a].wins ?? 99) - (table.positions[b].wins ?? 99) || a - b);
      // What is undecided stands on the line itself, in one row.
      const top = side === "can" ? 46 : side === "open" ? line : line + 40;
      const room = side === "can" ? line - 46 - 40 : side === "open" ? 0 : height - line - 40 - BELOW;
      const rows = Math.min(ids.length, Math.floor(room / (r * 2 + 8)) + 1);
      const across = Math.ceil(ids.length / rows);
      const step = Math.min(r * 2 + 10, (column * 0.72) / Math.max(across, 1));
      ids.forEach((id, i) => {
        const row = i % rows;
        const x = inset + d * column + (Math.floor(i / rows) - (across - 1) / 2) * step * (d ? 1 : 0);
        const y = top + (rows === 1 ? room / 2 : (room * row) / (rows - 1));
        const position = table.positions[id];
        const element = svg("g", { class: "dot", transform: `translate(${x} ${y})` });
        element.classList.toggle("solved", position.passes);
        element.classList.toggle("lost", fate(position) === "lost");
        element.classList.toggle("undecided", fate(position) === "open");
        element.classList.toggle("memory", holds(position));
        element.append(svg("circle", { r: position.passes ? r * 1.25 : r }));
        if (position.passes)
          element.append(svg("path", { d: `M${-r * 0.5} 0L${-r * 0.1} ${r * 0.42}L${r * 0.55} ${-r * 0.42}` }));
        const label = svg("title", {});
        label.textContent = sentence(position);
        element.append(label);
        element.addEventListener("click", () => go(id));
        dots.append(element);
        nodes.set(id, { id, depth: d, x, y, element });
      });
    }

    const drawn = new Set<string>();
    for (const [id, node] of nodes)
      for (const next of Object.values(table.positions[id].after)) {
        if (next === null || next === id || drawn.has(`${id}>${next}`)) continue;
        drawn.add(`${id}>${next}`);
        const crosses = fate(table.positions[id]) === "can" && fate(table.positions[next]) === "lost";
        const edge = svg("path", { d: path(node, nodes.get(next)!), "data-from": id, "data-depth": node.depth });
        edge.classList.toggle("crosses", crosses);
        edges.append(edge);
      }
    edges.classList.toggle("many", many);
    preview = svg("path", { class: "preview", d: "" });
    ring = svg("circle", { class: "ring", r: r + 8 });
    const over = svg("g", { class: "edges over" });
    over.append(preview, ring);
    chart.append(halves, edges, over, dots);
    place(false);

    if (!animate || still) return;
    for (const edge of edges.querySelectorAll("path")) {
      const length = edge.getTotalLength();
      gsap.fromTo(
        edge,
        { strokeDasharray: length, strokeDashoffset: length },
        {
          strokeDashoffset: 0,
          duration: 0.5,
          delay: Number(edge.dataset.depth) * 0.22,
          ease: "power2.out",
          clearProps: "strokeDasharray,strokeDashoffset",
        },
      );
    }
    for (const node of nodes.values())
      gsap.from(node.element.children, {
        scale: 0,
        duration: 0.35,
        delay: node.depth * 0.22 + 0.1,
        ease: "back.out(1.6)",
        clearProps: "transform",
      });
  }

  function sentence(position: Position): string {
    if (position.passes) return "Solved";
    if (position.wins !== null) return `Can be solved in ${plural(position.wins, "command")}`;
    return position.lost ? "Lost: nothing on the list helps" : "Left open: neither solved nor proven lost";
  }

  function place(move: boolean) {
    const node = nodes.get(at)!;
    const target = { cx: node.x, cy: node.y };
    if (move && !still) gsap.to(ring, { attr: target, duration: 0.45, ease: "power3.out" });
    else gsap.set(ring, { attr: target });
    for (const edge of edges.children) edge.classList.toggle("open", Number((edge as SVGElement).dataset.from) === at);
  }

  function aim(next: number | null | undefined) {
    const to = next === null || next === undefined || next === at ? undefined : nodes.get(next);
    preview.setAttribute("d", to ? path(nodes.get(at)!, to) : "");
    for (const node of nodes.values()) node.element.classList.toggle("aimed", node === to);
  }

  function lead(next: number): [string, string] {
    const [here, there] = [table.positions[at], table.positions[next]];
    if (there.passes) return ["wins", "solves it"];
    if (fate(there) === "open") return ["", "left open"];
    if (fate(there) === "lost") {
      if (fate(here) === "lost") return ["", "still lost"];
      return ["loses", fate(here) === "can" ? "crosses the line" : "loses it"];
    }
    if (there.wins !== null && here.wins !== null && there.wins < here.wins) return ["nearer", "one step nearer"];
    return ["", "still possible"];
  }

  function tell() {
    const position = table.positions[at];
    verdict.textContent = sentence(position);
    verdict.className = position.passes ? "solved" : fate(position) === "lost" ? "lost" : "";
    const { memory, disk } = lines(position);
    const items = (texts: string[], tag: "mark" | "span") =>
      texts.map((text) => {
        const item = document.createElement("li");
        const words = document.createElement(tag);
        words.textContent = text;
        item.append(words);
        return item;
      });
    inMemory.replaceChildren(...items(memory, "mark"));
    onDisk.replaceChildren(...items(disk, "span"));
    onDisk.parentElement!.hidden = !disk.length;

    const useful: HTMLLIElement[] = [];
    const idle: HTMLLIElement[] = [];
    table.moves.forEach((move, i) => {
      const next = position.after[i];
      const item = document.createElement("li");
      if (next === null || next === undefined || next === at) {
        item.textContent = move.say;
        item.title = move.run;
        idle.push(item);
        return;
      }
      const [kind, words] = lead(next);
      const button = document.createElement("button");
      button.type = "button";
      button.title = move.run;
      button.dataset.kind = kind;
      const says = document.createElement("span");
      says.textContent = move.say;
      const result = document.createElement("em");
      result.textContent = words;
      button.append(says, result);
      button.addEventListener("click", () => go(next, true));
      for (const event of ["pointerenter", "focus"]) button.addEventListener(event, () => aim(next));
      for (const event of ["pointerleave", "blur"]) button.addEventListener(event, () => aim(null));
      item.append(button);
      useful.push(item);
    });
    list.replaceChildren(...useful);
    rest.replaceChildren(...idle);
    const others = rest.parentElement as HTMLDetailsElement;
    others.hidden = !idle.length;
    others.querySelector("summary")!.textContent =
      fate(position) === "open" ? `${plural(idle.length, "command")} not tried from here` : `${idle.length} more change nothing`;
    again.disabled = at === 0;
  }

  function go(next: number, keepFocus = false) {
    aim(null);
    at = next;
    tell();
    place(true);
    if (!keepFocus) return;
    // The list was built anew, so the focus has to be put back somewhere sensible.
    const first = list.querySelector<HTMLButtonElement>("button");
    (first ?? again).focus({ preventScroll: true });
    aim(null);
  }

  function choose(name: string, animate = true) {
    table = tables.find((one) => one.name === name) ?? tables[0];
    picker.value = table.name;
    at = 0;
    story.textContent = `${table.story} `;
    const about = document.createElement("a");
    about.href = ABOUT[table.name];
    about.textContent = "Read more";
    story.append(about);
    tell();
    draw(animate);
    const reached = [...nodes.keys()].map((id) => table.positions[id]);
    const count = (what: Fate) => reached.filter((one) => fate(one) === what).length;
    const open = count("open");
    undecided.hidden = !open;
    size.textContent = `${plural(reached.length, "state")}, ${count("lost")} lost${open ? `, ${open} left open` : ""}. Solved with ${table.machines.toLocaleString("en")} Virtax machines.`;
  }

  picker.addEventListener("change", () => choose(picker.value));
  again.addEventListener("click", () => go(0));
  for (const link of document.querySelectorAll<HTMLElement>("[data-open]"))
    link.addEventListener("click", () => choose(link.dataset.open!));

  choose(tables[0].name, false);
  new IntersectionObserver(
    ([entry], observer) => {
      if (!entry.isIntersecting) return;
      observer.disconnect();
      drawnOnce = true;
      draw(true);
    },
    { threshold: 0.35 },
  ).observe(field);
  let width = 0;
  new ResizeObserver(([entry]) => {
    if (Math.abs(entry.contentRect.width - width) < 2) return;
    width = entry.contentRect.width;
    if (drawnOnce) draw(false);
  }).observe(field);
}
