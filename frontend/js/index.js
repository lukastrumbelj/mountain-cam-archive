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

function render() {
  const q = document.getElementById("search").value.trim().toLowerCase();
  const shown = cams.filter(([, c]) => `${c.name} ${c.location}`.toLowerCase().includes(q));
  const okCams = shown.filter(([, c]) => health(c).key === "ok");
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

  const bad = cams.filter(([, c]) => health(c).key !== "ok").length;
  summary.textContent = `${cams.length} kamer, ${cams.length - bad} deluje` + (bad ? `, ${bad} s težavami` : "");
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
