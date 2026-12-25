// Reading taste page: shuffle the recommendations.
(function () {
  "use strict";

  // --- "What to read next": a preset picks which books can appear; Shuffle shows
  // a different random set of 9, with at most 3 of one genre.
  const list = document.getElementById("taste-picks");
  const shuffle = document.getElementById("picks-shuffle");
  const presets = Array.from(document.querySelectorAll(".taste-preset"));
  const note = document.getElementById("picks-note");
  if (list && shuffle) {
    const cards = Array.from(list.children);
    const count = Number(list.dataset.count) || 9;
    const maxZh = Number(list.dataset.maxZh);
    const maxGenre = Number(list.dataset.maxGenre);
    let preset = "taste";
    let previous = new Set(cards.filter((c) => !c.hidden));

    function show() {
      const order = cards.filter((c) => c.dataset.presets.split(" ").includes(preset));
      // Weighted shuffle: a book with weight 0.3 turns up about a third as often as one with 1.
      // Books from the last set count a quarter, so Shuffle doesn't hand back the same books.
      const key = new Map(order.map((c) => {
        const w = (Number(c.dataset.weight) || 1) * (previous.has(c) ? 0.25 : 1);
        return [c, Math.random() ** (1 / w)];
      }));
      order.sort((a, b) => key.get(b) - key.get(a));
      const genres = {};
      const chosen = new Set();
      let zh = 0;
      function take(card) {
        if (chosen.size === count || chosen.has(card)) return;
        if ((genres[card.dataset.genre] || 0) >= maxGenre) return;   // spread across genres
        if (card.dataset.lang === "zh") {            // keep Chinese-language books to about 10%
          if (zh >= maxZh) return;
          zh++;
        }
        genres[card.dataset.genre] = (genres[card.dataset.genre] || 0) + 1;
        chosen.add(card);
      }
      order.forEach(take);
      previous = chosen;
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
