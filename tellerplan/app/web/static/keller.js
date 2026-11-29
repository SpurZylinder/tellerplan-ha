// Alte QR-Etiketten zeigen auf „…#k01“: Die Übersicht springt dann zur Kistenansicht.
(() => {
  const target = decodeURIComponent(location.hash.slice(1));
  const results = document.querySelector("[data-box-url]");
  if (!results || !/^[a-z0-9][a-z0-9-]*$/.test(target)) return;
  location.replace(results.dataset.boxUrl.replace("__box__", target));
})();
