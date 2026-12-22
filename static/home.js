(() => {
  const form = document.querySelector(".test-card form");
  const scenarioControl = document.querySelector("#scenario-control");
  const scenarioSelect = document.querySelector("#scenario");
  const scenarioDescription = document.querySelector("#scenario-description");
  if (!form || !scenarioControl || !scenarioSelect || !scenarioDescription) return;

  const modeInputs = form.querySelectorAll('input[name="mode"]');
  function updateMode() {
    const simulationSelected = form.querySelector(
      'input[name="mode"]:checked',
    )?.value === "simulation";
    scenarioControl.hidden = !simulationSelected;
  }

  function updateScenarioDescription() {
    scenarioDescription.textContent =
      scenarioSelect.selectedOptions[0]?.dataset.description || "";
  }

  modeInputs.forEach((input) => input.addEventListener("change", updateMode));
  scenarioSelect.addEventListener("change", updateScenarioDescription);
  updateMode();
  updateScenarioDescription();
})();
