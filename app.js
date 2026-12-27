"use strict";
/* The page only DISPLAYS tasks.json. Text from emails is always added with textContent,
   so it can never run as code. "Done" marks stay on this phone. */

const EVENTS = ["exam", "class", "meeting", "presentation"]; // you attend these; the rest you hand in
const TYPE = { exam: "exam", class: "class", meeting: "class", presentation: "talk" }; // colour; the rest are "hand-in"
const FIELD = { date: "Date", start: "Time", end: "Ends", place: "Place" };
const $ = (selector) => document.querySelector(selector);
let data = null, view = "upcoming", undo = null, timer = 0;

let marks = {};
try { marks = JSON.parse(localStorage.getItem("done")) || {}; } catch { /* storage switched off */ }
const saveMarks = () => { try { localStorage.setItem("done", JSON.stringify(marks)); } catch { /* same */ } };

/* All dates are China time, wherever the phone is. */
const china = (moment) => new Date(moment.getTime() + 8 * 3600e3).toISOString().slice(0, 10);
const moment = (date, time) => new Date(`${date}T${time}:00+08:00`);
const days = (from, to) => Math.round((Date.parse(to) - Date.parse(from)) / 864e5);
const part = (date, options) => new Date(date + "T00:00Z").toLocaleDateString("en-GB", { timeZone: "UTC", ...options });
const longDate = (date) => part(date, { weekday: "short", day: "numeric", month: "short", year: "numeric" });

const signature = (t) => [t.date, t.start, t.end, t.place].join("|");
let lateOpen = false; // passed deadlines stay folded, so today's work comes first
const isDone = (t) => marks[t.id] === signature(t);       // a later change brings the task back
const doneBefore = (t) => t.id in marks && !isDone(t);
const isOver = (t, now) => !!t.date && now >= (t.end || t.start ? moment(t.date, t.end || t.start) : new Date(moment(t.date, "00:00").getTime() + 864e5));

function el(tag, className, ...children) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  node.append(...children.filter((c) => c !== null && c !== undefined && c !== ""));
  return node;
}

function near(date, today) {
  const n = days(today, date);
  if (n === 0) return "Today";
  if (n === 1) return "Tomorrow";
  if (n === -1) return "Yesterday";
  return n > 0 ? `${n} days` : `${-n} days ago`;
}

function clock(t) {
  if (!t.start) return "";
  if (EVENTS.includes(t.kind)) return t.end ? `${t.start}–${t.end}` : t.start;
  return `Due ${t.start}`;
}

/* What BNU left out. Rooms matter only for things you attend. */
function missing(t) {
  const event = EVENTS.includes(t.kind);
  return [t.no_course && "Course", !t.date && "Date", !t.start && "Time", event && !t.place && "Room"].filter(Boolean);
}
const notMentioned = (name) => el("p", "missing", `${name}: `, el("mark", "", "Not mentioned"));

/* "Africa: Class" is shown as a "Class" label above the course name. */
const label = (t) => (t.course && t.title.startsWith(t.course + ": ") ? t.title.slice(t.course.length + 2) : "");
const chip = (t) => el("span", "tag " + (TYPE[t.kind] || "hand-in"), label(t) || t.title);

function nextUp(tasks, now) {
  const today = china(now), next = tasks.find((t) => t.date);
  if (!next) return [];
  const started = next.start && EVENTS.includes(next.kind) && now >= moment(next.date, next.start);
  const lower = (text) => text[0].toLowerCase() + text.slice(1);
  const box = el("section", "next", el("p", "", started ? "Happening now" : "Next up"),
    el("h2", "", label(next) ? next.course : next.title),
    el("p", "", [label(next), `${near(next.date, today).replace(/^(\d+ days)$/, "In $1")}, ${next.start ? lower(clock(next)) : "time not mentioned"}`, next.place || (EVENTS.includes(next.kind) && "Room not mentioned")].filter(Boolean).join(" · ")));
  const exam = tasks.find((t) => t.kind === "exam" && t.date);
  if (exam && exam !== next) {
    box.append(el("p", "exam-line", `Next exam: ${exam.course || exam.title}, ${lower(near(exam.date, today)).replace(/^(\d+ days)$/, "in $1")}`));
  }
  return [box];
}

