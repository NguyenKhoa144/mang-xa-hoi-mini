"use strict";
const $ = selector => document.querySelector(selector);
const paths = {
  home: "M3 10 12 3 21 10V21H15V14H9V21H3Z",
  user: "M16 7a4 4 0 1 1-8 0a4 4 0 1 1 8 0M4 21v-1a8 6 0 0 1 16 0v1",
  people: "M13 7a4 4 0 1 1-8 0a4 4 0 1 1 8 0M2 20v-1a7 5 0 0 1 14 0v1M16 3a4 4 0 0 1 0 8M18 14q4 1 4 6",
  db: "M3 6a9 3.6 0 0 0 18 0a9 3.6 0 0 0-18 0M3 6V18a9 3.6 0 0 0 18 0V6M3 12a9 3.6 0 0 0 18 0",
  save: "M5 21V5Q5 3 7 3H17Q19 3 19 5V21L12 16Z",
  external: "M14 3H21V10M21 3 10 14M9 5H5Q3 5 3 7V19Q3 21 5 21H17Q19 21 19 19V15",
  next: "M4 12H20M13 5 20 12 13 19",
  refresh: "M20 10A8 8 0 1 0 19 16M20 4V10H14",
  chat: "M4 17a9 9 0 1 1 4 3L3 21Z",
  code: "M7 7 2 12 7 17M17 7 22 12 17 17M14 4 10 20",
  down: "M6 9 12 15 18 9", up: "M6 15 12 9 18 15",
};
function el(tag, cls, text) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined) node.textContent = text;
  return node;
}
function icon(name, size = 18) {
  const box = el("span");
  box.innerHTML = `<svg aria-hidden="true" viewBox="0 0 24 24" width="${size}" height="${size}"
    stroke="currentColor" fill="none" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
    <path d="${paths[name]}"/></svg>`;
  return box;
}
document.querySelectorAll("[data-icon]").forEach(node =>
  node.replaceWith(icon(node.dataset.icon, node.dataset.icon === "people" ? 23 : 18)));

function button(cls, text, action, glyph) {
  const b = el("button", cls, text);
  b.type = "button";
  b.onclick = action;
  if (glyph) b.prepend(icon(glyph));
  return b;
}

// Các hình đại diện chỉ phân biệt ID, không cần tải ảnh bên ngoài.
function avatar(id, size = 46) {
  const themes = [
    ["#ffe4bf","#ec9141","#fff3d0","cat"], ["#c7ede5","#379e8e","#feffe9","bear"],
    ["#cfe6fd","#45688a","#fffdf0","penguin"], ["#f5dce4","#fff9f0","#ffb5af","rabbit"],
    ["#eee1fb","#a882cb","#ffe8d1","cat"], ["#fae9a9","#a77050","#ffebcb","bear"],
    ["#d9efe5","#2a4a52","#fffdf1","panda"], ["#ffdccc","#df7158","#fff6e7","cat"]
  ];
  const [bg, fur, nose, type] = themes[id % themes.length];
  const head = {
    cat: '<path d="M10 30L10 10L22 18H34L46 10V31Z"/><path fill="#fff" opacity=".55" d="M14 21V16L20 20M42 21V16L36 20"/>',
    bear: '<circle cx="15" cy="18" r="8"/><circle cx="41" cy="18" r="8"/>',
    panda: '<circle cx="15" cy="18" r="8"/><circle cx="41" cy="18" r="8"/>',
    penguin: '<ellipse cx="28" cy="34" rx="19" ry="23"/>',
    rabbit: '<ellipse cx="19" cy="16" rx="6" ry="14"/><ellipse cx="37" cy="16" rx="6" ry="14"/><path d="M19 8V19M37 8V19" stroke="#eca1a1" stroke-width="4" stroke-linecap="round"/>'
  };
  const face = type === 'panda' || type === 'penguin' ? nose : fur;
  const box = el("span", "avatar");
  box.innerHTML = `<svg aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 56 56">
    <rect width="56" height="56" fill="${bg}"/>
    <g fill="${fur}">${head[type]}<ellipse cx="28" cy="56" rx="20" ry="16"/></g>
    <ellipse cx="28" cy="33" rx="${type==='penguin'?15:19}" ry="16" fill="${face}"/>
    ${type==='panda'?'<g fill="#46606a"><circle cx="20" cy="31" r="5"/><circle cx="36" cy="31" r="5"/></g>':''}
    <ellipse cx="28" cy="38" rx="8" ry="6" fill="${type==='rabbit'?'white':nose}"/>
    <g fill="#172f36"><circle cx="20" cy="31" r="2.1"/><circle cx="36" cy="31" r="2.1"/></g>
    <path d="M25 35H31Q28 41 25 35" fill="${type==='penguin'?'#ff9e27':'#263535'}"/>
    <path d="M25 40Q28 42 31 40" fill="none" stroke="#643c36" stroke-linecap="round"/>
    <g fill="#f08780" opacity=".65"><ellipse cx="15" cy="36" rx="3.3" ry="1.8"/><ellipse cx="41" cy="36" rx="3.3" ry="1.8"/></g>
    </svg>`;
  return box;
}

