/* Comportamientos de la interfaz de escritorio de SIPED. */
(function () {
  "use strict";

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

      toastEl.addEventListener("focusin", () => {
        window.clearTimeout(temporizador);
      });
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

  function manejarDescargaUnico() {
    const nodo = document.getElementById("estado_fase_unico");
    if (!nodo || !nodo.dataset.descargaBase) {
      return;
    }
    const flagKey = "siped_dl_fase_unico";
    if (window[flagKey]) {
      return;
    }
    window[flagKey] = true;

    const selectId = nodo.dataset.descargaSelect || "id_expediente_seleccionado";
    const select = document.getElementById(selectId);
    if (select && select.value) {
      const url = nodo.dataset.descargaBase.replace(
        "DUMMY_EXP",
        encodeURIComponent(select.value)
      );
      window.location.href = url;
    }

    window.setTimeout(() => {
      window[flagKey] = false;
    }, 5000);
  }

  function inicializarCascadaDependencias() {
    const depDataEl = document.getElementById("dependencias-data");
    const locSel = document.getElementById("id_localidad");
    const depSel = document.getElementById("id_dependencia");
    if (!depDataEl || !locSel || !depSel || depSel.dataset.cascadaLista === "1") {
      return;
    }
    depSel.dataset.cascadaLista = "1";

    let dependencias = {};
    try {
      dependencias = JSON.parse(depDataEl.dataset.dependencias || "{}");
    } catch (_error) {
      dependencias = {};
    }

    function populateDeps(locId) {
      const opciones = [];
      const opcionDefault = document.createElement("option");
      opcionDefault.value = "";
      opcionDefault.textContent = "Todas las dependencias";
      opciones.push(opcionDefault);

      const deps = dependencias[String(locId)] || {};
      Object.entries(deps).forEach(([id, nombre]) => {
        const opt = document.createElement("option");
        opt.value = id;
        opt.textContent = nombre;
        opciones.push(opt);
      });
      depSel.replaceChildren(...opciones);
    }

    locSel.addEventListener("change", () => {
      populateDeps(locSel.value);
    });

    if (locSel.value) {
      populateDeps(locSel.value);
    }
  }

  function inicializarCsvIndividual() {
    const btn = document.getElementById("btn-exportar-csv-individual");
    const select = document.getElementById("select_csv_individual");
    const feedback = document.getElementById("error-csv-individual");
    if (!btn || !select || btn.dataset.csvListo === "1") {
      return;
    }
    btn.dataset.csvListo = "1";

    select.addEventListener("change", () => {
      if (feedback) {
        feedback.textContent = "";
        feedback.hidden = true;
      }
      select.removeAttribute("aria-invalid");
    });

    btn.addEventListener("click", () => {
      const exp = select.value;
      if (!exp) {
        if (feedback) {
          feedback.textContent = "Seleccione un expediente de la lista.";
          feedback.hidden = false;
        }
        select.setAttribute("aria-invalid", "true");
        select.focus();
        return;
      }
      const baseUrl = btn.dataset.exportUrl;
      if (baseUrl) {
        window.location.href = `${baseUrl}?exp=${encodeURIComponent(exp)}`;
      }
    });
  }

  function inicializarRevelarPassword() {
    const btn = document.getElementById("revelar-password-desktop");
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
        visible ? "Mostrar contraseña" : "Ocultar contraseña"
      );
      const icono = btn.querySelector("i");
      if (icono) {
        icono.classList.toggle("bi-eye", visible);
        icono.classList.toggle("bi-eye-slash", !visible);
      }
    });
  }

  function inicializarConfirmaciones() {
    const dialog = document.getElementById("siped-confirm-dialog");
    const mensajeEl = document.getElementById("siped-confirm-mensaje");
    let formPendiente = null;

    if (dialog && dialog.dataset.confirmListo !== "1") {
      dialog.dataset.confirmListo = "1";
      dialog.addEventListener("close", () => {
        const resultado = dialog.returnValue;
        dialog.returnValue = "";
        const form = formPendiente;
        formPendiente = null;
        if (resultado === "confirmar" && form) {
          form.dataset.confirmado = "1";
          form.submit();
        }
      });
    }

    document.querySelectorAll("form[data-confirmar]").forEach((form) => {
      if (form.dataset.confirmHandler === "1") return;
      form.dataset.confirmHandler = "1";

      form.addEventListener("submit", (event) => {
        if (form.dataset.confirmado === "1") {
          delete form.dataset.confirmado;
          return;
        }
        event.preventDefault();
        const texto = form.dataset.confirmar || "¿Confirmar esta acción?";
        if (dialog && typeof dialog.showModal === "function" && mensajeEl) {
          formPendiente = form;
          mensajeEl.textContent = texto;
          dialog.returnValue = "";
          dialog.showModal();
          const cancelar = dialog.querySelector('button[value="cancelar"]');
          if (cancelar) cancelar.focus();
        } else if (window.confirm(texto)) {
          form.dataset.confirmado = "1";
          form.submit();
        }
      });
    });
  }

  function normalizarTextoBusqueda(texto) {
    return (texto || "")
      .toString()
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase();
  }

  function inicializarBuscadorExpedienteIndividual() {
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
      const btnLimpiar = wrapper.querySelector("#limpiar-expediente-pdf");
      const estado = wrapper.querySelector("#estado-busqueda-pdf");
      const errorEl = wrapper.querySelector("#error-expediente-pdf");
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
          const etiqueta = opt.textContent.trim();
          return {
            value: opt.value,
            numero,
            caratula,
            dependencia,
            fecha,
            etiqueta,
            textoBusqueda: normalizarTextoBusqueda(
              `${numero} ${caratula} ${dependencia} ${etiqueta}`
            ),
          };
        });

      // Mejora progresiva: ocultar el <select> nativo sin deshabilitarlo
      // para conservar el envío del campo en HTMX y la descarga automática.
      select.required = false;
      fallback.hidden = true;
      if (fallbackSubmit) {
        fallbackSubmit.disabled = true;
      }
      comboboxUi.hidden = false;

      let resultadosVisibles = [];
      let indiceActivo = -1;
      let listaAbierta = false;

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
          return "No hay expedientes privados sincronizados.";
        }
        return `${opciones.length} ${
          opciones.length === 1
            ? "expediente privado disponible"
            : "expedientes privados disponibles"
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
        const nodos = lista.querySelectorAll('[role="option"]');
        nodos.forEach((nodo, idx) => {
          const activo = idx === indiceActivo;
          nodo.classList.toggle("active", activo);
          nodo.setAttribute(
            "aria-selected",
            activo || nodo.dataset.value === select.value ? "true" : "false"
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

      function filtrarOpciones(consulta) {
        const tokens = normalizarTextoBusqueda(consulta)
          .trim()
          .split(/\s+/)
          .filter(Boolean);
        if (tokens.length === 0) {
          return opciones;
        }
        return opciones.filter((item) =>
          tokens.every((token) => item.textoBusqueda.includes(token))
        );
      }

      function abrirLista(consulta, activarPrimero) {
        if (input.disabled) {
          return;
        }
        const consultaLimpia = (consulta || "").trim();
        const coincidencias = filtrarOpciones(consultaLimpia);
        resultadosVisibles = coincidencias.slice(0, MAX_RESULTADOS);
        lista.replaceChildren();

        if (resultadosVisibles.length === 0) {
          const vacio = document.createElement("li");
          vacio.className = "list-group-item small text-body-secondary";
          vacio.setAttribute("role", "presentation");
          vacio.textContent = consultaLimpia
            ? `Sin coincidencias para «${consultaLimpia}».`
            : "No hay expedientes privados disponibles.";
          lista.appendChild(vacio);
          indiceActivo = -1;
          actualizarEstado("Sin coincidencias");
        } else {
          resultadosVisibles.forEach((item, idx) => {
            const li = document.createElement("li");
            li.id = `opcion-expediente-pdf-${idx}`;
            li.className =
              "list-group-item list-group-item-action siped-combobox-opcion";
            li.setAttribute("role", "option");
            li.dataset.value = item.value;
            li.dataset.index = String(idx);
            li.setAttribute(
              "aria-selected",
              item.value === select.value ? "true" : "false"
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

          if (consultaLimpia) {
            if (coincidencias.length > MAX_RESULTADOS) {
              actualizarEstado(
                `Mostrando ${MAX_RESULTADOS} de ${coincidencias.length} coincidencias — escribí más texto para refinar`
              );
            } else {
              actualizarEstado(
                `${coincidencias.length} ${
                  coincidencias.length === 1 ? "coincidencia" : "coincidencias"
                } de ${opciones.length}`
              );
            }
          } else if (coincidencias.length > MAX_RESULTADOS) {
            actualizarEstado(
              `Mostrando los ${MAX_RESULTADOS} más recientes de ${opciones.length} expedientes — escribí para buscar`
            );
          } else {
            actualizarEstado(estadoInicial());
          }
        }

        listaAbierta = true;
        lista.hidden = false;
        input.setAttribute("aria-expanded", "true");
        actualizarOpcionActiva();
      }

      function seleccionarOpcion(item) {
        select.value = item.value;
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
        mostrarError("Seleccione un expediente privado de la lista.");
        input.focus();
        return false;
      }

      // Restaurar selección inicial si el navegador preservó el <select>.
      if (select.value) {
        const inicial = opciones.find((item) => item.value === select.value);
        if (inicial) {
          input.value = inicial.etiqueta;
          if (btnLimpiar) {
            btnLimpiar.hidden = false;
          }
          actualizarEstado(`Seleccionado: ${inicial.numero}`);
        } else {
          actualizarEstado(estadoInicial());
        }
      } else {
        actualizarEstado(estadoInicial());
      }

      input.addEventListener("focus", () => {
        if (!listaAbierta) {
          abrirLista(select.value ? "" : input.value, false);
        }
      });

      input.addEventListener("click", () => {
        if (!listaAbierta) {
          abrirLista(select.value ? "" : input.value, false);
        }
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
          if (!listaAbierta) {
            abrirLista(select.value ? "" : input.value, false);
          }
          if (resultadosVisibles.length > 0) {
            indiceActivo =
              indiceActivo < resultadosVisibles.length - 1
                ? indiceActivo + 1
                : 0;
            actualizarOpcionActiva();
          }
          return;
        }

        if (event.key === "ArrowUp") {
          event.preventDefault();
          if (!listaAbierta) {
            abrirLista(select.value ? "" : input.value, false);
          }
          if (resultadosVisibles.length > 0) {
            indiceActivo =
              indiceActivo > 0
                ? indiceActivo - 1
                : resultadosVisibles.length - 1;
            actualizarOpcionActiva();
          }
          return;
        }

        if (event.key === "Enter") {
          // Evitar confirmación prematura durante composición IME (incluido Safari).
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
            mostrarError("Seleccione un expediente privado de la lista.");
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
        if (!opcionEl) {
          return;
        }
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
          true
        );

        form.addEventListener("htmx:beforeRequest", (event) => {
          if (!validarSeleccion()) {
            event.preventDefault();
          }
        });
      }
    });
  }

  function iniciarTodo() {
    inicializarToasts();
    manejarDescargaUnico();
    inicializarCascadaDependencias();
    inicializarCsvIndividual();
    inicializarBuscadorExpedienteIndividual();
    inicializarRevelarPassword();
    inicializarConfirmaciones();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", iniciarTodo);
  } else {
    iniciarTodo();
  }
  document.addEventListener("htmx:afterSwap", iniciarTodo);
})();