/* Weeks start on Monday, as in BNU's timetable. */
function weekName(date, today) {
  if (!date) return "Date not mentioned";
  const monday = (d) => days("1970-01-05", d) - (((days("1970-01-05", d) % 7) + 7) % 7);
  const n = (monday(date) - monday(today)) / 7;
  return n <= 0 ? "This week" : n === 1 ? "Next week" : "Later";
}

function card(t, now) {
  const over = isOver(t, now), body = el("div", "");
  const tags = el("div", "tags", label(t) ? chip(t) : null);
  if (t.status === "CHECK") tags.append(el("span", "tag check", "CHECK"));
  if (doneBefore(t)) tags.append(el("span", "tag check", "Changed after you marked it done"));
  if (t.private) tags.append(el("span", "tag only", "Only you"));
  if (tags.childNodes.length) body.append(tags);
  body.append(el("h3", "title", label(t) ? t.course : t.title));
  if (clock(t)) body.append(el("p", "time", clock(t)));
  if (t.place) body.append(el("p", "", t.place));
  body.append(...missing(t).map(notMentioned));
  if (t.rules.length) body.append(el("p", "note", t.rules.join(" · ")));
  if (t.checks.length) {
    const box = el("details", "", el("summary", "", "Why check this?"));
    for (const c of t.checks) {
      box.append(el("p", "", c.reason[0].toUpperCase() + c.reason.slice(1) + "."));
      box.append(el("blockquote", "", `“${c.quote}” (${c.where})`));
    }
    body.append(box);
  }
  const node = el("article", "card", body);
  if (over && EVENTS.includes(t.kind)) return node; // finished by itself, nothing to tick
  const tick = el("button", "tick", el("i", "", "✓"));
  tick.type = "button";
  tick.setAttribute("aria-pressed", String(isDone(t)));
  tick.append(el("span", "", "Done"));
  tick.setAttribute("aria-label", `Done: ${t.title}`);
  tick.addEventListener("click", () => toggle(t));
  node.append(tick);
  return node;
}

function agenda(tasks, now) {
  const today = china(now), out = [];
  for (const date of [...new Set(tasks.map((t) => t.date))]) {
    const n = date && days(today, date);
    const when = date
      ? el("div", "when", el("span", "", part(date, { weekday: "short" })), el("b", "", String(+date.slice(8))),
          el("span", "", part(date, { month: "short" })), el("span", n >= 0 && n <= 3 ? "near" : "", near(date, today)))
      : el("div", "when", el("b", "", "?"), el("span", "", "Date"));
    out.push(el("section", "day", when, el("div", "cards", ...tasks.filter((t) => t.date === date).map((t) => card(t, now)))));
  }
  return out;
}

function changeCard(c) {
  const body = el("div", "", el("h3", "title", c.title));
  if (c.type === "removed") {
    body.prepend(el("span", "tag check", "Removed"));
    const was = [c.was.date && longDate(c.was.date), c.was.start, c.was.place].filter(Boolean).join(", ");
    body.append(el("p", "", el("s", "", was)), el("p", "note", "No longer in BNU's latest information. Please confirm."));
  } else {
    for (const [field, [before, after]] of Object.entries(c.fields)) {
      const show = (v) => (v && field === "date" ? longDate(v) : v || "not mentioned");
      body.append(el("p", "change", `${FIELD[field]}: `, el("s", "", show(before)), " → ", el("strong", "", show(after))));
    }
  }
  body.append(el("p", "note", `Changed ${longDate(china(new Date(c.when)))}`));
  return el("article", "card", body);
}

