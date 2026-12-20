"use strict";
const $ = selector => document.querySelector(selector);
const paths = {
  plus: "M12 4V20M4 12H20", close: "M5 5 19 19M19 5 5 19",
  edit: "m4 16 12-12a2.8 2.8 0 0 1 4 4L8 20l-5 1Z M14 6l4 4",
  add: "M13 7a4 4 0 1 1-8 0a4 4 0 1 1 8 0M2 20v-1a7 5 0 0 1 14 0v1M19 8v6M16 11h6",
  send: "M3 4l18 8-18 8 3-8-3-8Z M6 12h14",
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
const state = {uid:1, mode:"feed", profile:null, expanded:false, calls:[], seq:0};
const account = $("#account"), dialog = $("#edit"), editor = $("#editor");
const titles = {feed:"Bảng tin bạn bè", all:"Mọi bài viết", wall:"Trang cá nhân", network:"Kết nối", saved:"Bài viết đã lưu", query:"Truy vấn gần đây"};
const validId = id => Number.isSafeInteger(id) && id > 0;
const profilePath = () => "/users/" + state.uid;
let saved = [], noticeTimer;

function notify(msg) {
  $("#notice").textContent = msg;
  $("#notice").hidden = false;
  clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => $("#notice").hidden = true, 3200);
}

function readSaved() {
  try {
    const data = JSON.parse(localStorage.getItem("nhipcau-" + state.uid));
    if (!Array.isArray(data)) return [];
    return data.filter(p => validId(p?.authorId) && (validId(p.postId) ||
      (typeof p.postId === "string" && /^[a-zA-Z0-9_-]+$/.test(p.postId))));
  } catch { return []; }
}

function isSaved(post) {
  return saved.some(x => String(x.postId) === String(post.postId));
}

function bookmark(post, b) {
  const active = isSaved(post);
  const next = active ? saved.filter(x => String(x.postId) !== String(post.postId)) : [post, ...saved];
  try {
    localStorage.setItem("nhipcau-" + state.uid, JSON.stringify(next));
  } catch { return notify("Trình duyệt không thể lưu bài viết."); }
  saved = next;
  markButton(post, b);
  if (state.mode === "saved") renderSaved();
  notify(active ? "Đã bỏ lưu bài viết" : "Đã lưu trên trình duyệt này");
}

function markButton(post, b) {
  const active = isSaved(post);
  b.setAttribute("aria-pressed", String(active));
  b.title = active ? "Bỏ lưu bài viết" : "Lưu bài viết";
  b.setAttribute("aria-label", b.title);
}

async function request(path, method = "GET", body) {
  const seq = state.seq, start = performance.now();
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 25000);
  const call = {path, method};
  const options = {method, signal:controller.signal, cache:"no-store"};
  if (body) {
    options.headers = {"Content-Type":"application/json"};
    options.body = JSON.stringify(body);
  }
  try {
    const res = await fetch(path, options);
    call.status = "HTTP " + res.status;
    call.data = res.status === 204 ? null : await res.json();
    if (!res.ok) {
      const detail = call.data?.detail;
      return {error:typeof detail === "string" ? detail : "Kiểm tra thông tin vừa nhập. " + call.status};
    }
    return {data:call.data};
  } catch {
    call.status = controller.signal.aborted ? "Quá thời gian chờ" : "Không đọc được phản hồi";
    return {error:call.status + (method === "GET" ? ". Kiểm tra máy chủ." : ". Kiểm tra dữ liệu trước khi gửi lại.")};
  } finally {
    clearTimeout(timeout);
    call.ms = Math.round(performance.now() - start);
    if (seq === state.seq) {
      state.calls.unshift(call);
      state.calls.length = Math.min(15, state.calls.length);
      if (state.mode === "query") queries();
    }
  }
}

function info(text, error = false) {
  return el("p", "empty" + (error ? " error" : ""), text);
}

function identity(name, detail) {
  const div = el("div", "identity");
  div.append(el("div", "name", name), el("div", "meta", detail));
  return div;
}

