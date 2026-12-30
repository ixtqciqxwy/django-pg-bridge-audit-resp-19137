// Bridge inspection portal interactions for the desktop review flow.
(function () {
  "use strict";

  var form = document.getElementById("finding-form");
  var status = document.getElementById("form-status");

  function announce(message) {
    if (status) {
      status.textContent = message;
    }
  }

  function submitFinding(event) {
    event.preventDefault();
    var data = new FormData(form);
    announce("Recording finding...");
    fetch("/api/v1/findings/", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        bridge_id: Number(data.get("bridge_id")),
        severity: data.get("severity"),
        note: data.get("note")
      })
    }).then(function (response) {
      if (response.ok) {
        announce("Finding recorded.");
        window.location.reload();
      } else {
        announce("Finding could not be recorded. Check the values and retry.");
      }
    }).catch(function () {
      announce("Network error while recording the finding.");
    });
  }

  if (form) {
    form.addEventListener("submit", submitFinding);
  }

  var toggles = document.querySelectorAll(".severity-toggle");
  toggles.forEach(function (toggle) {
    toggle.addEventListener("click", function () {
      var row = toggle.closest("tr");
      var wasSelected = row.classList.contains("row-selected");
      document.querySelectorAll(".row-selected").forEach(function (selected) {
        selected.classList.remove("row-selected");
      });
      if (!wasSelected) {
        row.classList.add("row-selected");
        announce("Bridge " + toggle.getAttribute("data-bridge") + " selected for review.");
      }
    });
  });

  var printButton = document.getElementById("print-review");
  if (printButton) {
    printButton.addEventListener("click", function () {
      window.print();
    });
  }

  var districtInput = document.querySelector('input[name="district"]');
  if (districtInput && districtInput.value) {
    document.querySelectorAll(".sidebar a").forEach(function (link) {
      if (link.getAttribute("href") === "/?district=" + districtInput.value) {
        link.classList.add("district-active");
      }
    });
  }
})();
