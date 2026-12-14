const $ = (id) => document.getElementById(id);
const select = $("comparison");
const counts = new Intl.NumberFormat("en-GB");
const percents = new Intl.NumberFormat("en-GB", {
  style: "percent",
  maximumFractionDigits: 1,
  signDisplay: "exceptZero",
});

const hasText = (value) => typeof value === "string" && value.trim().length > 0;
const isCount = (value) => Number.isSafeInteger(value) && value >= 0;
const optionalText = (value) => value == null || hasText(value);
const count = (value) => value == null ? "Not supplied" : counts.format(value);

function node(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text != null) element.textContent = text;
  return element;
}

function sourceLink(value) {
  if (!hasText(value)) throw new Error("Source URL missing");
  const url = new URL(value);
  if (!["https:", "http:"].includes(url.protocol)) throw new Error("Invalid source URL");
  return url.href;
}

function validate(data) {
  if (!data || !hasText(data.defaultId) || !hasText(data.attribution) || !Array.isArray(data.cases)) {
    throw new Error("Invalid evidence document");
  }
  sourceLink(data.sourceUrl);
  sourceLink(data.reportUrl);

  const ids = new Set();
  for (const item of data.cases) {
    if (!item || ![item.id, item.station, item.period0, item.period1].every(hasText) || ids.has(item.id)) {
      throw new Error("Invalid comparison");
    }
    ids.add(item.id);
    const figures = [item.raw0, item.raw1, item.matched0, item.matched1, item.matchedHours,
      item.available0, item.available1, item.expected0, item.expected1];
    if (!figures.every((value) => value == null || isCount(value))) {
      throw new Error("Invalid count");
    }
    for (const i of [0, 1]) {
      const available = item[`available${i}`];
      const expected = item[`expected${i}`];
      if ((available != null && expected != null && available > expected) ||
          (item.matchedHours != null && available != null && item.matchedHours > available)) {
        throw new Error("Inconsistent coverage");
      }
    }

    if (!Array.isArray(item.notes) || !item.notes.every(hasText) || !Array.isArray(item.examples) ||
        !item.examples.every((row) => row && hasText(row.status) && hasText(row.slot) &&
          [row.time0, row.time1, row.ref0, row.ref1, row.mark0, row.mark1].every(optionalText) &&
          [row.raw0, row.raw1].every((value) => value == null || Number.isFinite(value)))) {
      throw new Error("Invalid row evidence");
    }
  }
  if (!ids.has(data.defaultId)) throw new Error("Default comparison missing");
  return data;
}

function changeFor(first, second, matchedHours) {
  if (first == null || second == null) return { reason: "One or both totals were not supplied." };
  if (first === 0) return { reason: "The earlier total is zero." };
  if (matchedHours == null) return { reason: "Matched-hour coverage was not supplied." };
  if (matchedHours === 0) return { reason: "No matching hours in these periods." };
  return { value: (second - first) / first };
}

function percent(value) {
  if (value !== 0 && Math.abs(value) < 0.0005) return value < 0 ? "−<0.1%" : "+<0.1%";
  return percents.format(value).replace("-", "−");
}

function showChange(kind, first, second, result, extent) {
  const heading = $(`${kind}-change`);
  const reason = $(`${kind}-reason`);
  const bar = $(`${kind}-bar`);
  const valid = result.value != null;
  heading.textContent = valid ? percent(result.value) : "Not comparable";
  heading.classList.toggle("unavailable", !valid);
  reason.textContent = result.reason || "";
  reason.hidden = valid;
  bar.parentElement.hidden = !valid;
  if (valid) {
    const width = extent === 0 ? 0 : 50 * Math.abs(result.value) / extent;
    bar.style.width = `${width}%`;
    bar.style.left = `${result.value < 0 ? 50 - width : 50}%`;
  }

  const totals = $(`${kind}-totals`);
  const arrow = node("span", null, " → ");
  arrow.setAttribute("aria-hidden", "true");
  totals.replaceChildren(
    document.createTextNode(count(first)),
    node("span", "sr-only", " to "),
    arrow,
    document.createTextNode(`${count(second)} passings`),
  );
}

