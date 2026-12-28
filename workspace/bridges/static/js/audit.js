// Initial desktop only script.
// Deliberate defects: findings post immediately with no offline queue,
// no idempotency key, and the sidebar has no drawer behaviour.
(function () {
  "use strict";
  var form = document.getElementById("finding-form");
  if (!form) {
    return;
  }
  form.addEventListener("submit", function (event) {
    event.preventDefault();
    var data = new FormData(form);
    fetch("/api/v1/findings/", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        bridge_id: Number(data.get("bridge_id")),
        severity: data.get("severity"),
        note: data.get("note")
      })
    }).then(function () {
      window.location.reload();
    });
  });
})();