function render(now = new Date()) {
  const over = (t) => isOver(t, now), event = (t) => EVENTS.includes(t.kind);
  const finished = data.tasks.filter((t) => isDone(t) || (event(t) && over(t)));
  const open = data.tasks.filter((t) => !finished.includes(t));
  const late = open.filter(over), rest = open.filter((t) => !over(t));
  const counts = { upcoming: open.length, changed: data.changes.length, done: finished.length };

  let content, empty;
  if (view === "upcoming") {
    content = [];
    if (late.length) {
      const list = el("details", "late", el("summary", "", `${late.length} passed ${late.length > 1 ? "deadlines" : "deadline"}. Handed in?`), ...agenda(late, now));
      list.open = lateOpen;
      list.addEventListener("toggle", () => { lateOpen = list.open; });
      content.push(list);
    }
    content.unshift(...nextUp(rest, now));
    const today = china(now);
    for (const week of ["This week", "Next week", "Later", "Date not mentioned"]) {
      const some = rest.filter((t) => weekName(t.date, today) === week);
      if (some.length) content.push(el("h2", "", week), ...agenda(some, now));
    }
    empty = "Nothing coming up. Enjoy the break!";
  } else if (view === "changed") {
    content = data.changes.length ? [el("div", "cards", ...data.changes.map(changeCard))] : [];
    empty = "No dates, times or rooms have changed.";
  } else {
    content = agenda([...finished].reverse(), now);
    empty = "Tasks you tick, and classes that are over, appear here.";
  }
  $("#list").replaceChildren(...(content.length ? content : [el("p", "empty", empty)]));
  $("#heading").textContent = { upcoming: "Upcoming", changed: "Changed", done: "Done" }[view];
  $("#checked").textContent = data.last_run
    ? `Checked ${part(china(new Date(data.last_run)), { weekday: "short", day: "numeric", month: "short" })}, ${data.last_run.slice(11, 16)} China time` : "";
  for (const b of document.querySelectorAll("nav button")) {
    if (b.dataset.view === view) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current");
    b.querySelector(".count").textContent = counts[b.dataset.view] || "";
  }
}

function toggle(t) {
  const before = marks[t.id], nowDone = !isDone(t);
  if (nowDone) marks[t.id] = signature(t); else delete marks[t.id];
  saveMarks();
  render();
  $("#list").focus({ preventScroll: true });
  $("#toast span").textContent = nowDone ? "Moved to Done" : "Moved back to Upcoming";
  $("#toast").hidden = false;
  undo = () => { if (before === undefined) delete marks[t.id]; else marks[t.id] = before; saveMarks(); render(); };
  clearTimeout(timer);
  timer = setTimeout(() => { $("#toast").hidden = true; }, 6000);
}

$("#toast button").addEventListener("click", () => { undo(); $("#toast").hidden = true; });
for (const b of document.querySelectorAll("nav button")) {
  b.addEventListener("click", () => { view = b.dataset.view; if (data) render(); scrollTo(0, 0); });
}

/* The key sits after "#" in the private link. Browsers never send that part to the website. */
const KEY = /#([\w-]{43})$/;
const bytes = (text) => Uint8Array.from(atob(text.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0));
const remember = (key) => { try { localStorage.setItem("key", key); } catch { /* storage switched off */ } };
function savedKey() {
  const inLink = location.hash.match(KEY);
  if (inLink) remember(inLink[1]);
  try { return (inLink && inLink[1]) || localStorage.getItem("key"); } catch { return inLink && inLink[1]; }
}

function askForLink(problem) {
  const input = el("input", ""), form = el("form", "unlock", el("p", "", problem));
  const label = el("label", "", "Private link");
  input.id = label.htmlFor = "link";
  input.autocomplete = "off";
  input.spellcheck = false;
  input.setAttribute("autocapitalize", "none");
  input.placeholder = "Paste the long link here";
  const button = el("button", "action", "Open my tasks"), paste = el("button", "plain", "Paste link");
  paste.type = "button";
  paste.addEventListener("click", async () => {
    try { input.value = (await navigator.clipboard.readText()).trim(); form.requestSubmit(); }
    catch { form.firstChild.textContent = "Touch and hold the box below, then tap Paste."; input.focus(); }
  });
  form.append(label, input, el("div", "row", button, navigator.clipboard && navigator.clipboard.readText ? paste : null));
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const found = input.value.trim().match(KEY);
    if (!found) { form.firstChild.textContent = input.value.includes("#") ? "That link is incomplete. Copy the whole private link and paste it again."
      : "The secret part after # is missing. The private link is much longer than the page address, so it must be pasted."; return; }
    remember(found[1]);
    history.replaceState(null, "", "#" + found[1]);
    load();
  });
  $("#list").replaceChildren(form);
}