function field(label, type, value = "") {
  const wrap = el("label", "field", label);
  const input = el(type === "textarea" ? "textarea" : "input");
  if (type !== "textarea") input.type = type;
  if (type === "number") {
    input.min = "1";
    input.max = String(Number.MAX_SAFE_INTEGER);
  } else {
    input.maxLength = type === "textarea" ? 10000 : 80;
  }
  input.required = true;
  input.value = value;
  wrap.append(input);
  return wrap;
}

// Một biểu mẫu dùng chung. Chỉ ghi dữ liệu sau khi người dùng nhấn nút xác nhận.
function edit(title, hint, fields, label, save, danger = false) {
  $("#editTitle").textContent = title;
  $("#editHint").textContent = hint;
  $("#fields").replaceChildren(...fields);
  const submit = $("#submitEdit"), failure = $("#failure");
  failure.hidden = true;
  submit.textContent = label;
  submit.classList.toggle("danger", danger);
  const busy = value => {
    for (const control of editor.elements) control.disabled = value;
  };
  editor.onsubmit = async e => {
    e.preventDefault();
    const values = fields.map(wrap => {
      const input = wrap.lastChild;
      return input.type === "number" ? input.valueAsNumber : input.value.trim();
    });
    let error = values.includes("") ? "Nội dung không được để trống." : "";
    if (!error) {
      busy(true);
      try { error = await save(...values); }
      finally { busy(false); }
    }
    if (!error) return dialog.close();
    failure.textContent = error;
    failure.hidden = false;
  };
  dialog.showModal();
  fields[0].lastChild.focus();
}
$("#cancel").onclick = $("#closeEdit").onclick = () => dialog.close();
dialog.oncancel = e => { if ($("#submitEdit").disabled) e.preventDefault(); };

$("#createUser").onclick = () => edit("Tạo hồ sơ",
  "Chọn một ID mới, chưa từng được sử dụng trong cơ sở dữ liệu.",
  [field("ID người dùng", "number"), field("Tên hiển thị", "text")], "Tạo hồ sơ", async (id, username) => {
    const result = await request("/users/" + id, "POST", {username});
    if (result.error) return result.error;
    load(id, "wall");
    notify("Đã tạo hồ sơ. Kết bạn sau khi Neo4j đồng bộ.");
  });

function rename() {
  edit("Sửa hồ sơ", "ID " + state.uid, [field("Tên hiển thị", "text", state.profile.username)],
    "Lưu thay đổi", async username => {
      const result = await request(profilePath(), "PATCH", {username});
      if (result.error) return result.error;
      load();
      notify("Đã cập nhật tên hiển thị.");
    });
}

function removeUser() {
  edit("Xóa hồ sơ", "Thao tác này xóa hồ sơ và các quan hệ bạn bè của " + state.profile.username +
    ". Bài viết và bình luận vẫn được giữ lại. Không thể hoàn tác.",
    [field("Nhập lại ID " + state.uid + " để xác nhận", "number")], "Xóa hồ sơ", async id => {
      if (id !== state.uid) return "ID xác nhận chưa đúng.";
      const result = await request(profilePath(), "DELETE");
      if (result.error) return result.error;
      try { localStorage.removeItem("nhipcau-" + id); } catch {}
      load(id === 1 ? 2 : 1, "feed");
      notify("Đã xóa hồ sơ " + id + ".");
    }, true);
}

function writePost() {
  edit("Đăng bài", "Tác giả · " + state.profile.username + " · ID " + state.uid,
    [field("Nội dung bài viết", "textarea")], "Đăng bài", async content => {
      const result = await request("/posts", "POST", {authorId:state.uid, content});
      if (result.error) return result.error;
      load(state.uid, "wall");
      notify("Đã đăng lên trang cá nhân.");
    });
}

function renderAccount() {
  account.replaceChildren();
  account.hidden = !state.profile || !["feed","wall","network"].includes(state.mode);
  if (account.hidden) return;
  account.append(avatar(state.uid,42), identity(state.profile.username, "ID " + state.uid));
  if (state.mode === "wall") {
    const controls = el("div","buttons");
    controls.append(button("secondary","Sửa tên",rename,"edit"), button("remove","Xóa hồ sơ",removeUser));
    account.append(controls);
  }
  if (state.mode !== "network") account.append(button("primary","Đăng bài",writePost,"edit"));
}

