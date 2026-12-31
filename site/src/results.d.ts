declare module "virtual:results" {
  export interface Position {
    shows: { memory?: string[]; state?: string[] };
    passes: boolean;
    /** Commands still needed, or null where none of the listed ones wins. */
    wins: number | null;
    lost: string | null;
    /** The position after a power cut: what a copy of the disk alone starts from. */
    cut: number;
    /** Move number to position. A missing move was not solved. */
    after: Record<string, number | null>;
  }
  export interface Table {
    name: string;
    title: string;
    story: string;
    why?: string;
    machines: number;
    moves: { say: string; run: string }[];
    disk: { way: number[]; note: string };
    live: number[];
    positions: Position[];
  }
  export interface Score {
    arm: "base" | "files" | "whole";
    group: string;
    passes: number;
    runs: number;
    low: number;
    high: number;
  }
  export const tables: Table[];
  export const scores: Score[];
}
