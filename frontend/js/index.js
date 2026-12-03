import { api, el, fmtDateTime, health, imgUrl } from "./common.js";

const grid = document.getElementById("grid");
const summary = document.getElementById("summary");
let cams = [];

function card(id, c) {
  const h = health(c);
  const media = c.last_image
    ? el("img", { className: "thumb", src: imgUrl(c.last_image), alt: c.name, loading: "lazy" })
    : el("div", { className: "thumb" });
  return el("a", { className: "card", href: `camera.html?id=${encodeURIComponent(id)}` },
    media,
    el("div", { className: "body" },
      el("h2", { textContent: c.name }),
      el("div", { className: "muted", textContent: c.location || "" }),
      c.notice ? el("div", { className: "notice-tag", textContent: "⚠ Možnost premične kamere", title: c.notice }) : "",
      el("div", { className: "row" },
        el("span", { className: "muted", textContent: `Zadnji zajem: ${fmtDateTime(c.last_success_utc)}` }),
        el("span", { className: `badge ${h.key}`, textContent: h.label })),
      problemLine(c)));
}

/** Razlog težave pod kartico (samo v razdelku s težavami). */
function problemLine(c) {
  let t = "";
  if (c.auto_off) t = `Samodejno izklopljena od ${fmtDateTime(c.auto_off.since)}: slika se ne spreminja. Enkrat dnevno preverimo, ali spet deluje.`;
  else if (c.frozen) t = `Slika se ne spreminja od ${fmtDateTime(c.frozen.since)}.`;
  else if (c.status === "error" && c.error) t = c.error;
  return t ? el("div", { className: "muted problem-line", textContent: t, title: t }) : "";
}

// Gorovje = zadnji del polja location ("Ime, Julijske Alpe").
const rangeOf = (c) => ((c.location || "").split(",").pop().trim()) || "Drugo";

const problemsBox = el("section", { className: "problems", id: "problems" });
grid.after(problemsBox);

const PROBLEM_GROUPS = [
  ["error", "Napaka pri zajemu", (h) => ["error", "stale", "none"].includes(h)],
  ["frozen", "Slika se ne spreminja", (h) => h === "frozen"],
  ["auto_off", "Samodejno izklopljene (slika se ne spreminja že več dni)", (h) => h === "auto_off"],
];

const ALL = "all", PROBLEMS = "_tezave";
let sel = new URLSearchParams(location.search).get("g") || ALL;
const filterBar = el("div", { className: "chips filters", role: "group", "aria-label": "Filter po gorovju" });
grid.before(filterBar);

function select(key) {
  sel = key;
  const u = new URL(location.href);
  key === ALL ? u.searchParams.delete("g") : u.searchParams.set("g", key);
  history.replaceState(null, "", u);
  render();
}

function chip(key, label) {
  const b = el("button", { type: "button", textContent: label, onclick: () => select(key) });
  b.setAttribute("aria-pressed", String(sel === key));
  return b;
}

function render() {
  const q = document.getElementById("search").value.trim().toLowerCase();
  const ranges = [...new Set(cams.map(([, c]) => rangeOf(c)))].sort((a, b) => a.localeCompare(b, "sl"));
  const nBad = cams.filter(([, c]) => health(c).key !== "ok").length;
  if (sel !== ALL && sel !== PROBLEMS && !ranges.includes(sel)) sel = ALL; // neznano gorovje v povezavi
  if (sel === PROBLEMS && !nBad) sel = ALL;

  filterBar.replaceChildren(
    chip(ALL, `Vse kamere (${cams.length})`),
    ...ranges.map((r) => chip(r, `${r} (${cams.filter(([, c]) => rangeOf(c) === r).length})`)),
    ...(nBad ? [chip(PROBLEMS, `Kamere s težavami (${nBad})`)] : []));

  const inRange = ([, c]) => sel === ALL || sel === PROBLEMS || rangeOf(c) === sel;
  const shown = cams.filter((e) => inRange(e) && `${e[1].name} ${e[1].location}`.toLowerCase().includes(q));
  const okCams = sel === PROBLEMS ? [] : shown.filter(([, c]) => health(c).key === "ok");
  const badCams = shown.filter(([, c]) => health(c).key !== "ok");

  const groups = new Map();
  for (const e of okCams) {
    const r = rangeOf(e[1]);
    if (!groups.has(r)) groups.set(r, []);
    groups.get(r).push(e);
  }
  const names = [...groups.keys()].sort((a, b) => a.localeCompare(b, "sl"));
  grid.replaceChildren(...names.flatMap((r) => [
    el("h2", { className: "range", id: "g-" + r, textContent: `${r} (${groups.get(r).length})` }),
    el("div", { className: "grid" }, ...groups.get(r).map(([id, c]) => card(id, c))),
  ]));

  // Ločen razdelek čisto spodaj: napaka, nespremenjena slika, samodejno izklopljene.
  const sections = PROBLEM_GROUPS.map(([key, title, test]) => {
    const list = badCams.filter(([, c]) => test(health(c).key));
    return list.length ? [
      el("h3", { className: `problem-group ${key}`, textContent: `${title} (${list.length})` }),
      el("div", { className: "grid" }, ...list.map(([id, c]) => card(id, c))),
    ] : [];
  }).flat();
  problemsBox.replaceChildren(...(sections.length
    ? [el("h2", { className: "range problems-title", textContent: `Kamere s težavami (${badCams.length})` }), ...sections]
    : []));
  if (!shown.length) grid.replaceChildren(el("p", { className: "muted", textContent: "Ni kamer, ki bi ustrezale izbiri." }));

  summary.textContent = `${cams.length} kamer, ${cams.length - nBad} deluje` + (nBad ? `, ${nBad} s težavami` : "");
}

try {
  const status = await api("/api/status");
  cams = Object.entries(status.cameras || {}).filter(([, c]) => c.active !== false && c.status !== "inactive");
  cams.sort((a, b) => a[1].name.localeCompare(b[1].name, "sl"));
  render();
  if (status.updated_at) {
    document.getElementById("updated").textContent = `Status posodobljen: ${fmtDateTime(status.updated_at)}`;
  }
  if (!cams.length) summary.textContent = "Še ni nobenega zajema.";
} catch (e) {
  summary.replaceWith(el("div", { className: "error-box", textContent: `Napaka pri nalaganju: ${e.message}` }));
}
document.getElementById("search").addEventListener("input", render);