function addFriend(other) {
  if (other === state.uid) return notify("Hãy chọn ID khác với ID hiện tại.");
  edit("Kết bạn", "Tạo quan hệ bạn bè cho " + state.profile.username + " (ID " + state.uid + ").",
    [field("ID người muốn kết bạn", "number", other)], "Kết bạn", async id => {
      const result = await request(profilePath() + "/friends/" + id, "PUT");
      if (result.error) return result.error;
      load();
      notify("Đã kết nối với ID " + id + ".");
    });
}

function renderPeople() {
  const result = state.suggestions;
  people.replaceChildren();
  people.classList.toggle("expanded", state.expanded);
  more.hidden = !(result?.data?.length > 5);
  if (!result?.data?.length) {
    people.append(info(!result ? "Đang tải…" : result.error || "Chưa có gợi ý mới.", !!result?.error));
    return;
  }
  for (const item of result.data.slice(0, state.expanded ? 20 : 5)) {
    const b = button("person", "", () => load(item.userId, "feed"));
    b.title = "Xem bảng tin của " + item.username;
    b.setAttribute("aria-label", b.title + ", " + item.mutualFriends + " bạn chung");
    const arrow = el("span", "circle");
    arrow.append(icon("next", 17));
    b.append(avatar(item.userId,44), identity(item.username, item.mutualFriends + " bạn chung"), arrow);
    const line = el("div", "candidate");
    line.append(b);
    if (state.profile) {
      const invite = button("invite", "", () => addFriend(item.userId), "add");
      invite.title = "Kết bạn với " + item.username + " · ID " + item.userId;
      invite.setAttribute("aria-label", invite.title);
      line.append(invite);
    }
    people.append(line);
  }
  more.textContent = state.expanded ? "Thu gọn" : "Xem thêm gợi ý";
  more.append(icon(state.expanded ? "up" : "down", 16));
  more.setAttribute("aria-expanded", String(state.expanded));
}
more.onclick = () => {state.expanded = !state.expanded; renderPeople();};

function commentRow(row) {
  const div = el("div","comment");
  const text = identity(row.authorName || user(row.authorId), when(row.createdAt));
  text.append(el("p", "", row.content));
  div.append(avatar(row.authorId,34), text);
  return div;
}

async function comments(post, box, b) {
  box.hidden = !box.hidden;
  b.setAttribute("aria-expanded", String(!box.hidden));
  if (box.hidden || box.dataset.done) return;
  const url = "/posts/" + encodeURIComponent(post.postId) + "/comments";
  const seq = state.seq;
  box.dataset.done = "1";
  box.replaceChildren(info("Đang tải…"));
  const result = await request(url + "?limit=20");
  if (seq !== state.seq) return;
  if (result.error) {
    delete box.dataset.done;
    return box.replaceChildren(info(result.error, true));
  }
  const list = el("div");
  box.replaceChildren(list);
  if (!result.data.length) list.append(info("Chưa có bình luận."));
  if (result.data.length === 20) list.append(el("p","meta","Hiển thị 20 bình luận đầu tiên"));
  result.data.forEach(row => list.append(commentRow(row)));
  if (!state.profile) return;
  const form = el("form","reply"), input = el("input");
  input.placeholder = "Bình luận với tên " + state.profile.username;
  input.setAttribute("aria-label", input.placeholder);
  input.maxLength = 10000;
  input.required = true;
  const send = el("button","primary","Gửi");
  send.append(icon("send",16));
  form.append(input, send);
  box.append(form);
  form.onsubmit = async e => {
    e.preventDefault();
    const content = input.value.trim();
    if (!content || send.disabled) return;
    input.disabled = send.disabled = true;
    const response = await request(url, "POST", {authorId:state.uid, content});
    input.disabled = send.disabled = false;
    if (seq !== state.seq) return;
    if (response.error) return notify(response.error);
    list.querySelector(".empty")?.remove();
    list.append(commentRow(response.data));
    input.value = "";
    input.focus();
  };
}

