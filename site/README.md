# The website

Live at **[turning-point.pallabdas.me](https://turning-point.pallabdas.me)**. One page. It plays the forgotten delete on two copies of the same PostgreSQL, lets you walk through seven solved incidents, and shows the exam.

```sh
cd site
npm install
npm run dev      # http://localhost:5173
npm run build    # into site/dist, works under any path
```

## Where the numbers come from

- **The opening scene and the map** read the solved tables out of [`docs/view.html`](../docs/view.html). [`tests/test_view.py`](../tests/test_view.py) keeps that file equal to [`results/`](../results). The verdict under each platter is looked up in the table, not written by hand.
- **The bars of the exam** come from [`results/exam.json`](../results/exam.json), with the same 95% range as everywhere else here.
- **Numbers in the text** are compared with the committed files by [`tests/test_site.py`](../tests/test_site.py).

## How it is drawn

- **Yellow means memory:** what exists only there, and in the exam the student whose lessons kept it. Nothing else is yellow, and the copy of the disk has none.
- **One slab is one order.** 436 of them stand on each platter, 40 dark ones belong to the batch. They hold the lock, so they stand in the way of the waiting delete. Committing lowers them, and the way is free.
- **In the map the line is the turning point.** Above it the incident can still be solved with the listed commands, below it no longer. States that were left open, neither solved nor proven lost, stand on the line itself. States that can only be reached through a power cut are left out.
- Everything can be used with a keyboard. With reduced motion switched on, the page shows results without moving. Without WebGL the words and verdicts stay.

Built with [three.js](https://threejs.org), [GSAP](https://gsap.com), [Lenis](https://github.com/darkroomengineering/lenis), [NumberFlow](https://number-flow.barvian.me) and [Vite](https://vite.dev). Fonts: Hubot Sans, Mona Sans and Commit Mono, all under the SIL Open Font License.

## Publishing

The page is a static site on Render, described in [`render.yaml`](../render.yaml). Every merge to `main` that changes the page, the solved tables or the exam's scores publishes it again.

[`site.yml`](../.github/workflows/site.yml) builds the page for every change to it, so a broken build is seen before the merge. It would also publish to GitHub Pages, if somebody switched that on for the repository.
