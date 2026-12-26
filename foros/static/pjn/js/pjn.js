/* Comportamientos de la interfaz de escritorio de PJN. */
(function () {
  "use strict";

  const normalizarTexto =
    window.forosNormalizarTexto ||
    function (texto) {
      return (texto || "")
        .toString()
        .normalize("NFD")
        .replace(/[\u0300-\u036f]/g, "")
        .toLowerCase();
    };

  function inicializarToasts() {
    if (typeof window.bootstrap === "undefined" || !window.bootstrap.Toast) {
      return;
    }
    document.querySelectorAll(".siped-toast:not(.initialized)").forEach((toastEl) => {
      toastEl.classList.add("initialized");
      const esPersistente = toastEl.dataset.bsAutohide === "false";
      const delay = Number(toastEl.dataset.bsDelay || 5000);
      const toast = new window.bootstrap.Toast(toastEl, { autohide: false });
      toast.show();

      let temporizador = null;
      const programarCierre = () => {
        if (esPersistente) return;
        window.clearTimeout(temporizador);
        temporizador = window.setTimeout(() => {
          if (toastEl.contains(document.activeElement)) {
            return;
          }
          toast.hide();
        }, delay);
      };

      toastEl.addEventListener("focusin", () => window.clearTimeout(temporizador));
      toastEl.addEventListener("focusout", () => {
        if (!toastEl.contains(document.activeElement)) {
          programarCierre();
        }
      });
      toastEl.addEventListener("hidden.bs.toast", () => {
        window.clearTimeout(temporizador);
        toastEl.remove();
      });

      programarCierre();
    });
  }

  function manejarDescargaIndividual() {
    const nodo = document.getElementById("estado_fase_individual");
    if (!nodo || !nodo.dataset.descargaBase || nodo.dataset.descargaEjecutada === "1") {
      return;
    }
    const selectId = nodo.dataset.descargaSelect || "id_expediente_seleccionado";
    const select = document.getElementById(selectId);
    if (!select || !select.value) {
      return;
    }
    const base = nodo.dataset.descargaBase;
    nodo.dataset.descargaEjecutada = "1";
    delete nodo.dataset.descargaBase;
    const url = base.replace("/0/", `/${encodeURIComponent(select.value)}/`);
    window.location.href = url;
  }

  function inicializarBuscadorExpedientes() {
    const MAX_RESULTADOS = 50;

    document.querySelectorAll("[data-buscador-expediente]").forEach((wrapper) => {
      if (wrapper.dataset.buscadorListo === "1") {
        return;
      }

      const selectId = wrapper.dataset.buscadorExpediente;
      const select = selectId ? document.getElementById(selectId) : null;
      const comboboxUi = wrapper.querySelector("[data-combobox-ui]");
      const fallback = wrapper.querySelector("[data-combobox-fallback]");
      const fallbackSubmit = wrapper.querySelector("[data-combobox-fallback-submit]");
      const input = wrapper.querySelector('input[role="combobox"]');
      const lista = wrapper.querySelector('ul[role="listbox"]');
      const btnLimpiar = wrapper.querySelector("[data-combobox-limpiar]");
      const estado = wrapper.querySelector("[data-combobox-estado]");
      const errorEl = wrapper.querySelector("[data-combobox-error]");
      const form = wrapper.closest("form");

      if (!select || !comboboxUi || !fallback || !input || !lista) {
        return;
      }

      wrapper.dataset.buscadorListo = "1";

      const opciones = Array.from(select.options)
        .filter((opt) => opt.value !== "")
        .map((opt) => {
          const numero = opt.dataset.numero || opt.value;
          const caratula = opt.dataset.caratula || opt.textContent.trim();
          const dependencia = opt.dataset.dependencia || "";
          const fecha = opt.dataset.fecha || "";
          return {
            value: opt.value,
            numero,
            caratula,
            dependencia,
            fecha,
            etiqueta: opt.textContent.trim(),
            textoBusqueda: normalizarTexto(
              `${numero} ${caratula} ${dependencia} ${fecha} ${opt.textContent}`,
            ),
          };
        });

      let resultadosVisibles = [];
      let indiceActivo = -1;
      let listaAbierta = false;

      select.required = false;
      fallback.hidden = true;
      if (fallbackSubmit) {
        fallbackSubmit.disabled = true;
      }
      comboboxUi.hidden = false;

      function actualizarEstado(texto) {
        if (estado) {
          estado.textContent = texto;
        }
      }

      function mostrarError(mensaje) {
        if (errorEl) {
          errorEl.textContent = mensaje;
          errorEl.hidden = false;
        }
        input.setAttribute("aria-invalid", "true");
      }

      function limpiarError() {
        if (errorEl) {
          errorEl.textContent = "";
          errorEl.hidden = true;
        }
        input.removeAttribute("aria-invalid");
      }

      function estadoInicial() {
        if (opciones.length === 0) {
          return "No hay expedientes PJN sincronizados.";
        }
        return `${opciones.length} ${
          opciones.length === 1
            ? "expediente disponible"
            : "expedientes disponibles"
        }`;
      }

      function cerrarLista() {
        listaAbierta = false;
        indiceActivo = -1;
        lista.hidden = true;
        input.setAttribute("aria-expanded", "false");
        input.removeAttribute("aria-activedescendant");
      }

      function actualizarOpcionActiva() {
        lista.querySelectorAll('[role="option"]').forEach((nodo, idx) => {
          const activo = idx === indiceActivo;
          nodo.classList.toggle("active", activo);
          nodo.setAttribute(
            "aria-selected",
            activo || nodo.dataset.value === select.value ? "true" : "false",
          );
          if (activo) {
            input.setAttribute("aria-activedescendant", nodo.id);
            nodo.scrollIntoView({ block: "nearest" });
          }
        });
        if (indiceActivo < 0) {
          input.removeAttribute("aria-activedescendant");
        }
      }

      function abrirLista(consulta, activarPrimero) {
        if (input.disabled) {
          return;
        }
        const tokens = normalizarTexto(consulta).trim().split(/\s+/).filter(Boolean);
        const coincidencias =
          tokens.length === 0
            ? opciones
            : opciones.filter((item) =>
                tokens.every((token) => item.textoBusqueda.includes(token)),
              );
        resultadosVisibles = coincidencias.slice(0, MAX_RESULTADOS);
        lista.replaceChildren();

        if (resultadosVisibles.length === 0) {
          const vacio = document.createElement("li");
          vacio.className = "list-group-item small text-body-secondary";
          vacio.setAttribute("role", "presentation");
          vacio.textContent = consulta.trim()
            ? `Sin coincidencias para «${consulta.trim()}».`
            : "No hay expedientes PJN sincronizados.";
          lista.appendChild(vacio);
          indiceActivo = -1;
          actualizarEstado("Sin coincidencias");
        } else {
          resultadosVisibles.forEach((item, idx) => {
            const li = document.createElement("li");
            li.id = `${selectId}-opcion-${idx}`;
            li.className =
              "list-group-item list-group-item-action siped-combobox-opcion";
            li.setAttribute("role", "option");
            li.dataset.value = item.value;
            li.dataset.index = String(idx);
            li.setAttribute(
              "aria-selected",
              item.value === select.value ? "true" : "false",
            );

            const cabecera = document.createElement("div");
            cabecera.className =
              "d-flex justify-content-between align-items-baseline gap-2";

            const nroEl = document.createElement("span");
            nroEl.className = "fw-semibold text-break";
            nroEl.textContent = item.numero;
            cabecera.appendChild(nroEl);

            if (item.fecha) {
              const fechaEl = document.createElement("span");
              fechaEl.className = "siped-combobox-fecha text-nowrap";
              fechaEl.textContent = item.fecha;
              cabecera.appendChild(fechaEl);
            }

            const caratulaEl = document.createElement("div");
            caratulaEl.className = "small siped-combobox-caratula";
            caratulaEl.textContent = item.caratula;

            li.appendChild(cabecera);
            li.appendChild(caratulaEl);

            if (item.dependencia) {
              const depEl = document.createElement("div");
              depEl.className = "siped-combobox-meta";
              depEl.textContent = item.dependencia;
              li.appendChild(depEl);
            }

            lista.appendChild(li);
          });

          indiceActivo = activarPrimero ? 0 : -1;
          actualizarEstado(
            consulta.trim()
              ? `${coincidencias.length} ${
                  coincidencias.length === 1 ? "coincidencia" : "coincidencias"
                } de ${opciones.length}`
              : estadoInicial(),
          );
        }

        listaAbierta = true;
        lista.hidden = false;
        input.setAttribute("aria-expanded", "true");
        actualizarOpcionActiva();
      }

      function seleccionarOpcion(item) {
        select.value = item.value;
        select.dispatchEvent(new Event("change", { bubbles: true }));
        input.value = item.etiqueta;
        if (btnLimpiar) {
          btnLimpiar.hidden = false;
        }
        limpiarError();
        cerrarLista();
        actualizarEstado(`Seleccionado: ${item.numero}`);
      }

      function limpiarSeleccion(enfocar) {
        select.value = "";
        select.dispatchEvent(new Event("change", { bubbles: true }));
        input.value = "";
        if (btnLimpiar) {
          btnLimpiar.hidden = true;
        }
        limpiarError();
        actualizarEstado(estadoInicial());
        cerrarLista();
        if (enfocar) {
          input.focus();
        }
      }

      function validarSeleccion() {
        if (select.value) {
          limpiarError();
          return true;
        }
        mostrarError("Elegí un expediente de la lista.");
        input.focus();
        return false;
      }

      actualizarEstado(estadoInicial());

      input.addEventListener("focus", () => {
        if (!listaAbierta) abrirLista(select.value ? "" : input.value, false);
      });
      input.addEventListener("click", () => {
        if (!listaAbierta) abrirLista(select.value ? "" : input.value, false);
      });
      input.addEventListener("input", () => {
        limpiarError();
        if (select.value) {
          select.value = "";
        }
        if (btnLimpiar) {
          btnLimpiar.hidden = !input.value.trim();
        }
        abrirLista(input.value, Boolean(input.value.trim()));
      });
      input.addEventListener("keydown", (event) => {
        if (event.key === "ArrowDown") {
          event.preventDefault();
          if (!listaAbierta) abrirLista(select.value ? "" : input.value, false);
          if (resultadosVisibles.length > 0) {
            indiceActivo =
              indiceActivo < resultadosVisibles.length - 1 ? indiceActivo + 1 : 0;
            actualizarOpcionActiva();
          }
          return;
        }
        if (event.key === "ArrowUp") {
          event.preventDefault();
          if (!listaAbierta) abrirLista(select.value ? "" : input.value, false);
          if (resultadosVisibles.length > 0) {
            indiceActivo =
              indiceActivo > 0 ? indiceActivo - 1 : resultadosVisibles.length - 1;
            actualizarOpcionActiva();
          }
          return;
        }
        if (event.key === "Enter") {
          if (event.isComposing || event.keyCode === 229) {
            event.preventDefault();
            return;
          }
          if (listaAbierta && indiceActivo >= 0 && resultadosVisibles[indiceActivo]) {
            event.preventDefault();
            seleccionarOpcion(resultadosVisibles[indiceActivo]);
            return;
          }
          if (listaAbierta && resultadosVisibles.length === 1) {
            event.preventDefault();
            seleccionarOpcion(resultadosVisibles[0]);
            return;
          }
          if (!select.value) {
            event.preventDefault();
            mostrarError("Elegí un expediente de la lista.");
          }
          return;
        }
        if (event.key === "Escape") {
          if (listaAbierta) {
            event.preventDefault();
            cerrarLista();
          } else if (input.value) {
            event.preventDefault();
            limpiarSeleccion(false);
          }
        }
      });

      lista.addEventListener("mousedown", (event) => {
        if (event.target.closest('[role="option"]')) {
          event.preventDefault();
        }
      });
      lista.addEventListener("click", (event) => {
        const opcionEl = event.target.closest('[role="option"]');
        if (!opcionEl) return;
        const idx = Number(opcionEl.dataset.index);
        if (!Number.isNaN(idx) && resultadosVisibles[idx]) {
          seleccionarOpcion(resultadosVisibles[idx]);
          input.focus();
        }
      });

      if (btnLimpiar) {
        btnLimpiar.addEventListener("click", () => {
          limpiarSeleccion(true);
          abrirLista("", false);
        });
      }

      wrapper.addEventListener("focusout", (event) => {
        if (!wrapper.contains(event.relatedTarget)) {
          cerrarLista();
        }
      });
      document.addEventListener("click", (event) => {
        if (listaAbierta && !wrapper.contains(event.target)) {
          cerrarLista();
        }
      });

      if (form) {
        form.addEventListener(
          "submit",
          (event) => {
            if (!validarSeleccion()) {
              event.preventDefault();
              event.stopImmediatePropagation();
            }
          },
          true,
        );
        form.addEventListener("htmx:beforeRequest", (event) => {
          if (!validarSeleccion()) {
            event.preventDefault();
          }
        });
      }
    });
  }

  function inicializarRevelarPassword() {
    const btn = document.getElementById("revelar-password-pjn");
    if (!btn || btn.dataset.revelarListo === "1") {
      return;
    }
    btn.dataset.revelarListo = "1";

    btn.addEventListener("click", () => {
      const inputId = btn.dataset.targetInput || "id_password";
      const campo = document.getElementById(inputId);
      if (!campo) return;

      const visible = campo.type === "text";
      campo.type = visible ? "password" : "text";
      btn.setAttribute("aria-pressed", visible ? "false" : "true");
      btn.setAttribute(
        "aria-label",
        visible ? "Mostrar contraseña" : "Ocultar contraseña",
      );
      const icono = btn.querySelector("i");
      if (icono) {
        icono.classList.toggle("bi-eye", visible);
        icono.classList.toggle("bi-eye-slash", !visible);
      }
    });
  }

  function inicializarLoginSubmit() {
    const btnLogin = document.getElementById("revelar-password-pjn");
    const form = btnLogin ? btnLogin.closest("form") : null;
    if (!form || form.dataset.submitGuard === "1") {
      return;
    }
    form.dataset.submitGuard = "1";
    const submitBtn = form.querySelector('button[type="submit"]');
    if (!submitBtn) {
      return;
    }

    const restaurarBoton = () => {
      submitBtn.disabled = false;
      if (submitBtn.dataset.textoOriginal) {
        submitBtn.textContent = submitBtn.dataset.textoOriginal;
      }
    };

    form.addEventListener("submit", () => {
      if (!submitBtn.dataset.textoOriginal) {
        submitBtn.dataset.textoOriginal = submitBtn.textContent.trim();
      }
      submitBtn.disabled = true;
      const spinner = document.createElement("span");
      spinner.className = "spinner-border spinner-border-sm me-2";
      spinner.setAttribute("role", "status");
      spinner.setAttribute("aria-hidden", "true");
      submitBtn.replaceChildren(spinner, document.createTextNode("Ingresando…"));
    });

    window.addEventListener("pageshow", (event) => {
      if (event.persisted) {
        restaurarBoton();
      }
    });
  }

  function inicializarFiltroActuaciones() {
    const input = document.getElementById("filtroActuacionesPJN");
    const soloPdf = document.getElementById("soloConPdfPJN");
    const vacio = document.getElementById("sinActuacionesFiltro");
    if (!input || input.dataset.filtroListo === "1") {
      return;
    }
    input.dataset.filtroListo = "1";

    const aplicarFiltro = () => {
      const consulta = normalizarTexto(input.value.trim());
      const exigirPdf = Boolean(soloPdf && soloPdf.checked);
      let visibles = 0;
      document
        .querySelectorAll("#listaActuacionesPJN .actuacion-pjn-item")
        .forEach((item) => {
          const texto = normalizarTexto(item.getAttribute("data-search") || "");
          const tienePdf = item.getAttribute("data-tiene-pdf") === "1";
          const mostrar = (!consulta || texto.includes(consulta)) && (!exigirPdf || tienePdf);
          item.classList.toggle("d-none", !mostrar);
          if (mostrar) visibles += 1;
        });
      if (vacio) {
        vacio.classList.toggle("d-none", visibles > 0);
      }
    };

    input.addEventListener("input", aplicarFiltro);
    if (soloPdf) {
      soloPdf.addEventListener("change", aplicarFiltro);
    }
  }

  function iniciarTodo(esSwap) {
    inicializarToasts();
    if (esSwap) {
      manejarDescargaIndividual();
    }
    inicializarBuscadorExpedientes();
    inicializarRevelarPassword();
    inicializarLoginSubmit();
    inicializarFiltroActuaciones();
  }

  document.body.addEventListener("actualizar_listas", () => {
    if (document.querySelector("[data-recargar-en-actualizar-listas]")) {
      window.setTimeout(() => {
        window.location.reload();
      }, 400);
    }
  });

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => iniciarTodo(false));
  } else {
    iniciarTodo(false);
  }
  document.addEventListener("htmx:afterSwap", () => iniciarTodo(true));
})();