const stream = $("#stream"), people = $("#people"), more = $("#more");
const user = id => "user" + String(id).padStart(6, "0");
const when = value => new Date(value).toLocaleString("vi-VN", {
  day:"2-digit",month:"2-digit",year:"numeric",hour:"2-digit",minute:"2-digit",timeZone:"Asia/Ho_Chi_Minh"
});
const state = {uid:1, mode:"feed", feed:null, friends:null, expanded:false, calls:[], seq:0};
let saved = [], noticeTimer;

function notify(msg) {
  $("#notice").textContent = msg;
  $("#notice").hidden = false;
  clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => $("#notice").hidden = true, 2200);
}

function readSaved() {
  try {
    const data = JSON.parse(localStorage.getItem("nhipcau-" + state.uid));
    return Array.isArray(data) ? data.filter(item => Number.isSafeInteger(item?.postId)) : [];
  } catch { return []; }
}

function bookmark(post, b) {
  const active = saved.some(x => x.postId === post.postId);
  const next = active ? saved.filter(x => x.postId !== post.postId) : [post, ...saved];
  try {
    localStorage.setItem("nhipcau-" + state.uid, JSON.stringify(next));
  } catch { return notify("Trình duyệt không thể lưu bài viết."); }
  saved = next;
  markButton(post, b);
  if (state.mode === "saved") render();
  notify(active ? "Đã bỏ lưu bài viết" : "Đã lưu trên trình duyệt này");
}

function markButton(post, b) {
  const active = saved.some(x => x.postId === post.postId);
  b.setAttribute("aria-pressed", String(active));
  b.title = active ? "Bỏ lưu bài viết" : "Lưu bài viết";
  b.setAttribute("aria-label", b.title);
}

async function request(path, seq) {
  const start = performance.now();
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 25000);
  const call = {path, status:"Đang tải"};
  try {
    const res = await fetch(path, {signal:controller.signal, cache:"no-store"});
    call.status = "HTTP " + res.status;
    call.data = await res.json();
    if (!res.ok) {
      const detail = call.data.detail;
      return {error:typeof detail === "string" ? detail : "Không thể tải dữ liệu. " + call.status};
    }
    if (!Array.isArray(call.data.items)) return {error:"Dữ liệu trả về không đúng định dạng."};
    return call.data;
  } catch {
    call.status = controller.signal.aborted ? "Quá thời gian chờ" : "Không đọc được phản hồi";
    return {error:call.status + ". Hãy kiểm tra máy chủ rồi thử lại."};
  } finally {
    clearTimeout(timeout);
    call.ms = Math.round(performance.now() - start);
    if (seq === state.seq) {
      state.calls.unshift(call);
      state.calls.length = Math.min(10,state.calls.length);
      if (state.mode === "query") render();
    }
  }
}

function message(data, empty) {
  return el("p", "empty " + (data?.error ? "error" : ""),
    !data ? "Đang tải…" : data.error || empty);
}

function identity(name, detail) {
  const div = el("div");
  div.append(el("div", "name", name), el("div", "meta", detail));
  return div;
}

function renderPeople() {
  const data = state.friends;
  people.replaceChildren();
  people.classList.toggle("expanded", state.expanded);
  more.hidden = !data?.items || data.items.length <= 5;
  if (!data?.items?.length) {
    people.append(message(data, "Chưa có gợi ý mới."));
    return;
  }
  for (const item of data.items.slice(0, state.expanded ? 20 : 5)) {
    const b = button("person", "", () => load(item.userId, true));
    b.title = "Xem bảng tin của " + item.username;
    b.setAttribute("aria-label", b.title + ", " + item.mutual + " bạn chung");
    const arrow = el("span", "circle");
    arrow.append(icon("next", 17));
    b.append(avatar(item.userId,44), identity(item.username, item.mutual + " bạn chung"), arrow);
    people.append(b);
  }
  more.textContent = state.expanded ? "Thu gọn" : "Xem thêm gợi ý";
  more.append(icon(state.expanded ? "up" : "down", 16));
  more.setAttribute("aria-expanded", String(state.expanded));
}
more.onclick = () => {state.expanded = !state.expanded; renderPeople();};

