// Import läuft: alle Import-Knöpfe sperren und die Laufzeit zeigen, bis die Antwort da ist.
// Den Schutz gegen zwei Importe zugleich hat der Server (web/pages/imports.py).
(() => {
  const forms = [...document.querySelectorAll("form[data-import]")];
  const buttons = forms.flatMap((form) => [...form.querySelectorAll("button")]);
  let timer = null;
  let status = null;

  function start(form) {
    const started = Date.now();
    const seconds = document.createElement("span");
    // Nur der Start wird vorgelesen, nicht jede Sekunde
    seconds.setAttribute("aria-hidden", "true");
    status = document.createElement("p");
    status.className = "busy";
    status.setAttribute("role", "status");
    status.append("Import läuft, bitte warten …", seconds);
    form.append(status);
    buttons.forEach((button) => (button.disabled = true));
    timer = setInterval(() => {
      seconds.textContent = `${Math.round((Date.now() - started) / 1000)} s`;
    }, 1000);
  }

  function reset() {
    clearInterval(timer);
    timer = null;
    status?.remove();
    buttons.forEach((button) => (button.disabled = false));
  }

  forms.forEach((form) =>
    form.addEventListener("submit", (event) => {
      if (timer !== null) event.preventDefault();
      else start(form);
    }),
  );
  // „Zurück“ holt die Seite samt gesperrter Knöpfe aus dem Speicher des Browsers
  window.addEventListener("pageshow", (event) => event.persisted && reset());
})();
