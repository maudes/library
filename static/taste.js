// Reading taste page: shuffle the recommendations.
(function () {
  "use strict";

  // --- "What to read next": a preset picks which books can appear; Shuffle shows
  // a different random set of 9, one book per genre first, then any.
  const list = document.getElementById("taste-picks");
  const shuffle = document.getElementById("picks-shuffle");
  const presets = Array.from(document.querySelectorAll(".taste-preset"));
  const note = document.getElementById("picks-note");
  if (list && shuffle) {
    const cards = Array.from(list.children);
    const count = Number(list.dataset.count) || 9;
    let preset = "taste";

    function show() {
      const order = cards.filter((c) => c.dataset.presets.split(" ").includes(preset));
      // Weighted shuffle: a book with weight 0.3 turns up about a third as often as one with 1.
      const key = new Map(order.map((c) => [c, Math.random() ** (1 / (Number(c.dataset.weight) || 1))]));
      order.sort((a, b) => key.get(b) - key.get(a));
      const genres = new Set();
      const chosen = new Set();
      for (const card of order) {
        if (chosen.size === count) break;
        if (genres.has(card.dataset.genre)) continue;
        genres.add(card.dataset.genre);
        chosen.add(card);
      }
      for (const card of order) {            // fewer genres than slots: fill the rest
        if (chosen.size === count) break;
        chosen.add(card);
      }
      cards.forEach((card) => { card.hidden = !chosen.has(card); });
      chosen.forEach((card) => list.appendChild(card));
    }

    shuffle.addEventListener("click", show);
    presets.forEach((button) => button.addEventListener("click", () => {
      preset = button.dataset.preset;
      presets.forEach((b) => b.setAttribute("aria-pressed", String(b === button)));
      if (note && note.dataset[preset]) note.textContent = note.dataset[preset];
      show();
    }));
  }
})();