async function load() {
  try {
    let reply = await fetch("tasks.enc", { cache: "no-store" });
    if (reply.status === 404) {                      // on your own Mac the data is not locked
      reply = await fetch("tasks.json", { cache: "no-store" });
      if (!reply.ok) throw new Error();
      data = await reply.json();
    } else {
      if (!reply.ok) throw new Error();
      const key = savedKey(), locked = new Uint8Array(await reply.arrayBuffer());
      if (!key) return askForLink("Paste your private link once to open your tasks.");
      try {
        const aes = await crypto.subtle.importKey("raw", bytes(key), "AES-GCM", false, ["decrypt"]);
        const plain = await crypto.subtle.decrypt({ name: "AES-GCM", iv: locked.slice(0, 12) }, aes, locked.slice(12));
        data = JSON.parse(new TextDecoder().decode(plain));
      } catch { return askForLink("This link does not open these tasks. Paste your newest private link."); }
    }
    render();
  } catch {
    if (!data) $("#list").replaceChildren(el("p", "empty", "Tasks could not be loaded. Check your connection and reload."));
  }
}
document.addEventListener("visibilitychange", () => { if (!document.hidden) load(); }); // fresh when reopened
load();

/* ---- Notifications ---- */
const isApple = /iPhone|iPad|iPod/.test(navigator.userAgent) || (!/Android/.test(navigator.userAgent) && navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
const isInstalled = navigator.standalone === true || matchMedia("(display-mode: standalone)").matches;
const say = (...parts) => $("#alerts").replaceChildren(...parts);
const action = (text, run) => { const b = el("button", "action", text); b.type = "button"; b.addEventListener("click", run); return b; };

async function showAlerts() {
  if (isApple && !isInstalled) {
    return say(el("p", "", "On iPhone, first add this page to your Home Screen:"),
      el("ol", "", el("li", "", "In Safari, tap Share, then Add to Home Screen."),
        el("li", "", "Open it from the new icon."), el("li", "", "Tap Alerts again.")));
  }
  if (!("serviceWorker" in navigator && "PushManager" in window && "Notification" in window)) {
    return say(el("p", "", isApple ? "Update this iPhone to iOS 16.4 or later to get notifications."
      : "This browser cannot show notifications here. Try Chrome or Firefox, or use the ntfy app."));
  }
  if (Notification.permission === "denied") {
    return say(el("p", "", "Notifications are blocked. Allow them for this page in your phone's settings, then reopen it."));
  }
  const worker = await navigator.serviceWorker.getRegistration();
  const sub = worker && await worker.pushManager.getSubscription();
  if (sub && Notification.permission === "granted") return showCode(sub);
  say(el("p", "", "Get an alert when a task is new, changed or due soon."), action("Turn on notifications", turnOn));
}

async function turnOn() {
  try {
    if (await Notification.requestPermission() !== "granted") return showAlerts();
    say(el("p", "", "Turning on…"));
    await navigator.serviceWorker.register("sw.js");
    const worker = await navigator.serviceWorker.ready;
    const key = bytes((await (await fetch("push-key.txt")).text()).trim());
    showCode(await worker.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: key }));
  } catch {
    say(el("p", "", "This phone could not reach its notification service. In mainland China, Android often needs a VPN for this. Try again, or use the ntfy app."),
      action("Try again", turnOn));
  }
}

function showCode(sub) {
  const code = btoa(JSON.stringify(sub)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  const button = action("Copy phone code", async () => {
    try { await navigator.clipboard.writeText(code); button.textContent = "Copied"; } catch {
      const box = el("textarea", "", code);
      box.readOnly = true;
      box.setAttribute("aria-label", "Phone code");
      button.replaceWith(box);
      box.select();
    }
  });
  say(el("p", "", "Notifications are on for this phone."),
    el("p", "note", "To finish, send this code privately to the person who runs the agent."), button);
}

$("#bell").setAttribute("aria-expanded", "false");
$("#bell").addEventListener("click", () => {
  const box = $("#alerts");
  box.hidden = !box.hidden;
  $("#bell").setAttribute("aria-expanded", String(!box.hidden));
  if (!box.hidden) showAlerts();
});
