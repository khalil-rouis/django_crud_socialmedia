/* Minimal client for the Social Media API. No frameworks. */

const API = "/api";

/* ---------- Session ---------- */
const session = {
  get access() { return localStorage.getItem("access"); },
  get refresh() { return localStorage.getItem("refresh"); },
  get user() {
    try { return JSON.parse(localStorage.getItem("user")); } catch { return null; }
  },
  save({ user, tokens }) {
    localStorage.setItem("access", tokens.access);
    localStorage.setItem("refresh", tokens.refresh);
    localStorage.setItem("user", JSON.stringify(user));
  },
  clear() { ["access", "refresh", "user"].forEach((k) => localStorage.removeItem(k)); },
};

/** Returns false (and redirects to login) when there is no session, so pages can stop early. */
function requireAuth() {
  if (session.access) return true;
  location.replace("login.html");
  return false;
}
function redirectIfLoggedIn() {
  if (session.access) location.replace("index.html");
}
function logout() {
  session.clear();
  location.href = "login.html";
}

/* ---------- HTTP ---------- */
async function refreshAccess() {
  if (!session.refresh) return false;
  const res = await fetch(`${API}/auth/token/refresh/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh: session.refresh }),
  });
  if (!res.ok) return false;
  const data = await res.json();
  localStorage.setItem("access", data.access);
  return true;
}

/** fetch wrapper: adds the token, sends JSON or FormData, retries once after refreshing the token. */
async function api(path, { method = "GET", body, auth = true } = {}, retried = false) {
  const headers = {};
  if (auth && session.access) headers.Authorization = `Bearer ${session.access}`;
  let payload = body;
  if (body && !(body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }

  const res = await fetch(path.startsWith("http") ? path : API + path, { method, headers, body: payload });

  if (res.status === 401 && auth) {
    if (!retried && (await refreshAccess())) return api(path, { method, body, auth }, true);
    logout();
    throw new Error("Session expired");
  }

  const data = res.status === 204 ? null : await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(data, res.status);
  return data;
}

class ApiError extends Error {
  constructor(data, status) {
    super(formatErrors(data) || `Request failed (${status})`);
    this.status = status;
  }
}

function formatErrors(data) {
  if (!data) return "";
  if (typeof data === "string") return data;
  if (data.detail) return data.detail;
  return Object.entries(data)
    .map(([field, msgs]) => {
      const text = Array.isArray(msgs) ? msgs.join(" ") : String(msgs);
      return field === "non_field_errors" ? text : `${field.replace(/_/g, " ")}: ${text}`;
    })
    .join("\n");
}

/* ---------- DOM helpers ---------- */
/** el("div", {class: "x", onclick: fn}, child1, "text") — text is always escaped. */
function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else if (k === "html") node.innerHTML = v; // only used with our own static SVGs
    else node.setAttribute(k, v);
  }
  for (const c of children.flat()) {
    if (c == null || c === false) continue;
    node.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return node;
}

const fullName = (u) => `${u.first_name} ${u.last_name}`.trim();
const initials = (u) => ((u.first_name?.[0] || "") + (u.last_name?.[0] || "")).toUpperCase() || "?";

function avatar(user, small = false) {
  const cls = small ? "avatar sm" : "avatar";
  return user.profile_picture
    ? el("img", { class: cls, src: user.profile_picture, alt: "" })
    : el("div", { class: cls }, initials(user));
}

function timeAgo(iso) {
  const s = Math.floor((Date.now() - new Date(iso)) / 1000);
  if (s < 60) return "just now";
  const m = Math.floor(s / 60); if (m < 60) return `${m}m`;
  const h = Math.floor(m / 60); if (h < 24) return `${h}h`;
  const d = Math.floor(h / 24); if (d < 7) return `${d}d`;
  return new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
}

const ICONS = {
  heart: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M12 21s-7.5-4.6-9.5-9.2C1 8.2 3.4 4.5 7 4.5c2 0 3.4 1.1 5 3 1.6-1.9 3-3 5-3 3.6 0 6 3.7 4.5 7.3C19.5 16.4 12 21 12 21z"/></svg>',
  heartFilled: '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M12 21s-7.5-4.6-9.5-9.2C1 8.2 3.4 4.5 7 4.5c2 0 3.4 1.1 5 3 1.6-1.9 3-3 5-3 3.6 0 6 3.7 4.5 7.3C19.5 16.4 12 21 12 21z"/></svg>',
  comment: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M21 12a8 8 0 0 1-11.6 7.1L4 20.5l1.4-4.6A8 8 0 1 1 21 12z"/></svg>',
};

/* ---------- Header ---------- */
function renderHeader() {
  const slot = document.getElementById("header-user");
  const u = session.user;
  if (!slot || !u) return;
  slot.replaceChildren(
    avatar(u, true),
    el("span", {}, fullName(u)),
    el("button", { class: "btn-link", onclick: logout }, "Log out"),
  );
}

/* ---------- Post rendering ---------- */
function renderComment(c) {
  return el("div", { class: "comment" },
    avatar(c.author, true),
    el("div", { class: "comment-body" },
      el("div", { class: "comment-author" }, fullName(c.author),
        el("span", { class: "comment-date" }, timeAgo(c.created_at))),
      el("div", { class: "comment-text" }, c.content),
    ),
  );
}

/**
 * Renders a post card.
 * opts.previewComments: how many comments to show (null = all).
 */
function renderPost(post, { previewComments = 2 } = {}) {
  const card = el("article", { class: "card" });

  // Header
  card.append(
    el("div", { class: "post-head" },
      avatar(post.author),
      el("div", {},
        el("div", { class: "post-author" }, fullName(post.author)),
        el("a", { class: "post-date", href: `post.html?id=${post.id}`, style: "text-decoration:none" }, timeAgo(post.created_at)),
      ),
    ),
  );

  if (post.content) card.append(el("p", { class: "post-content" }, post.content));

  // Images
  if (post.images.length) {
    const n = post.images.length;
    const cls = n === 1 ? "n1" : n === 2 ? "n2" : n === 3 ? "n3" : n === 4 ? "n4" : "many";
    card.append(
      el("div", { class: `gallery ${cls}` },
        post.images.map((img) =>
          el("a", { href: img.image, target: "_blank", rel: "noopener" },
            el("img", { src: img.image, alt: "", loading: "lazy" }))),
      ),
    );
  }

  // Actions
  const likeBtn = el("button", { class: "action" + (post.is_liked ? " liked" : "") });
  const setLike = (liked, count) => {
    likeBtn.classList.toggle("liked", liked);
    likeBtn.innerHTML = (liked ? ICONS.heartFilled : ICONS.heart) + `<span>${count}</span>`;
    likeBtn.title = liked ? "Unlike" : "Like";
  };
  setLike(post.is_liked, post.likes_count);
  likeBtn.addEventListener("click", async () => {
    likeBtn.disabled = true;
    try {
      const r = await api(`/posts/${post.id}/like/`, { method: "POST" });
      setLike(r.liked, r.likes_count);
    } catch (e) { alert(e.message); }
    likeBtn.disabled = false;
  });

  const commentCount = el("span", {}, post.comments_count);
  const commentLink = el("a", { class: "action", href: `post.html?id=${post.id}`, html: ICONS.comment });
  commentLink.append(commentCount);

  card.append(el("div", { class: "actions" }, likeBtn, commentLink));

  // Comments
  const list = el("div", { class: "comments" });
  const comments = post.comments;
  const shown = previewComments == null ? comments : comments.slice(-previewComments);
  if (previewComments != null && comments.length > shown.length) {
    list.append(el("a", { class: "more", href: `post.html?id=${post.id}` },
      `View all ${comments.length} comments`));
  }
  shown.forEach((c) => list.append(renderComment(c)));
  card.append(list);

  // Comment form
  const input = el("input", { type: "text", placeholder: "Write a comment…", maxlength: "2000", required: true });
  const submit = el("button", { class: "btn", type: "submit" }, "Send");
  const form = el("form", { class: "comment-form" }, input, submit);
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const content = input.value.trim();
    if (!content) return;
    submit.disabled = true;
    try {
      const c = await api(`/posts/${post.id}/comments/`, { method: "POST", body: { content } });
      list.append(renderComment(c));
      commentCount.textContent = Number(commentCount.textContent) + 1;
      input.value = "";
    } catch (err) { alert(err.message); }
    submit.disabled = false;
  });
  card.append(form);

  return card;
}
