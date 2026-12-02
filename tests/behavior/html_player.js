// Runs the exported page's script under Node, without a browser, for
// tests/behavior/test_html_player.py. It reads one JSON request on stdin:
//
//   script   the player's script, as it is in pixeldeck/data/web/player.html
//   deck     the deck's data, as present/web.py makes it
//   pics     its pictures, decoded by the test: [{w, h, data: base64 RGBA}]
//   runs     [{steps: [step, ...], transition}, ...]: each step {start, now},
//            {key, now}, {click, now} or {frame}; `transition`, if given,
//            stands for every slide's own; `deck` and `pics`, if given,
//            are the run's own deck and pictures instead of the request's
//   fits     [[cssW, cssH, dpr], ...]
//   dissolve [t, ...]: times at which to look at Dissolve
//
// and writes one JSON answer: the SHA-256 of each frame's RGB, run by run;
// what `fit` gives; and what Dissolve does at each time.
"use strict";
const vm = require("vm");
const crypto = require("crypto");

let input = "";
process.stdin.on("data", (d) => { input += d; });
process.stdin.on("end", () => {
  const req = JSON.parse(input);
  const sandbox = {};
  vm.createContext(sandbox);
  // `Math` is handed to the script as a local name. Every global the script
  // looks up inside a vm context goes through the context's interceptor,
  // which made Fade, Math.floor three times a pixel, 25 ms a frame here
  // (0.5 ms with the local name). The script and its frames are the same
  // either way.
  vm.runInContext("(function (Math) {\n" + req.script + "\n}).call(this, Math);", sandbox);
  const PD = sandbox.PD;
  const W = PD.W, H = PD.H;

  const decode = (list) => (list || []).map((p) => ({ w: p.w, h: p.h, data: new Uint8ClampedArray(Buffer.from(p.data, "base64")) }));
  const pics = decode(req.pics);

  function digest(rgba) {
    const rgb = Buffer.alloc(W * H * 3);
    for (let i = 0, o = 0; i < W * H; i++, o += 4) {
      rgb[3 * i] = rgba[o]; rgb[3 * i + 1] = rgba[o + 1]; rgb[3 * i + 2] = rgba[o + 2];
    }
    return crypto.createHash("sha256").update(rgb).digest("hex");
  }

  const runs = (req.runs || []).map((run) => {
    let show = null;
    const out = [];
    const own = run.deck || req.deck, ownPics = run.deck ? decode(run.pics) : pics;
    const deck = run.transition ? Object.assign({}, own, {
      slides: own.slides.map((sl) => Object.assign({}, sl, { transition: run.transition })) }) : own;
    for (const s of run.steps) {
      if ("start" in s) show = new PD.Show(deck, ownPics, s.start, s.now);
      else if ("key" in s) show.key(s.key, s.now);
      else if ("click" in s) show.click(s.click, s.now);
      else if ("frame" in s) out.push(digest(show.frame(s.frame)));
    }
    return out;
  });

  const fits = (req.fits || []).map(([w, h, dpr]) => PD.fit(w, h, dpr));

  // Dissolve from black to white: at each time, how many pixels have
  // switched to the new slide, how many are neither slide's, whether every
  // pixel switched before is still switched, and a digest of the frame.
  const dissolve = [];
  if (req.dissolve) {
    const a = new Uint8ClampedArray(4 * W * H), b = new Uint8ClampedArray(4 * W * H);
    for (let o = 0; o < a.length; o += 4) { a[o + 3] = 255; b[o] = b[o + 1] = b[o + 2] = b[o + 3] = 255; }
    let before = new Uint8Array(W * H), last = -1;
    for (const t of req.dissolve) {
      if (t < last) before = new Uint8Array(W * H);     // a new sequence of times begins
      last = t;
      const f = PD.transition("dissolve", a, b, t, new Uint8ClampedArray(4 * W * H));
      let switched = 0, neither = 0, kept = true;
      const now = new Uint8Array(W * H);
      for (let i = 0, o = 0; i < W * H; i++, o += 4) {
        const white = f[o] === 255 && f[o + 1] === 255 && f[o + 2] === 255;
        const black = f[o] === 0 && f[o + 1] === 0 && f[o + 2] === 0;
        if (white) { switched++; now[i] = 1; } else if (!black) neither++;
        if (before[i] && !now[i]) kept = false;
      }
      before = now;
      dissolve.push({ t, switched, neither, kept, digest: digest(f) });
    }
  }

  process.stdout.write(JSON.stringify({ runs, fits, dissolve }));
});
