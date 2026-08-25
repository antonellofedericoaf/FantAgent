async function cancelAllImportJobs() {
  if (!confirm(
    "Fermare tutte le importazioni attive? " +
    "I dati già salvati rimarranno nel database."
  )) return;
  try {
    const result = await api(
      "/api/jobs/cancel-all",
      {method: "POST"}
    );
    state.activeJob = null;
    toast(
      result.process_groups
        ? `Arresto richiesto per ${result.process_groups} processi`
        : "Nessuna importazione attiva"
    );
    setTimeout(
      () => Promise.all([loadJobs(), loadOverview()]),
      1200
    );
  } catch (error) {
    toast(error.message);
  }
}

document.querySelector("#stop-all-jobs").onclick =
  cancelAllImportJobs;
