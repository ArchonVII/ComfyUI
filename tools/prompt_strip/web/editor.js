const form = document.querySelector("#editor");
const source = document.querySelector("#source");
const result = document.querySelector("#result");
const strip = document.querySelector("#strip-details");
const copy = document.querySelector("#copy");
const status = document.querySelector("#status");

function announce(message, error = false) {
  status.textContent = message;
  status.toggleAttribute("data-error", error);
}

function resetResult() {
  result.value = "";
  copy.disabled = true;
  strip.disabled = !source.value.trim();
  announce("");
}

source.addEventListener("input", resetResult);
resetResult();

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (strip.disabled) return;

  resetResult();
  strip.disabled = true;
  source.readOnly = true;
  announce("Removing character details…");
  try {
    const response = await fetch("/strip", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prompt: source.value }),
    });
    const data = await response.json();
    if (response.ok) {
      result.value = data.prompt;
      copy.disabled = false;
      announce("Updated prompt ready.");
    } else {
      announce(data.error, true);
    }
  } catch {
    announce("Could not reach the prompt editor. Reopen it and try again.", true);
  } finally {
    strip.disabled = false;
    source.readOnly = false;
  }
});

copy.addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(result.value);
    announce("Copied.");
  } catch {
    result.select();
    announce("Press Ctrl+C to copy the selected text.");
  }
});
