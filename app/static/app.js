const state = {
  token: null,
  user: null,
  knowledgeBases: [],
  selectedKnowledgeBaseIds: [],
  conversations: [],
  activeConversationId: null,
};

const els = {
  loginForm: document.getElementById("login-form"),
  userBox: document.getElementById("user-box"),
  kbList: document.getElementById("kb-list"),
  convList: document.getElementById("conv-list"),
  messages: document.getElementById("messages"),
  draftBox: document.getElementById("draft-box"),
  chatForm: document.getElementById("chat-form"),
  question: document.getElementById("question"),
  preview: document.getElementById("preview"),
  dashboard: document.getElementById("dashboard"),
  uploadForm: document.getElementById("upload-form"),
  file: document.getElementById("file"),
  sourceUrl: document.getElementById("source-url"),
  newConvBtn: document.getElementById("new-conv-btn"),
  loadDashboard: document.getElementById("load-dashboard"),
  loadAudit: document.getElementById("load-audit"),
};

async function api(path, options = {}) {
  const headers = options.headers || {};
  if (state.token) headers.Authorization = `Bearer ${state.token}`;
  if (!(options.body instanceof FormData)) headers["Content-Type"] = "application/json";
  const resp = await fetch(path, { ...options, headers });
  if (!resp.ok) throw new Error(await resp.text());
  return resp.json();
}

function renderUser() {
  els.userBox.textContent = state.user ? `${state.user.display_name} / L${state.user.permission_level}` : "未登录";
}

function renderKnowledgeBases() {
  els.kbList.innerHTML = "";
  state.knowledgeBases.forEach((kb) => {
    const div = document.createElement("div");
    div.className = `item ${state.selectedKnowledgeBaseIds.includes(kb.id) ? "active" : ""}`;
    div.textContent = `${kb.name} (L${kb.permission_level})`;
    div.onclick = () => {
      if (state.selectedKnowledgeBaseIds.includes(kb.id)) {
        state.selectedKnowledgeBaseIds = state.selectedKnowledgeBaseIds.filter((id) => id !== kb.id);
      } else {
        state.selectedKnowledgeBaseIds.push(kb.id);
      }
      renderKnowledgeBases();
    };
    els.kbList.appendChild(div);
  });
}

function renderConversations() {
  els.convList.innerHTML = "";
  state.conversations.forEach((conv) => {
    const div = document.createElement("div");
    div.className = `item ${state.activeConversationId === conv.id ? "active" : ""}`;
    div.textContent = conv.title;
    div.onclick = async () => {
      state.activeConversationId = conv.id;
      renderConversations();
      await loadMessages();
    };
    els.convList.appendChild(div);
  });
}

function addMessage(role, content) {
  const div = document.createElement("div");
  div.className = `msg ${role}`;
  div.textContent = content;
  els.messages.appendChild(div);
  els.messages.scrollTop = els.messages.scrollHeight;
  return div;
}

async function login(username, password) {
  const data = await api("/api/v1/auth/login", {
    method: "POST",
    body: JSON.stringify({ username, password }),
  });
  state.token = data.access_token;
  state.user = data.user;
  renderUser();
  await bootstrap();
}

async function bootstrap() {
  const me = await api("/api/v1/users/me");
  state.user = me.user;
  state.knowledgeBases = me.knowledge_bases;
  state.selectedKnowledgeBaseIds = me.knowledge_bases.slice(0, 2).map((kb) => kb.id);
  renderUser();
  renderKnowledgeBases();
  await loadConversations();
  await loadDashboard();
}

async function loadConversations() {
  state.conversations = await api("/api/v1/conversations");
  renderConversations();
  if (!state.activeConversationId) await createConversation();
}

async function createConversation() {
  const conv = await api("/api/v1/conversations", {
    method: "POST",
    body: JSON.stringify({ title: "新会话", knowledge_base_ids: state.selectedKnowledgeBaseIds }),
  });
  state.conversations.unshift(conv);
  state.activeConversationId = conv.id;
  renderConversations();
  els.messages.innerHTML = "";
}

async function loadMessages() {
  if (!state.activeConversationId) return;
  const messages = await api(`/api/v1/conversations/${state.activeConversationId}/messages`);
  els.messages.innerHTML = "";
  messages.forEach((msg) => addMessage(msg.role, msg.content));
}

async function sendStream(question) {
  addMessage("user", question);
  const assistantNode = addMessage("assistant", "");
  const response = await fetch("/api/v1/chat/stream", {
    method: "POST",
    headers: {
      Authorization: `Bearer ${state.token}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      conversation_id: state.activeConversationId,
      question,
      knowledge_base_ids: state.selectedKnowledgeBaseIds,
    }),
  });
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let chunk = "";
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    chunk += decoder.decode(value, { stream: true });
    const parts = chunk.split("\n\n");
    chunk = parts.pop();
    for (const part of parts) {
      if (!part.startsWith("data: ")) continue;
      const payload = JSON.parse(part.slice(6));
      if (payload.type === "draft") els.draftBox.textContent = `网络初答：${payload.content}`;
      if (payload.type === "token") assistantNode.textContent += payload.content;
      if (payload.type === "done" && payload.message.references.length) {
        assistantNode.onclick = async () => {
          const preview = await api(`/api/v1/knowledge/documents/${payload.message.references[0].document_id}/preview`);
          els.preview.textContent = `${preview.document}\n${preview.source_url || ""}\n\n${preview.preview}`;
        };
      }
    }
  }
  await loadConversations();
}

async function loadDashboard() {
  const data = await api("/api/v1/dashboard");
  els.dashboard.textContent = JSON.stringify(data, null, 2);
}

els.loginForm.onsubmit = async (event) => {
  event.preventDefault();
  const form = new FormData(els.loginForm);
  await login(form.get("username"), form.get("password"));
};

els.chatForm.onsubmit = async (event) => {
  event.preventDefault();
  if (!state.activeConversationId) await createConversation();
  const question = els.question.value.trim();
  if (!question) return;
  els.question.value = "";
  await sendStream(question);
};

els.newConvBtn.onclick = createConversation;
els.loadDashboard.onclick = loadDashboard;

els.uploadForm.onsubmit = async (event) => {
  event.preventDefault();
  if (!state.selectedKnowledgeBaseIds.length || !els.file.files.length) return;
  const form = new FormData();
  form.append("knowledge_base_id", state.selectedKnowledgeBaseIds[0]);
  form.append("source_url", els.sourceUrl.value || "");
  form.append("file", els.file.files[0]);
  const result = await api("/api/v1/knowledge/documents", { method: "POST", body: form });
  els.preview.textContent = `上传成功：${JSON.stringify(result, null, 2)}`;
  await bootstrap();
};

els.loadAudit.onclick = async () => {
  try {
    const data = await api("/api/v1/audit");
    els.preview.textContent = JSON.stringify(data, null, 2);
  } catch (error) {
    els.preview.textContent = `当前账号无管理员权限或请求失败：\n${error.message}`;
  }
};