function card(post) {
  const article = el("article", "panel post");
  const author = el("div","author");
  const name = post.authorName || user(post.authorId);
  const save = button("book", "", () => bookmark(post,save), "save");
  markButton(post,save);
  author.append(avatar(post.authorId), identity(name,when(post.createdAt)),save);
  const actions = el("div","actions");
  const box = el("div");
  box.hidden = true;
  const toggle = button("", "Bình luận", () => comments(post,box,toggle), "chat");
  toggle.setAttribute("aria-expanded","false");
  const visit = button("view","Xem bảng tin", () => load(post.authorId,"feed"));
  visit.title = "Xem bảng tin của " + name;
  visit.append(icon("next",16));
  actions.append(toggle);
  if (name !== "Người dùng đã xoá") actions.append(visit);
  article.append(author,el("p","message",post.content),actions,box);
  return article;
}

function renderPosts(result, empty) {
  if (result.data?.length) return stream.replaceChildren(...result.data.map(card));
  const box = info(result.error || empty, !!result.error);
  box.classList.add("panel");
  stream.replaceChildren(box);
}

function renderSaved() {
  renderPosts({data:saved}, "Bấm biểu tượng đánh dấu trên bài viết để lưu vào trình duyệt này.");
}

function network(friends, ranking) {
  const seq = state.seq;
  const tools = el("section","panel block");
  const target = field("ID người muốn kết nối", "number");
  const input = target.lastChild;
  const form = el("form", "lookup");
  const outcome = el("p","outcome");
  outcome.setAttribute("role", "status");
  const find = el("button","secondary","Tìm đường đi");
  const add = button("primary","Kết bạn", () => {
    if (!input.reportValidity()) return;
    addFriend(input.valueAsNumber);
  }, "add");
  add.disabled = !state.profile;
  form.append(target, find, add);
  form.onsubmit = async e => {
    e.preventDefault();
    const other = input.valueAsNumber;
    find.disabled = true;
    outcome.textContent = "Đang tìm…";
    const result = await request(profilePath() + "/path/" + other);
    if (seq !== state.seq) return;
    find.disabled = false;
    outcome.textContent = result.error || result.data.path.join(" → ") + "  ·  " + result.data.distance + " bước";
  };
  tools.append(el("h3","","Khám phá mối quan hệ"),form,outcome);
  const group = el("section","panel block");
  group.append(el("h3","","Bạn bè của ID " + state.uid));
  const chips = el("div","chips");
  if (!friends.data?.length) chips.append(info(friends.error || "Chưa có bạn bè.", !!friends.error));
  for (const id of friends.data || []) {
    chips.append(button("chip","ID " + id, () => load(id,"feed")));
  }
  group.append(chips);
  if (friends.data?.length === 100) group.append(el("p","meta","Hiển thị 100 ID đầu tiên."));
  const top = el("section","panel block");
  top.append(el("h3","","Người có nhiều bạn nhất"));
  if (!ranking.data?.length) top.append(info(ranking.error || "Chưa có dữ liệu.", !!ranking.error));
  for (const [i, row] of (ranking.data || []).entries()) {
    const link = button("rank","",() => load(row.userId,"feed"));
    link.append(el("span","meta",i+1), avatar(row.userId,32), el("span","","ID " + row.userId),
      el("span","count", row.friendCount + " bạn"),icon("next",16));
    top.append(link);
  }
  stream.replaceChildren(tools,group,top);
}

