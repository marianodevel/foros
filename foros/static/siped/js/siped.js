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

  function iniciarTodo() {
    inicializarToasts();
    manejarDescargaUnico();
    inicializarCascadaDependencias();
    inicializarCsvIndividual();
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
