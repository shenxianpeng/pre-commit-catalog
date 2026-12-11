// Home page list (index.md): search, category tabs and sort for the tiles.
// Without JavaScript every tile is shown, in ranking order, and the tabs
// are links to the category pages.
(function () {
  "use strict";
  var root = document.querySelector(".catalog-browse");
  if (!root) return;

  var grid = root.querySelector(".catalog-grid");
  var tiles = Array.prototype.slice.call(grid.children);
  var search = root.querySelector('input[type="search"]');
  var sort = root.querySelector("select");
  var tabs = Array.prototype.slice.call(root.querySelectorAll(".catalog-tabs a"));
  var count = root.querySelector(".catalog-shown");
  var more = root.querySelector(".catalog-more");
  var first = Number(root.dataset.first) || 120;
  var noun = root.dataset.noun || "items";
  var state = { q: "", category: "", sort: "used", all: false };

  tiles.forEach(function (tile) {
    tile._q = tile.dataset.q.toLowerCase();
  });

  function apply() {
    var q = state.q.toLowerCase();
    var key = state.sort;
    var sorted = tiles.slice().sort(function (a, b) {
      if (key === "name") return a.dataset.name.localeCompare(b.dataset.name);
      return Number(b.dataset[key]) - Number(a.dataset[key]) || Number(a.dataset.rank) - Number(b.dataset.rank);
    });
    var matches = 0;
    var limit = state.all || q || state.category ? Infinity : first;
    sorted.forEach(function (tile) {
      var match = (!q || tile._q.indexOf(q) !== -1) && (!state.category || tile.dataset.category === state.category);
      if (match) matches++;
      tile.hidden = !match || matches > limit;
      grid.appendChild(tile);
    });
    count.textContent = matches === tiles.length ? tiles.length.toLocaleString("en") + " " + noun : matches.toLocaleString("en") + " of " + tiles.length.toLocaleString("en") + " " + noun;
    more.hidden = matches <= limit;
    tabs.forEach(function (tab) {
      tab.setAttribute("aria-current", tab.dataset.category === state.category ? "true" : "false");
    });
    var params = new URLSearchParams();
    if (state.q) params.set("q", state.q);
    if (state.category) params.set("category", state.category);
    if (state.sort !== "used") params.set("sort", state.sort);
    var query = params.toString();
    history.replaceState(null, "", location.pathname + (query ? "?" + query : "") + location.hash);
  }

  var params = new URLSearchParams(location.search);
  state.q = params.get("q") || "";
  state.category = params.get("category") || "";
  state.sort = params.get("sort") || "used";
  search.value = state.q;
  sort.value = state.sort;

  search.addEventListener("input", function () {
    state.q = search.value.trim();
    apply();
  });
  sort.addEventListener("change", function () {
    state.sort = sort.value;
    apply();
  });
  tabs.forEach(function (tab) {
    tab.addEventListener("click", function (e) {
      e.preventDefault();
      state.category = tab.dataset.category;
      apply();
    });
  });
  more.addEventListener("click", function () {
    state.all = true;
    apply();
  });

  root.classList.add("is-ready");
  apply();
})();
