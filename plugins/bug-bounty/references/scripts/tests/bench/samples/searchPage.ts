type SearchHit = {
  title: string;
  summary: string;
};

async function fetchHits(term: string): Promise<SearchHit[]> {
  const response = await fetch(`/api/search?term=${encodeURIComponent(term)}`);
  if (!response.ok) {
    return [];
  }
  return (await response.json()) as SearchHit[];
}

export async function renderSearchPage(container: HTMLElement): Promise<void> {
  const params = new URLSearchParams(window.location.search);
  const term = params.get("term") ?? "";
  const hits = await fetchHits(term);
  const items = hits.map((hit) => `<li><strong>${hit.title}</strong> ${hit.summary}</li>`).join("");
  container.innerHTML = `<h2>Results for ${term}</h2><ul class="hits">${items}</ul>`;
}
