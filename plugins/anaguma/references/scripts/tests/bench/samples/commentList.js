export function renderComment(list, comment) {
  const item = document.createElement("li");
  item.className = "comment";
  item.innerHTML = '<p class="author"></p><p class="body"></p><time></time>';
  item.querySelector(".author").textContent = comment.author;
  item.querySelector(".body").textContent = comment.body;
  item.querySelector("time").textContent = new Date(comment.postedAt).toLocaleString();
  list.appendChild(item);
}

export async function loadComments(list, articleId) {
  const response = await fetch(`/api/articles/${encodeURIComponent(articleId)}/comments`);
  if (!response.ok) {
    return;
  }
  const comments = await response.json();
  list.textContent = "";
  for (const comment of comments) {
    renderComment(list, comment);
  }
}
