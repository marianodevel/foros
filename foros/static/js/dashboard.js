/* Calendario mensual del dashboard general */
(function () {
  "use strict";

  const label = document.getElementById("cal-label");
  const grid = document.getElementById("cal-grid");
  if (!label || !grid) return;

  const MESES = [
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
  ];
  const hoy = new Date();
  const anio = hoy.getFullYear();
  const mes = hoy.getMonth();

  label.textContent =
    MESES[mes].charAt(0).toUpperCase() + MESES[mes].slice(1) + " " + anio;

  let primerDia = new Date(anio, mes, 1).getDay();
  primerDia = primerDia === 0 ? 6 : primerDia - 1; // lunes = 0
  const diasMes = new Date(anio, mes + 1, 0).getDate();

  const frag = document.createDocumentFragment();
  for (let i = 0; i < primerDia; i++) {
    const c = document.createElement("div");
    c.className = "cal-d off";
    c.setAttribute("aria-hidden", "true");
    frag.appendChild(c);
  }
  for (let d = 1; d <= diasMes; d++) {
    const c = document.createElement("div");
    c.className = "cal-d" + (d === hoy.getDate() ? " today" : "");
    if (d === hoy.getDate()) {
      c.setAttribute("aria-current", "date");
    }
    c.textContent = String(d);
    frag.appendChild(c);
  }
  grid.appendChild(frag);
})();
