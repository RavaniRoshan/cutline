/** Catalogue filter runtime. Native controls, no network, no hidden scoring. */

const form = document.querySelector<HTMLFormElement>("#catalog-filters");
const cards = Array.from(document.querySelectorAll<HTMLElement>("[data-catalog-card]"));
const count = document.querySelector<HTMLElement>("#catalog-count");
const empty = document.querySelector<HTMLElement>("#catalog-empty");
const search = document.querySelector<HTMLInputElement>("#catalog-search");

const selected = (name: string): string => {
  const field = form?.elements.namedItem(name);
  return field instanceof HTMLSelectElement ? field.value : "";
};

const includes = (value: string | undefined, choice: string): boolean =>
  !choice || (value ?? "").split("|").includes(choice);

const apply = (): void => {
  const query = (search?.value ?? "").trim().toLowerCase();
  let visible = 0;
  for (const card of cards) {
    const matches =
      (!query || (card.dataset.search ?? "").includes(query)) &&
      includes(card.dataset.section, selected("section")) &&
      includes(card.dataset.purpose, selected("purpose")) &&
      includes(card.dataset.feeling, selected("feeling")) &&
      includes(card.dataset.source, selected("source"));
    card.hidden = !matches;
    if (matches) visible += 1;
  }
  if (count) count.textContent = `${visible} of ${cards.length} records`;
  if (empty) empty.hidden = visible !== 0;
};

form?.addEventListener("input", apply);
form?.addEventListener("change", apply);
form?.addEventListener("submit", (event) => {
  event.preventDefault();
  apply();
});
document.querySelector("#catalog-reset")?.addEventListener("click", () => {
  form?.reset();
  if (search) search.value = "";
  apply();
});
apply();
document.documentElement.dataset.enhanced = "true";
