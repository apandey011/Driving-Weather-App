(function () {
  "use strict";

  var DEFAULT_DAY = "2026-10-29";
  var select = document.getElementById("demo-day");
  var summary = document.getElementById("demo-summary");
  var body = document.querySelector("#demo-table tbody");
  var byDay = {};
  var tiers;

  function date(day, options) {
    return new Date(day + "T12:00:00").toLocaleDateString("en-US", options);
  }
  function tierOf(votes) {
    if (votes >= tiers.high) return "High";
    if (votes >= tiers.elevated) return "Elevated";
    return "Usual";
  }
  function cell(row, html, className) {
    var td = document.createElement("td");
    if (className) td.className = className;
    td.innerHTML = html;
    row.appendChild(td);
  }

  function load(data) {
    tiers = data.tiers;
    var c = {};
    data.columns.forEach(function (name, i) { c[name] = i; });
    data.rows.forEach(function (row) {
      var day = data.days[row[c.day]];
      var ticker = data.tickers[row[c.ticker]];
      var past = row[c.similar][0];
      (byDay[day] = byDay[day] || []).push({
        symbol: ticker.symbol,
        name: ticker.name,
        votes: row[c.votes],
        share: row[c.share],
        low: row[c.low_pct],
        high: row[c.high_pct],
        actual: row[c.actual_pct],
        big: row[c.big] === 1,
        similar: data.tickers[past[0]].symbol + ", " + date(data.days[past[1]], { month: "short", day: "numeric" }) +
          " (moved " + past[3].toFixed(1) + "%)",
      });
    });
    data.test_days.forEach(function (day) {
      byDay[day].sort(function (a, b) { return b.share - a.share || a.symbol.localeCompare(b.symbol); });
      var option = document.createElement("option");
      option.value = day;
      option.textContent = date(day, { weekday: "short", month: "short", day: "numeric", year: "numeric" });
      select.appendChild(option);
    });
    select.value = byDay[DEFAULT_DAY] ? DEFAULT_DAY : data.test_days[data.test_days.length - 1];
    select.addEventListener("change", render);
    render();
  }

  function render() {
    var items = byDay[select.value];
    var counts = { High: 0, Elevated: 0, Usual: 0 };
    var big = 0;
    body.textContent = "";
    items.forEach(function (item) {
      var tier = tierOf(item.votes);
      counts[tier] += 1;
      if (item.big) big += 1;
      var row = document.createElement("tr");
      cell(row, "<strong>" + item.symbol + "</strong><span class=\"name\">" + item.name + "</span>");
      cell(row, "<span class=\"tier tier-" + tier.toLowerCase() + "\">" + tier + "</span> (" + item.votes + " of 20)");
      cell(row, item.low.toFixed(1) + "–" + item.high.toFixed(1) + "%", "num");
      cell(row, item.big ? "<span class=\"big\">" + item.actual.toFixed(1) + "% (big)</span>" : item.actual.toFixed(1) + "%",
        "num");
      cell(row, item.similar, "col-similar");
      body.appendChild(row);
    });
    summary.textContent = items.length + " stocks: " + counts.High + " High, " + counts.Elevated + " Elevated, " +
      counts.Usual + " Usual. " + big + " of them turned out to be big days.";
  }

  fetch("data/outlooks.json")
    .then(function (response) {
      if (!response.ok) throw new Error(response.status);
      return response.json();
    })
    .then(load)
    .catch(function () {
      summary.textContent = "The demo data could not be loaded. Please refresh the page.";
    });
})();
