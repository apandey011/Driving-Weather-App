(function () {
  "use strict";

  var DEFAULT_DAY = "2026-10-29";
  var TIER_NAMES = { usual: "Usual", elevated: "Elevated", high: "High" };

  var els = {
    day: document.getElementById("demo-day"),
    prev: document.getElementById("demo-prev"),
    next: document.getElementById("demo-next"),
    reveal: document.getElementById("demo-reveal"),
    summary: document.getElementById("demo-summary"),
    table: document.getElementById("demo-table"),
    body: document.querySelector("#demo-table tbody"),
    detail: document.getElementById("demo-detail"),
  };
  var state = { data: null, byDay: {}, days: [], selected: null };

  function date(day, options) {
    return new Date(day + "T12:00:00").toLocaleDateString("en-US", options);
  }
  function longDate(day) {
    return date(day, { weekday: "short", month: "short", day: "numeric", year: "numeric" });
  }
  function shortDate(day) {
    return date(day, { month: "short", day: "numeric", year: "numeric" });
  }
  function pct(value) {
    return value.toFixed(1) + "%";
  }
  function tierOf(votes) {
    var tiers = state.data.tiers;
    if (votes >= tiers.high) return "high";
    if (votes >= tiers.elevated) return "elevated";
    return "usual";
  }
  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }
  function badge(tier) {
    return el("span", "badge tier-" + tier, TIER_NAMES[tier]);
  }
  function meter(votes, tier) {
    var box = el("span", "meter tier-" + tier + "-ink");
    box.setAttribute("aria-hidden", "true");
    for (var i = 0; i < state.data.out_of; i++) box.appendChild(el("i", i < votes ? "on" : ""));
    return box;
  }

  function load(data) {
    state.data = data;
    var c = {};
    data.columns.forEach(function (name, i) { c[name] = i; });
    data.rows.forEach(function (row) {
      var ticker = data.tickers[row[c.ticker]];
      var item = {
        day: data.days[row[c.day]],
        symbol: ticker.symbol,
        name: ticker.name,
        votes: row[c.votes],
        share: row[c.share],
        low: row[c.low_pct],
        high: row[c.high_pct],
        expected: row[c.expected],
        actual: row[c.actual],
        actualPct: row[c.actual_pct],
        big: row[c.big] === 1,
        environment: data.environments[row[c.environment]],
        similar: row[c.similar].map(function (s) {
          var past = data.tickers[s[0]];
          return { symbol: past.symbol, name: past.name, day: data.days[s[1]], actual: s[2], actualPct: s[3] };
        }),
      };
      item.tier = tierOf(item.votes);
      item.inside = item.actualPct >= item.low && item.actualPct <= item.high;
      (state.byDay[item.day] = state.byDay[item.day] || []).push(item);
    });
    state.days = data.test_days.slice();
    state.days.forEach(function (day) {
      state.byDay[day].sort(function (a, b) { return b.share - a.share || a.symbol.localeCompare(b.symbol); });
      var option = el("option", null, longDate(day));
      option.value = day;
      els.day.appendChild(option);
    });
    els.day.value = state.byDay[DEFAULT_DAY] ? DEFAULT_DAY : state.days[state.days.length - 1];
    els.day.addEventListener("change", function () { state.selected = null; render(); });
    els.prev.addEventListener("click", function () { step(-1); });
    els.next.addEventListener("click", function () { step(1); });
    els.reveal.addEventListener("change", render);
    render();
  }

  function step(by) {
    var i = state.days.indexOf(els.day.value) + by;
    if (i < 0 || i >= state.days.length) return;
    els.day.value = state.days[i];
    state.selected = null;
    render();
  }

  function render() {
    var day = els.day.value;
    var items = state.byDay[day];
    var reveal = els.reveal.checked;
    var i = state.days.indexOf(day);
    els.prev.disabled = i <= 0;
    els.next.disabled = i >= state.days.length - 1;
    els.table.classList.toggle("hide-outcome", !reveal);
    if (!state.selected || state.selected.day !== day) state.selected = items[0];

    var counts = { usual: 0, elevated: 0, high: 0 };
    var big = 0, warnedBig = 0;
    items.forEach(function (item) {
      counts[item.tier] += 1;
      if (item.big) big += 1;
      if (item.big && item.tier !== "usual") warnedBig += 1;
    });
    var warned = counts.elevated + counts.high;
    var text = "<strong>" + longDate(day) + "</strong> · " + items.length + " stocks · " +
      counts.high + " High · " + counts.elevated + " Elevated · " + counts.usual + " Usual";
    if (reveal) {
      text += " · <strong>" + big + " turned out big</strong>";
      if (warned) text += " (" + warnedBig + " of " + warned + " warnings right)";
    }
    els.summary.innerHTML = text;

    els.body.textContent = "";
    items.forEach(function (item) {
      var tr = el("tr", item === state.selected ? "is-selected" : "");
      var stock = el("th");
      stock.scope = "row";
      var button = el("button", "stock-button", item.symbol);
      button.type = "button";
      button.setAttribute("aria-pressed", item === state.selected ? "true" : "false");
      button.setAttribute("aria-label", item.symbol + ", " + item.name + ": show details");
      stock.appendChild(button);
      stock.appendChild(el("span", "stock-name", item.name));
      tr.appendChild(stock);

      var outlook = el("td", "outlook-cell");
      outlook.appendChild(badge(item.tier));
      var wrap = el("span", "votes");
      wrap.appendChild(meter(item.votes, item.tier));
      wrap.appendChild(el("span", null, item.votes + " of " + state.data.out_of));
      outlook.appendChild(wrap);
      tr.appendChild(outlook);

      tr.appendChild(el("td", "num", item.low.toFixed(1) + "–" + pct(item.high)));
      tr.appendChild(el("td", "col-env", item.environment));

      var outcome = el("td", "col-outcome num");
      outcome.appendChild(el("span", item.big ? "outcome-big" : null, pct(item.actualPct) + (item.big ? " · Big" : "")));
      outcome.appendChild(el("span", "outcome-note", item.inside ? "inside range" : "outside range"));
      tr.appendChild(outcome);

      tr.addEventListener("click", function () { select(item); });
      els.body.appendChild(tr);
    });
    renderDetail(state.selected, reveal);
  }

  function select(item) {
    state.selected = item;
    render();
    if (window.matchMedia("(max-width: 999px)").matches) {
      els.detail.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }
  }

  function renderDetail(item, reveal) {
    var box = els.detail;
    box.textContent = "";
    box.appendChild(el("p", "kicker", "9:00 AM outlook · " + shortDate(item.day)));
    box.appendChild(el("h3", null, item.symbol));
    box.appendChild(el("p", "detail-company", item.name));
    box.appendChild(badge(item.tier));

    var grid = el("dl", "detail-grid");
    function add(label, value, note, wide) {
      var div = el("div", wide ? "wide" : null);
      div.appendChild(el("dt", null, label));
      var dd = el("dd", null, value);
      if (note) dd.appendChild(el("small", null, note));
      div.appendChild(dd);
      grid.appendChild(div);
    }
    add("Similar mornings that were big", item.votes + " of " + state.data.out_of, "Typical morning: 4 of 20");
    add("Likely price travel", pct(item.low) + " – " + pct(item.high), "10th–90th percentile");
    add("Expected size", item.expected.toFixed(2) + "× normal", "KNN, 25 nearest mornings");
    add("News environment", item.environment, null);
    box.appendChild(grid);

    box.appendChild(el("p", "detail-section-title", "Most similar past mornings"));
    var list = el("ul", "similar");
    item.similar.forEach(function (past) {
      var li = el("li");
      li.appendChild(el("span", null, past.symbol + " · " + shortDate(past.day)));
      li.appendChild(el("span", null, "moved " + pct(past.actualPct) + " (" + past.actual.toFixed(1) + "× normal)"));
      list.appendChild(li);
    });
    box.appendChild(list);

    if (reveal) {
      var verdict = item.big ? "a big day" : "not a big day";
      var range = item.inside ? "inside the likely range" : (item.actualPct > item.high ? "above" : "below") + " the likely range";
      box.appendChild(el("p", "happened", "What happened: " + item.symbol + " traveled " + pct(item.actualPct) +
        " (" + item.actual.toFixed(2) + "× normal), " + verdict + ", " + range + "."));
    }
  }

  fetch("data/outlooks.json")
    .then(function (response) {
      if (!response.ok) throw new Error(response.status);
      return response.json();
    })
    .then(load)
    .catch(function () {
      els.summary.textContent = "The outlook data could not be loaded. Please refresh the page.";
      els.summary.classList.add("demo-error");
    });
})();