function queries() {
  const states = {disabled:"Đã tắt trong ứng dụng này", starting:"Đang khởi động", watching:"Đang theo dõi",
    retrying:"Đang kết nối lại", error:"Đã dừng do lỗi. Kiểm tra terminal."};
  const summary = el("section","panel block");
  summary.append(el("h3","","Đồng bộ hồ sơ"),
    el("p","outcome", states[state.sync?.data?.status] || state.sync?.error || "Đang kiểm tra…"),
    el("p","meta","15 yêu cầu gần nhất của ID đang xem. Thời gian bao gồm mạng và xử lý phản hồi."));
  stream.replaceChildren(summary);
  for (const call of state.calls) {
    const panel = el("section","panel query");
    const line = el("div","infoLine");
    line.append(el("code","",call.method + " " + call.path),el("span","meta",call.status + " · " + call.ms + " ms"));
    panel.append(line);
    if (call.path.includes("/feed")) {
      panel.append(el("p","","Neo4j tìm bạn trực tiếp. MongoDB lấy bài mới nhất và tên tác giả."));
    } else if (call.path.startsWith("/posts?")) {
      panel.append(el("p","","Chỉ MongoDB: bài mới nhất của mọi người, không cần Neo4j."));
    } else if (call.path.includes("/suggestions")) {
      panel.append(el("p","","Neo4j đếm bạn chung. MongoDB bổ sung tên người dùng."));
    } else if (call.path.includes("/comments")) {
      panel.append(el("p","","MongoDB dùng postId để định tuyến bình luận."));
    }
    if (call.data != null) {
      const detail = el("details");
      detail.append(el("summary","","Xem phản hồi JSON"), el("pre","",JSON.stringify(call.data,null,2)));
      panel.append(detail);
    }
    stream.append(panel);
  }
}

async function load(id = state.uid, mode = state.mode) {
  if (!validId(id)) return notify("Vui lòng nhập ID là số nguyên dương hợp lệ.");
  const seq = ++state.seq;
  document.querySelector("aside").hidden = !["feed","all","wall","network"].includes(mode);
  if (id !== state.uid) state.calls = [];
  if (id !== state.uid || mode !== state.mode) window.scrollTo(0,0);
  state.uid = id;
  state.mode = mode;
  state.expanded = false;
  saved = readSaved();
  $("#uid").value = id;
  document.body.dataset.mode = mode;
  document.querySelectorAll("[data-tab]").forEach(b => {
    if (mode === b.dataset.tab) b.setAttribute("aria-current","page");
    else b.removeAttribute("aria-current");
  });
  $("#title").textContent = titles[mode];
  $("#limit").hidden = !["feed","all","wall"].includes(mode);
  $("#refresh").hidden = mode === "saved";
  account.hidden = true;
  if (mode === "saved") return renderSaved();
  if (mode === "query") {
    state.sync = null;
    queries();
    const result = await request("/sync/status");
    if (seq !== state.seq) return;
    state.sync = result;
    return queries();
  }
  state.profile = state.suggestions = null;
  renderPeople();
  stream.replaceChildren(info("Đang tải…"));
  const path = profilePath(), limit = $("#limit").value;
  const part = mode === "wall" ? "/posts" : "/feed";
  const posts = mode === "all" ? "/posts?limit=" + limit
    : path + (mode === "network" ? "/friends?limit=100" : part + "?limit=" + limit);
  const [profile, suggestions, first, ranking] = await Promise.all([
    request(path), request(path + "/suggestions?limit=20"), request(posts),
    mode === "network" ? request("/graph/most-friends?limit=5") : null
  ]);
  if (seq !== state.seq) return;
  state.profile = profile.data;
  state.suggestions = suggestions;
  renderAccount();
  renderPeople();
  let result = first;
  // Neo4j (node1) sập: không lấy được danh sách bạn, nhưng bài viết và bình luận vẫn đọc từ MongoDB.
  const graphDown = mode === "feed" && /Neo4j/.test(first.error || "");
  if (graphDown) {
    result = await request("/posts?limit=" + limit);
    if (seq !== state.seq) return;
  }
  if (mode === "network") return network(result, ranking);
  if (mode === "wall" && profile.error) return renderPosts(profile);
  renderPosts(result, mode === "wall" ? "Bạn chưa đăng bài nào."
    : mode === "all" ? "Chưa có bài viết nào." : "Bạn bè chưa có bài viết.");
  if (graphDown && result.data?.length) {
    const note = info("Neo4j đang tạm ngừng nên chưa lấy được danh sách bạn. "
      + "Đang hiển thị bài viết mới nhất của mọi người, đọc trực tiếp từ MongoDB.", true);
    note.classList.add("panel");
    stream.prepend(note);
  }
}

$("#switcher").onsubmit = e => {
  e.preventDefault();
  load($("#uid").valueAsNumber, "feed");
};
$("#refresh").onclick = $("#limit").onchange = () => load();
document.querySelectorAll("[data-tab]").forEach(b => b.onclick = () => load(state.uid,b.dataset.tab));
load();