function coverageRow(period, expected, available, matched) {
  const row = node("div", "coverage-row");
  row.append(node("p", "coverage-label", period));
  if (expected == null || available == null || matched == null) {
    row.append(node("p", "coverage-description", "Coverage not supplied."));
    return row;
  }
  if (expected === 0) {
    row.append(node("p", "coverage-description", "No expected hours."));
    return row;
  }

  const missing = expected - available;
  const unmatched = available - matched;
  const track = node("div", "coverage-track");
  track.setAttribute("aria-hidden", "true");
  for (const [category, amount] of [["missing", missing], ["unmatched", unmatched], ["matched", matched]]) {
    if (amount === 0) continue;
    const bar = node("span", category);
    bar.style.width = `${100 * amount / expected}%`;
    track.append(bar);
  }
  row.append(track, node("p", "coverage-description",
    `${count(expected)} expected hours · ${count(missing)} missing / unqualified · ` +
    `${count(unmatched)} qualified, not matched · ${count(matched)} matched`));
  return row;
}

function example(item, row) {
  const entry = node("li", "example");
  const heading = node("p", "example-heading");
  heading.append(node("strong", "eyebrow", row.status), node("span", null, row.slot));
  const periods = node("dl", "example-periods");
  for (const i of [0, 1]) {
    const series = node("div");
    const raw = row[`raw${i}`];
    const mark = row[`mark${i}`];
    series.append(
      node("dt", null, item[`period${i}`]),
      node("dd", null, row[`time${i}`] || "No timestamp"),
      node("dd", null, row[`ref${i}`] || "No sheet / row reference"),
      node("dd", null, mark ? `Excluded: ${mark}` :
        (raw == null ? "Raw value: unavailable" : `Raw value: ${raw} bicycle passings`)),
    );
    periods.append(series);
  }
  entry.append(heading, periods);
  return entry;
}

function render(item, announce) {
  const raw = changeFor(item.raw0, item.raw1, item.matchedHours);
  const matched = changeFor(item.matched0, item.matched1, item.matchedHours);
  const extent = Math.max(Math.abs(raw.value ?? 0), Math.abs(matched.value ?? 0));
  $("comparison-periods").textContent = `${item.period0} to ${item.period1}`;
  showChange("raw", item.raw0, item.raw1, raw, extent);
  showChange("matched", item.matched0, item.matched1, matched, extent);
  $("change-key").hidden = raw.value == null && matched.value == null;
  $("matched-hours").textContent = item.matchedHours == null ?
    "Matched hours not supplied" : `${count(item.matchedHours)} matched hours`;
  $("coverage-rows").replaceChildren(
    coverageRow(item.period0, item.expected0, item.available0, item.matchedHours),
    coverageRow(item.period1, item.expected1, item.available1, item.matchedHours),
  );
  $("examples").replaceChildren(...item.examples.map((row) => example(item, row)));
  $("no-examples").hidden = item.examples.length > 0;
  $("notes").replaceChildren(...item.notes.map((note) => node("li", null, note)));
  $("case-notes").hidden = item.notes.length === 0;
  if (announce) {
    $("selection-status").textContent =
      `${item.station}, ${item.period0} to ${item.period1}. ` +
      `Raw change: ${$("raw-change").textContent}. Same counting hours: ${$("matched-change").textContent}.`;
  }
}

async function load() {
  $("load-status").hidden = false;
  $("load-status").textContent = "Loading frozen evidence…";
  try {
    const response = await fetch("./evidence.json", { cache: "no-store" });
    if (!response.ok) throw new Error(`Evidence request failed (${response.status})`);
    const data = validate(await response.json());
    $("source-link").href = sourceLink(data.sourceUrl);
    $("report-link").href = sourceLink(data.reportUrl);
    $("attribution").textContent = data.attribution;

    for (const item of data.cases) {
      select.add(new Option(`${item.station} · ${item.period0} vs ${item.period1}`, item.id));
    }
    const cases = new Map(data.cases.map((item) => [item.id, item]));
    select.value = data.defaultId;
    render(cases.get(select.value), false);
    select.addEventListener("change", () => render(cases.get(select.value), true));
    select.disabled = false;
    $("slip-body").hidden = false;
    $("load-status").hidden = true;
  } catch {
    $("slip-body").hidden = true;
    select.disabled = true;
    $("load-status").hidden = true;
    $("load-error").hidden = false;
    $("load-error").textContent =
      "Frozen evidence unavailable. No comparison is shown. Open the page over HTTP and check that a valid evidence.json is next to index.html.";
  }
}

load();
