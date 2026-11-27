/* Project specific Javascript goes here. */
(function () {
  "use strict";

  function obtenerCsrfToken() {
    const cookieToken = document.cookie
      .split("; ")
      .find((row) => row.startsWith("csrftoken="))
      ?.split("=")[1];
    if (cookieToken) {
      return decodeURIComponent(cookieToken);
    }
    const input = document.querySelector('input[name="csrfmiddlewaretoken"]');
    return input ? input.value : "";
  }

  document.addEventListener("htmx:configRequest", (event) => {
    const csrfToken = obtenerCsrfToken();
    if (csrfToken) {
      event.detail.headers["X-CSRFToken"] = csrfToken;
    }
  });
})();
