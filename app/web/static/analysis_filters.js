// Analysis-specific controls loaded after the legacy dashboard script.
// The original script binds the button before this file is loaded, so we
// wrap the requests and preserve the existing rendering logic.
(function () {
  const originalRunAnalysis = window.runAnalysis;
  const button = document.querySelector("#run-analysis");
  if (!originalRunAnalysis || !button) return;

  button.onclick = () => {
    const competition = document.querySelector("#analysis-competition")?.value;
    if (!competition) return originalRunAnalysis();

    const originalFetch = window.fetch;
    window.fetch = (input, options) => {
      const rawUrl = typeof input === "string" ? input : input?.url;
      if (rawUrl && (
        rawUrl.includes("/analysis?") ||
        rawUrl.includes("/summary?") ||
        rawUrl.includes("/players/")
      )) {
        const url = new URL(rawUrl, window.location.href);
        url.searchParams.set("competition", competition);
        input = url.toString();
      }
      return originalFetch.call(window, input, options);
    };
    return Promise.resolve(originalRunAnalysis()).finally(() => {
      window.fetch = originalFetch;
    });
  };
})();

document.querySelectorAll(".full-league-start").forEach((button) => {
  button.onclick = () => window.startJob("full-league");
});
