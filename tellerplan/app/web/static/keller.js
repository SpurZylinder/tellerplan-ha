// Keller: Sprung von alten Etiketten, Fotos im Overlay, aufgeklappte Kisten und Regale merken.
(() => {
  // Alte QR-Etiketten zeigen auf „…#k01“: Die Übersicht springt dann zur Kistenansicht.
  const target = decodeURIComponent(location.hash.slice(1));
  const results = document.querySelector("[data-box-url]");
  if (results && /^[a-z0-9][a-z0-9-]*$/.test(target)) {
    location.replace(results.dataset.boxUrl.replace("__box__", target));
    return;
  }

  // Fotos im Overlay: Die Seite bleibt, wo sie war (in der Vollbild-App gibt es kein „Zurück“).
  const dialog = document.querySelector("[data-photo-dialog]");
  if (dialog && typeof dialog.showModal === "function") {
    const image = dialog.querySelector("img");
    document.addEventListener("click", (event) => {
      const link = event.target.closest("a[data-photo]");
      if (!link) return;
      event.preventDefault();
      image.src = link.href;
      image.alt = `Foto: ${link.dataset.photo}`;
      dialog.showModal();
    });
    // Tippen neben das Bild schließt
    dialog.addEventListener("click", (event) => {
      if (event.target === dialog) dialog.close();
    });
  }

  // Aufgeklappte Kisten und „Direkt im Regal“ für diesen Tab merken, damit „Zurück“ den Stand wiederherstellt.
  const storageKey = "keller-open-boxes";
  const readOpen = () => {
    try {
      return new Set(JSON.parse(sessionStorage.getItem(storageKey) || "[]"));
    } catch {
      return new Set();
    }
  };
  const writeOpen = (ids) => {
    try {
      sessionStorage.setItem(storageKey, JSON.stringify([...ids]));
    } catch {
      // ohne Speicher (privates Fenster) bleibt es beim Standard
    }
  };
  const restore = (root) => {
    const ids = readOpen();
    root.querySelectorAll("details[data-box-card]").forEach((card) => {
      if (ids.has(card.id)) card.open = true;
    });
  };
  restore(document);
  document.addEventListener("htmx:afterSwap", (event) => restore(event.target));
  document.addEventListener(
    "toggle",
    (event) => {
      const card = event.target;
      if (!(card instanceof HTMLDetailsElement) || !card.hasAttribute("data-box-card")) return;
      const ids = readOpen();
      if (card.open) ids.add(card.id);
      else ids.delete(card.id);
      writeOpen(ids);
    },
    true,
  );
})();