async function comments(post, box, b) {
  box.hidden = !box.hidden;
  b.setAttribute("aria-expanded", String(!box.hidden));
  if (box.hidden || box.dataset.done) return;
  box.replaceChildren(message(null));
  const data = await request("/posts/" + post.postId + "/comments?limit=20", state.seq);
  if (data.items) box.dataset.done = "1";
  box.replaceChildren();
  if (!data.items?.length) {
    box.append(message(data,"Chưa có bình luận."));
    return;
  }
  if (data.items.length === 20) box.append(el("p","meta","Hiển thị 20 bình luận đầu tiên"));
  data.items.forEach(row => {
    const div = el("div","comment");
    const text = identity(user(row.authorId), when(row.createdAt));
    text.append(el("p", "", row.content));
    div.append(avatar(row.authorId,34), text);
    box.append(div);
  });
}

function card(post) {
  const article = el("article", "panel post");
  const author = el("div","author");
  const save = button("book", "", () => bookmark(post,save), "save");
  markButton(post,save);
  author.append(avatar(post.authorId), identity(user(post.authorId),when(post.createdAt)),save);
  const actions = el("div","actions");
  const box = el("div");
  box.hidden = true;
  const toggle = button("", "Bình luận", () => comments(post,box,toggle), "chat");
  toggle.setAttribute("aria-expanded","false");
  const visit = button("view","Xem bảng tin", () => load(post.authorId,true));
  visit.title = "Xem bảng tin của " + user(post.authorId);
  visit.append(icon("next",16));
  actions.append(toggle,visit);
  article.append(author,el("p","message",post.content),actions,box);
  return article;
}

function queries() {
  stream.append(el("p","panel empty","Thời gian hiển thị bao gồm cả mạng và xử lý phản hồi. Chỉ lưu 10 yêu cầu gần nhất của lượt xem này."));
  for (const call of state.calls) {
    const panel = el("section","panel query");
    const line = el("div","infoLine");
    line.append(el("code","","GET " + call.path),el("span","meta",call.status + " · " + call.ms + " ms"));
    const info = call.path.startsWith("/feed") ?
      "Neo4j tìm bạn trực tiếp. MongoDB lấy bài theo authorId và sắp xếp từ mới đến cũ." :
      call.path.startsWith("/suggestions") ?
      "Neo4j đếm bạn chung ở bậc hai. MongoDB bổ sung username theo userId." :
      "MongoDB lọc bình luận bằng khóa phân mảnh postId.";
    panel.append(line,el("p","",info));
    if (call.data) {
      const detail = el("details");
      detail.append(el("summary","","Xem phản hồi JSON"), el("pre","",JSON.stringify(call.data,null,2)));
      panel.append(detail);
    }
    stream.append(panel);
  }
}

function render() {
  document.body.dataset.mode = state.mode;
  document.querySelectorAll("[data-tab]").forEach(b => {
    if (state.mode === b.dataset.tab) b.setAttribute("aria-current","page");
    else b.removeAttribute("aria-current");
  });
  $("#title").textContent = {feed:"Bảng tin bạn bè",saved:"Bài viết đã lưu",query:"Truy vấn gần đây"}[state.mode];
  $("#limit").hidden = state.mode !== "feed";
  $("#refresh").hidden = state.mode === "saved";
  stream.replaceChildren();
  if (state.mode === "query") return queries();
  const data = state.mode === "saved" ? {items:saved} : state.feed;
  if (data?.items?.length) stream.append(...data.items.map(card));
  else {
    const box = message(data, state.mode === "saved" ? "Bấm biểu tượng đánh dấu trên bài viết để lưu vào trình duyệt này." : "Bạn bè chưa có bài viết.");
    box.classList.add("panel");
    stream.append(box);
  }
}

async function load(id, goHome = false) {
  const seq = ++state.seq;
  if (id !== state.uid || seq === 1) {
    state.uid = id;
    saved = readSaved();
  }
  if (goHome) {
    state.mode = "feed";
    window.scrollTo(0,0);
  }
  $("#uid").value = id;
  state.calls = [];
  state.feed = state.friends = null;
  state.expanded = false;
  render();
  renderPeople();
  const [feed, friends] = await Promise.all([
    request("/feed/" + id + "?limit=" + $("#limit").value, seq),
    request("/suggestions/" + id + "?limit=20", seq)
  ]);
  if (seq !== state.seq) return;
  state.feed = feed;
  state.friends = friends;
  render();
  renderPeople();
}

$("#switcher").onsubmit = e => {
  e.preventDefault();
  load(Number($("#uid").value), true);
};
$("#refresh").onclick = $("#limit").onchange = () => load(state.uid);
document.querySelectorAll("[data-tab]").forEach(b => b.onclick = () => {
  state.mode = b.dataset.tab;
  render();
});
load(1);
