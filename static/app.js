(() => {
  "use strict";

  const state = {
    meta: { personas: {}, providers: {}, tools: [] },
    settings: {},
    conversations: [],
    activeConversationId: null,
    activePersona: "assistant",
    attachments: [],
    isStreaming: false,
    tasks: [],
    notes: [],
    handsFree: false,
    deferredInstallPrompt: null,
  };

  // DOM References
  const el = {
    sidebar: document.getElementById("sidebar"),
    sidebarBackdrop: document.getElementById("sidebar-backdrop"),
    openSidebarBtn: document.getElementById("open-sidebar-btn"),
    closeSidebarBtn: document.getElementById("close-sidebar-btn"),
    brandTitle: document.getElementById("brand-title"),
    newChatBtn: document.getElementById("new-chat-btn"),
    personaPills: document.getElementById("persona-pills"),
    conversationList: document.getElementById("conversation-list"),
    taskList: document.getElementById("task-list"),
    noteList: document.getElementById("note-list"),
    quickAddTaskBtn: document.getElementById("quick-add-task-btn"),
    quickAddNoteBtn: document.getElementById("quick-add-note-btn"),
    openSettingsBtn: document.getElementById("open-settings-btn"),
    providerBadgeText: document.getElementById("provider-badge-text"),
    themeToggleBtn: document.getElementById("theme-toggle-btn"),
    chatTitle: document.getElementById("chat-title"),
    activePersonaBadge: document.getElementById("active-persona-badge"),
    activeModelBadge: document.getElementById("active-model-badge"),
    handsfreeBtn: document.getElementById("handsfree-btn"),
    installAppBtn: document.getElementById("install-app-btn"),
    toastContainer: document.getElementById("toast-container"),
    messagesContainer: document.getElementById("messages-container"),
    welcomeScreen: document.getElementById("welcome-screen"),
    welcomeHeading: document.getElementById("welcome-heading"),
    messageList: document.getElementById("message-list"),
    attachmentBar: document.getElementById("attachment-bar"),
    chatForm: document.getElementById("chat-form"),
    fileInput: document.getElementById("file-input"),
    attachBtn: document.getElementById("attach-btn"),
    promptInput: document.getElementById("prompt-input"),
    voiceBtn: document.getElementById("voice-btn"),
    sendBtn: document.getElementById("send-btn"),
    settingsModal: document.getElementById("settings-modal"),
    closeSettingsBtn: document.getElementById("close-settings-btn"),
    cancelSettingsBtn: document.getElementById("cancel-settings-btn"),
    settingsForm: document.getElementById("settings-form"),
    settingsStatus: document.getElementById("settings-status"),
    setAssistantName: document.getElementById("set-assistant-name"),
    setUserName: document.getElementById("set-user-name"),
    setProvider: document.getElementById("set-provider"),
    setModel: document.getElementById("set-model"),
    modelSuggestions: document.getElementById("model-suggestions"),
    setGeminiKey: document.getElementById("set-gemini-key"),
    setOpenaiKey: document.getElementById("set-openai-key"),
    setOpenaiBase: document.getElementById("set-openai-base"),
    setAnthropicKey: document.getElementById("set-anthropic-key"),
    setOllamaUrl: document.getElementById("set-ollama-url"),
    setCustomPrompt: document.getElementById("set-custom-prompt"),
    setTemperature: document.getElementById("set-temperature"),
    tempVal: document.getElementById("temp-val"),
    setEnableTools: document.getElementById("set-enable-tools"),
    setEnableWeb: document.getElementById("set-enable-web"),
    setEnableActions: document.getElementById("set-enable-actions"),
  };

  // --- API Helpers ---

  async function api(url, options = {}) {
    const res = await fetch(url, {
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...options,
    });
    const data = await res.json();
    if (!res.ok) {
      throw new Error(data.error || `Request failed (${res.status})`);
    }
    return data;
  }

  // --- Initialization ---

  async function init() {
    initTheme();
    initPWA();
    initVoiceInput();
    bindEvents();
    startReminderPoller();

    const [meta, settings, convData] = await Promise.all([
      api("/api/meta"),
      api("/api/settings"),
      api("/api/conversations"),
    ]);

    state.meta = meta;
    state.settings = settings;
    state.conversations = convData.conversations || [];

    renderPersonas();
    applySettingsToUI();
    renderConversations();
    await refreshWorkspace();
  }

  function initTheme() {
    const saved = localStorage.getItem("assistant_theme") || "dark";
    document.documentElement.setAttribute("data-theme", saved);
  }

  function toggleTheme() {
    const curr = document.documentElement.getAttribute("data-theme") || "dark";
    const next = curr === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    localStorage.setItem("assistant_theme", next);
  }

  // --- Events ---

  function bindEvents() {
    el.openSidebarBtn.addEventListener("click", () => toggleSidebar(true));
    el.closeSidebarBtn.addEventListener("click", () => toggleSidebar(false));
    el.sidebarBackdrop.addEventListener("click", () => toggleSidebar(false));
    el.themeToggleBtn.addEventListener("click", toggleTheme);

    el.newChatBtn.addEventListener("click", startNewChat);

    document.querySelectorAll(".tab-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const target = btn.dataset.tab;
        document.querySelectorAll(".tab-btn").forEach((b) => {
          b.classList.toggle("active", b === btn);
          b.setAttribute("aria-selected", b === btn ? "true" : "false");
        });
        document.getElementById("tab-chats").classList.toggle("active", target === "chats");
        document.getElementById("tab-workspace").classList.toggle("active", target === "workspace");
      });
    });

    document.querySelectorAll(".starter-card").forEach((card) => {
      card.addEventListener("click", () => {
        el.promptInput.value = card.dataset.prompt || "";
        autoResizeTextarea();
        submitMessage();
      });
    });

    el.chatForm.addEventListener("submit", (e) => {
      e.preventDefault();
      submitMessage();
    });

    el.promptInput.addEventListener("input", autoResizeTextarea);
    el.promptInput.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        submitMessage();
      }
    });

    el.attachBtn.addEventListener("click", () => el.fileInput.click());
    el.fileInput.addEventListener("change", handleFileSelect);

    // Settings modal
    el.openSettingsBtn.addEventListener("click", openSettings);
    el.closeSettingsBtn.addEventListener("click", closeSettings);
    el.cancelSettingsBtn.addEventListener("click", closeSettings);
    el.settingsModal.addEventListener("click", (e) => {
      if (e.target === el.settingsModal) closeSettings();
    });
    el.setProvider.addEventListener("change", () => updateProviderFields(true));
    el.setTemperature.addEventListener("input", () => {
      el.tempVal.textContent = el.setTemperature.value;
    });
    el.settingsForm.addEventListener("submit", saveSettings);

    // Quick workspace actions
    el.quickAddTaskBtn.addEventListener("click", quickAddTask);
    el.quickAddNoteBtn.addEventListener("click", quickAddNote);
  }

  function toggleSidebar(open) {
    el.sidebar.classList.toggle("open", open);
    el.sidebarBackdrop.classList.toggle("hidden", !open);
  }

  function autoResizeTextarea() {
    el.promptInput.style.height = "auto";
    el.promptInput.style.height = Math.min(el.promptInput.scrollHeight, 180) + "px";
  }

  // --- Personas & Conversations ---

  function renderPersonas() {
    el.personaPills.innerHTML = "";
    Object.entries(state.meta.personas || {}).forEach(([key, info]) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "persona-pill" + (state.activePersona === key ? " active" : "");
      btn.textContent = info.name;
      btn.title = info.description;
      btn.addEventListener("click", async () => {
        state.activePersona = key;
        renderPersonas();
        updateHeaderBadges();
        if (state.activeConversationId) {
          await api(`/api/conversations/${state.activeConversationId}`, {
            method: "PATCH",
            body: JSON.stringify({ persona: key }),
          });
        }
      });
      el.personaPills.appendChild(btn);
    });
    updateHeaderBadges();
  }

  function updateHeaderBadges() {
    const p = state.meta.personas?.[state.activePersona];
    el.activePersonaBadge.textContent = p ? p.name : "Personal Assistant";
    const provider = state.settings.provider || "builtin";
    const model =
      state.settings.model ||
      state.meta.providers?.[provider]?.default_model ||
      "personal-assistant-local";
    el.activeModelBadge.textContent = model;
  }

  function applySettingsToUI() {
    const assistantName = state.settings.assistant_name || "Nova";
    const userName = state.settings.user_name || "";
    el.brandTitle.textContent = `${assistantName} AI`;
    el.welcomeHeading.textContent = userName
      ? `Hi ${userName}, how can ${assistantName} help today?`
      : `How can ${assistantName} help you today?`;

    const provKey = state.settings.provider || "builtin";
    const provInfo = state.meta.providers?.[provKey];
    el.providerBadgeText.textContent = provInfo ? provInfo.name.split(" (")[0] : provKey;
    updateHeaderBadges();
  }

  function renderConversations() {
    el.conversationList.innerHTML = "";
    if (!state.conversations.length) {
      const empty = document.createElement("div");
      empty.className = "mini-item-sub";
      empty.style.padding = "8px";
      empty.textContent = "No chats yet. Start asking anything!";
      el.conversationList.appendChild(empty);
      return;
    }

    state.conversations.forEach((conv) => {
      const row = document.createElement("div");
      row.className = "conv-item" + (conv.id === state.activeConversationId ? " active" : "");

      const title = document.createElement("div");
      title.className = "conv-title";
      title.textContent = conv.title || "New Chat";

      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "conv-delete";
      delBtn.title = "Delete chat";
      delBtn.textContent = "🗑";
      delBtn.addEventListener("click", async (e) => {
        e.stopPropagation();
        await deleteConversation(conv.id);
      });

      row.appendChild(title);
      row.appendChild(delBtn);
      row.addEventListener("click", () => {
        loadConversation(conv.id);
        toggleSidebar(false);
      });
      el.conversationList.appendChild(row);
    });
  }

  async function refreshConversations() {
    const data = await api("/api/conversations");
    state.conversations = data.conversations || [];
    renderConversations();
  }

  async function loadConversation(convId) {
    const conv = await api(`/api/conversations/${convId}`);
    state.activeConversationId = conv.id;
    state.activePersona = conv.persona || "assistant";
    el.chatTitle.textContent = conv.title || "Chat";
    renderPersonas();
    renderConversations();
    renderMessages(conv.messages || []);
  }

  function startNewChat() {
    state.activeConversationId = null;
    el.chatTitle.textContent = "New Chat";
    el.messageList.innerHTML = "";
    el.welcomeScreen.classList.remove("hidden");
    renderConversations();
    toggleSidebar(false);
    el.promptInput.focus();
  }

  async function deleteConversation(convId) {
    await api(`/api/conversations/${convId}`, { method: "DELETE" });
    if (state.activeConversationId === convId) {
      startNewChat();
    }
    await refreshConversations();
  }

  // --- Messages & Streaming ---

  function renderMessages(messages) {
    el.messageList.innerHTML = "";
    if (!messages.length) {
      el.welcomeScreen.classList.remove("hidden");
      return;
    }
    el.welcomeScreen.classList.add("hidden");
    messages.forEach((msg) => appendMessageNode(msg));
    scrollToBottom();
  }

  function appendMessageNode(msg) {
    el.welcomeScreen.classList.add("hidden");

    const row = document.createElement("div");
    row.className = `msg-row ${msg.role}`;

    const avatar = document.createElement("div");
    avatar.className = "msg-avatar";
    avatar.textContent = msg.role === "user" ? "You" : (state.settings.assistant_name || "N")[0].toUpperCase();

    const body = document.createElement("div");
    body.className = "msg-body";

    const toolContainer = document.createElement("div");
    toolContainer.className = "tool-cards";
    if (msg.tool_events && msg.tool_events.length) {
      msg.tool_events.forEach((ev) => toolContainer.appendChild(createToolCard(ev, false)));
    } else {
      toolContainer.classList.add("hidden");
    }

    const bubble = document.createElement("div");
    bubble.className = "msg-bubble md-content";
    bubble.innerHTML = renderMarkdown(msg.content || "");
    enhanceCodeBlocks(bubble);

    body.appendChild(toolContainer);
    body.appendChild(bubble);

    if (msg.attachments && msg.attachments.length) {
      const attNote = document.createElement("div");
      attNote.className = "mini-item-sub";
      attNote.textContent = "Attached: " + msg.attachments.map((a) => a.name).join(", ");
      body.appendChild(attNote);
    }

    if (msg.role === "assistant") {
      const actions = document.createElement("div");
      actions.className = "msg-actions";

      const copyBtn = document.createElement("button");
      copyBtn.type = "button";
      copyBtn.className = "msg-action-btn";
      copyBtn.textContent = "Copy";
      copyBtn.addEventListener("click", () => {
        navigator.clipboard?.writeText(bubble.innerText);
        copyBtn.textContent = "Copied!";
        setTimeout(() => (copyBtn.textContent = "Copy"), 1500);
      });
      actions.appendChild(copyBtn);

      if ("speechSynthesis" in window) {
        const speakBtn = document.createElement("button");
        speakBtn.type = "button";
        speakBtn.className = "msg-action-btn";
        speakBtn.textContent = "🔊 Read";
        speakBtn.addEventListener("click", () => {
          window.speechSynthesis.cancel();
          const utter = new SpeechSynthesisUtterance(bubble.innerText);
          window.speechSynthesis.speak(utter);
        });
        actions.appendChild(speakBtn);
      }

      body.appendChild(actions);
    }

    row.appendChild(avatar);
    row.appendChild(body);
    el.messageList.appendChild(row);
    return { row, bubble, toolContainer };
  }

  function createToolCard(ev, running = false) {
    const details = document.createElement("details");
    details.className = "tool-card";

    const summary = document.createElement("summary");
    const badge = document.createElement("span");
    badge.className = "tool-badge";
    badge.textContent = ev.name;

    const status = document.createElement("span");
    status.textContent = running ? "Running..." : ev.result?.ok === false ? "Error" : "Completed";

    summary.appendChild(badge);
    summary.appendChild(status);

    const body = document.createElement("div");
    body.className = "tool-card-body";
    body.textContent = JSON.stringify(
      { arguments: ev.arguments || {}, result: ev.result || {} },
      null,
      2
    );

    details.appendChild(summary);
    details.appendChild(body);
    return details;
  }

  async function submitMessage() {
    if (state.isStreaming) return;
    const text = el.promptInput.value.trim();
    if (!text && !state.attachments.length) return;

    const outgoingAttachments = [...state.attachments];
    el.promptInput.value = "";
    autoResizeTextarea();
    state.attachments = [];
    renderAttachments();

    state.isStreaming = true;
    el.sendBtn.disabled = true;

    appendMessageNode({
      role: "user",
      content: text || "(See attached files)",
      attachments: outgoingAttachments,
    });

    const assistantNodes = appendMessageNode({
      role: "assistant",
      content: "_Thinking..._",
      tool_events: [],
    });
    scrollToBottom();

    let accumulatedText = "";
    const activeToolCards = new Map();
    let touchedWorkspace = false;

    try {
      const response = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          conversation_id: state.activeConversationId,
          persona: state.activePersona,
          message: text,
          attachments: outgoingAttachments,
          stream: true,
        }),
      });

      if (!response.ok || !response.body) {
        const errData = await response.json().catch(() => ({}));
        throw new Error(errData.error || `Server error (${response.status})`);
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const frames = buffer.split("\n\n");
        buffer = frames.pop() || "";

        for (const frame of frames) {
          const line = frame
            .split("\n")
            .find((l) => l.startsWith("data: "));
          if (!line) continue;
          const event = JSON.parse(line.slice(6));

          if (event.type === "meta") {
            state.activeConversationId = event.conversation_id;
            el.chatTitle.textContent = event.title || el.chatTitle.textContent;
          } else if (event.type === "tool_start") {
            assistantNodes.toolContainer.classList.remove("hidden");
            const card = createToolCard(event, true);
            activeToolCards.set(event.name + "_" + activeToolCards.size, card);
            assistantNodes.toolContainer.appendChild(card);
            scrollToBottom();
          } else if (event.type === "tool_result") {
            if (["manage_tasks", "save_note"].includes(event.name)) {
              touchedWorkspace = true;
            }
            const lastCard = assistantNodes.toolContainer.lastElementChild;
            if (lastCard) {
              const replacement = createToolCard(event, false);
              lastCard.replaceWith(replacement);
            }
            const action = event.result?.client_action;
            if (action?.type === "open_url" && action.url) {
              const launchBtn = document.createElement("a");
              launchBtn.className = "action-launch-btn";
              launchBtn.href = action.url;
              launchBtn.target = "_blank";
              launchBtn.rel = "noopener noreferrer";
              launchBtn.textContent = `Open ${action.label || "Link"} ↗`;
              assistantNodes.toolContainer.appendChild(launchBtn);
              if (!event.result.launched_locally) {
                window.open(action.url, "_blank", "noopener,noreferrer");
              }
            }
            scrollToBottom();
          } else if (event.type === "delta") {
            accumulatedText += event.text || "";
            assistantNodes.bubble.innerHTML = renderMarkdown(accumulatedText);
            enhanceCodeBlocks(assistantNodes.bubble);
            scrollToBottom();
          } else if (event.type === "done") {
            el.chatTitle.textContent = event.title || el.chatTitle.textContent;
            if (state.handsFree && accumulatedText) {
              speakText(assistantNodes.bubble.innerText, () => {
                if (state.handsFree) startHandsFreeListen();
              });
            }
          } else if (event.type === "error") {
            assistantNodes.bubble.innerHTML = renderMarkdown(`**Error:** ${event.error}`);
          }
        }
      }

      await refreshConversations();
      if (touchedWorkspace) {
        await refreshWorkspace();
      }
    } catch (err) {
      assistantNodes.bubble.innerHTML = renderMarkdown(`**Error:** ${err.message}`);
    } finally {
      state.isStreaming = false;
      el.sendBtn.disabled = false;
      el.promptInput.focus();
    }
  }

  function scrollToBottom() {
    el.messagesContainer.scrollTop = el.messagesContainer.scrollHeight;
  }

  // --- File Attachments ---

  function handleFileSelect(e) {
    const files = Array.from(e.target.files || []);
    files.forEach((file) => {
      if (file.size > 300_000) {
        alert(`${file.name} is larger than 300KB.`);
        return;
      }
      const reader = new FileReader();
      reader.onload = () => {
        state.attachments.push({ name: file.name, content: String(reader.result || "") });
        renderAttachments();
      };
      reader.readAsText(file);
    });
    el.fileInput.value = "";
  }

  function renderAttachments() {
    el.attachmentBar.innerHTML = "";
    el.attachmentBar.classList.toggle("hidden", state.attachments.length === 0);
    state.attachments.forEach((att, idx) => {
      const chip = document.createElement("span");
      chip.className = "attachment-chip";
      chip.textContent = `📄 ${att.name}`;
      const rm = document.createElement("button");
      rm.type = "button";
      rm.textContent = "✕";
      rm.addEventListener("click", () => {
        state.attachments.splice(idx, 1);
        renderAttachments();
      });
      chip.appendChild(rm);
      el.attachmentBar.appendChild(chip);
    });
  }

  // --- PWA Install & Background Reminders ---

  function initPWA() {
    if ("serviceWorker" in navigator) {
      navigator.serviceWorker.register("/sw.js").catch(() => {});
    }
    window.addEventListener("beforeinstallprompt", (e) => {
      e.preventDefault();
      state.deferredInstallPrompt = e;
      el.installAppBtn.classList.remove("hidden");
    });
    el.installAppBtn.addEventListener("click", async () => {
      if (!state.deferredInstallPrompt) return;
      state.deferredInstallPrompt.prompt();
      await state.deferredInstallPrompt.userChoice;
      state.deferredInstallPrompt = null;
      el.installAppBtn.classList.add("hidden");
    });
  }

  function showToast(message) {
    const toast = document.createElement("div");
    toast.className = "toast";
    const span = document.createElement("span");
    span.textContent = message;
    const close = document.createElement("button");
    close.type = "button";
    close.className = "icon-btn";
    close.textContent = "✕";
    close.addEventListener("click", () => toast.remove());
    toast.appendChild(span);
    toast.appendChild(close);
    el.toastContainer.appendChild(toast);
    setTimeout(() => toast.remove(), 12000);
  }

  function speakText(text, onEnd) {
    if (!("speechSynthesis" in window)) {
      if (onEnd) onEnd();
      return;
    }
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(text.slice(0, 800));
    if (onEnd) utter.onend = onEnd;
    window.speechSynthesis.speak(utter);
  }

  function startReminderPoller() {
    setInterval(async () => {
      try {
        const data = await api("/api/reminders/due");
        (data.due || []).forEach((rem) => {
          const msg = `⏰ Reminder: ${rem.title}`;
          showToast(msg);
          speakText(`Reminder: ${rem.title}`);
          if ("Notification" in window && Notification.permission === "granted") {
            new Notification("Nova AI Reminder", { body: rem.title, icon: "/icon.svg" });
          }
        });
      } catch (_) {}
    }, 10000);
  }

  // --- Voice Input & Hands-Free Off-Camera Mode ---

  let handsFreeRec = null;

  function startHandsFreeListen() {
    if (!handsFreeRec || !state.handsFree || state.isStreaming) return;
    try {
      handsFreeRec.start();
    } catch (_) {}
  }

  function initVoiceInput() {
    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRec) return;
    el.voiceBtn.classList.remove("hidden");
    el.handsfreeBtn.classList.remove("hidden");

    const rec = new SpeechRec();
    rec.lang = "en-US";
    rec.interimResults = false;
    let listening = false;

    el.voiceBtn.addEventListener("click", () => {
      if (listening) {
        rec.stop();
        return;
      }
      listening = true;
      el.voiceBtn.textContent = "🔴";
      rec.start();
    });

    rec.onresult = (event) => {
      const transcript = event.results?.[0]?.[0]?.transcript || "";
      if (transcript) {
        el.promptInput.value = (el.promptInput.value + " " + transcript).trim();
        autoResizeTextarea();
      }
    };
    rec.onend = () => {
      listening = false;
      el.voiceBtn.textContent = "🎙";
    };

    // Hands-free continuous assistant loop
    handsFreeRec = new SpeechRec();
    handsFreeRec.lang = "en-US";
    handsFreeRec.interimResults = false;

    handsFreeRec.onresult = (event) => {
      const transcript = (event.results?.[0]?.[0]?.transcript || "").trim();
      if (transcript) {
        el.promptInput.value = transcript;
        submitMessage();
      }
    };
    handsFreeRec.onend = () => {
      if (state.handsFree && !state.isStreaming && !window.speechSynthesis?.speaking) {
        setTimeout(startHandsFreeListen, 350);
      }
    };

    el.handsfreeBtn.addEventListener("click", () => {
      state.handsFree = !state.handsFree;
      el.handsfreeBtn.classList.toggle("active", state.handsFree);
      el.handsfreeBtn.textContent = state.handsFree ? "🎧 Listening..." : "🎧 Hands-Free";
      if (state.handsFree) {
        if ("Notification" in window && Notification.permission === "default") {
          Notification.requestPermission().catch(() => {});
        }
        showToast("Hands-Free Mode ON — talk anytime.");
        startHandsFreeListen();
      } else {
        try { handsFreeRec.stop(); } catch (_) {}
        window.speechSynthesis?.cancel();
      }
    });
  }

  // --- Tasks & Notes Workspace ---

  async function refreshWorkspace() {
    const [taskRes, noteRes] = await Promise.all([api("/api/tasks"), api("/api/notes")]);
    state.tasks = taskRes.tasks || [];
    state.notes = noteRes.notes || [];
    renderTasks();
    renderNotes();
  }

  function renderTasks() {
    el.taskList.innerHTML = "";
    if (!state.tasks.length) {
      el.taskList.innerHTML = `<div class="mini-item-sub">No tasks yet.</div>`;
      return;
    }
    state.tasks.forEach((task) => {
      const item = document.createElement("div");
      item.className = "mini-item" + (task.status === "done" ? " done" : "");

      const cb = document.createElement("input");
      cb.type = "checkbox";
      cb.checked = task.status === "done";
      cb.addEventListener("change", async () => {
        await api(`/api/tasks/${task.id}`, {
          method: "PATCH",
          body: JSON.stringify({ status: cb.checked ? "done" : "pending" }),
        });
        await refreshWorkspace();
      });

      const main = document.createElement("div");
      main.className = "mini-item-main";
      const title = document.createElement("div");
      title.className = "mini-item-title";
      title.textContent = task.title;
      const sub = document.createElement("div");
      sub.className = "mini-item-sub";
      sub.textContent = `${task.priority} • #${task.id}`;
      main.appendChild(title);
      main.appendChild(sub);

      const del = document.createElement("button");
      del.type = "button";
      del.className = "icon-btn";
      del.textContent = "✕";
      del.addEventListener("click", async () => {
        await api(`/api/tasks/${task.id}`, { method: "DELETE" });
        await refreshWorkspace();
      });

      item.appendChild(cb);
      item.appendChild(main);
      item.appendChild(del);
      el.taskList.appendChild(item);
    });
  }

  function renderNotes() {
    el.noteList.innerHTML = "";
    if (!state.notes.length) {
      el.noteList.innerHTML = `<div class="mini-item-sub">No saved notes yet.</div>`;
      return;
    }
    state.notes.forEach((note) => {
      const item = document.createElement("div");
      item.className = "mini-item";

      const main = document.createElement("div");
      main.className = "mini-item-main";
      const title = document.createElement("div");
      title.className = "mini-item-title";
      title.textContent = note.title;
      const sub = document.createElement("div");
      sub.className = "mini-item-sub";
      sub.textContent = note.content.slice(0, 120);
      main.appendChild(title);
      main.appendChild(sub);

      const del = document.createElement("button");
      del.type = "button";
      del.className = "icon-btn";
      del.textContent = "✕";
      del.addEventListener("click", async () => {
        await api(`/api/notes/${note.id}`, { method: "DELETE" });
        await refreshWorkspace();
      });

      item.appendChild(main);
      item.appendChild(del);
      el.noteList.appendChild(item);
    });
  }

  async function quickAddTask() {
    const title = prompt("Enter a new task:");
    if (!title || !title.trim()) return;
    await api("/api/tasks", { method: "POST", body: JSON.stringify({ title: title.trim() }) });
    await refreshWorkspace();
  }

  async function quickAddNote() {
    const title = prompt("Note title:");
    if (!title || !title.trim()) return;
    const content = prompt("Note content:");
    if (!content || !content.trim()) return;
    await api("/api/notes", {
      method: "POST",
      body: JSON.stringify({ title: title.trim(), content: content.trim() }),
    });
    await refreshWorkspace();
  }

  // --- Settings Modal ---

  function openSettings() {
    el.settingsStatus.textContent = "";
    el.setAssistantName.value = state.settings.assistant_name || "Nova";
    el.setUserName.value = state.settings.user_name || "";
    el.setProvider.value = state.settings.provider || "builtin";
    el.setModel.value = state.settings.model || "";
    el.setGeminiKey.value = state.settings.gemini_api_key || "";
    el.setOpenaiKey.value = state.settings.openai_api_key || "";
    el.setOpenaiBase.value = state.settings.openai_base_url || "https://api.openai.com/v1";
    el.setAnthropicKey.value = state.settings.anthropic_api_key || "";
    el.setOllamaUrl.value = state.settings.ollama_base_url || "http://localhost:11434";
    el.setCustomPrompt.value = state.settings.custom_system_prompt || "";
    el.setTemperature.value = String(state.settings.temperature ?? 0.7);
    el.tempVal.textContent = el.setTemperature.value;
    el.setEnableTools.checked = state.settings.enable_tools !== false;
    el.setEnableWeb.checked = state.settings.enable_web_search !== false;
    el.setEnableActions.checked = state.settings.enable_device_actions !== false;

    updateProviderFields(false);
    el.settingsModal.classList.remove("hidden");
  }

  function closeSettings() {
    el.settingsModal.classList.add("hidden");
  }

  function updateProviderFields(resetDefaultModel) {
    const prov = el.setProvider.value;
    document.querySelectorAll(".provider-field").forEach((node) => {
      node.classList.toggle("hidden", node.dataset.for !== prov);
    });

    const info = state.meta.providers?.[prov];
    el.modelSuggestions.innerHTML = "";
    if (info) {
      (info.models || []).forEach((m) => {
        const opt = document.createElement("option");
        opt.value = m;
        el.modelSuggestions.appendChild(opt);
      });
      if (resetDefaultModel || !el.setModel.value.trim()) {
        el.setModel.value = info.default_model || "";
      }
    }
  }

  async function saveSettings(e) {
    e.preventDefault();
    const payload = {
      assistant_name: el.setAssistantName.value.trim() || "Nova",
      user_name: el.setUserName.value.trim(),
      provider: el.setProvider.value,
      model: el.setModel.value.trim(),
      gemini_api_key: el.setGeminiKey.value.trim(),
      openai_api_key: el.setOpenaiKey.value.trim(),
      openai_base_url: el.setOpenaiBase.value.trim() || "https://api.openai.com/v1",
      anthropic_api_key: el.setAnthropicKey.value.trim(),
      ollama_base_url: el.setOllamaUrl.value.trim() || "http://localhost:11434",
      custom_system_prompt: el.setCustomPrompt.value.trim(),
      temperature: parseFloat(el.setTemperature.value),
      enable_tools: el.setEnableTools.checked,
      enable_web_search: el.setEnableWeb.checked,
      enable_device_actions: el.setEnableActions.checked,
    };

    try {
      state.settings = await api("/api/settings", {
        method: "PUT",
        body: JSON.stringify(payload),
      });
      applySettingsToUI();
      el.settingsStatus.textContent = "Saved!";
      setTimeout(closeSettings, 450);
    } catch (err) {
      el.settingsStatus.textContent = err.message;
    }
  }

  // --- Safe Markdown Renderer ---

  function escapeHtml(str) {
    return str
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function renderMarkdown(raw) {
    const codeBlocks = [];
    let text = String(raw || "").replace(/```([a-zA-Z0-9_-]*)\n([\s\S]*?)```/g, (_, lang, code) => {
      const idx = codeBlocks.length;
      codeBlocks.push({ lang: lang || "code", code });
      return `@@CODEBLOCK_${idx}@@`;
    });

    text = escapeHtml(text);

    // Inline code
    text = text.replace(/`([^`\n]+)`/g, "<code>$1</code>");
    // Bold & italic
    text = text.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    text = text.replace(/\*([^*\n]+)\*/g, "<em>$1</em>");
    // Links (only http/https)
    text = text.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>');

    const lines = text.split("\n");
    const out = [];
    let inList = false;

    for (const line of lines) {
      if (line.startsWith("### ")) {
        if (inList) { out.push("</ul>"); inList = false; }
        out.push(`<h3>${line.slice(4)}</h3>`);
      } else if (line.startsWith("## ")) {
        if (inList) { out.push("</ul>"); inList = false; }
        out.push(`<h2>${line.slice(3)}</h2>`);
      } else if (line.startsWith("# ")) {
        if (inList) { out.push("</ul>"); inList = false; }
        out.push(`<h1>${line.slice(2)}</h1>`);
      } else if (line.startsWith("&gt; ")) {
        if (inList) { out.push("</ul>"); inList = false; }
        out.push(`<blockquote>${line.slice(5)}</blockquote>`);
      } else if (/^\s*[-*]\s+/.test(line)) {
        if (!inList) { out.push("<ul>"); inList = true; }
        out.push(`<li>${line.replace(/^\s*[-*]\s+/, "")}</li>`);
      } else if (line.trim() === "") {
        if (inList) { out.push("</ul>"); inList = false; }
      } else {
        if (inList) { out.push("</ul>"); inList = false; }
        out.push(`<p>${line}</p>`);
      }
    }
    if (inList) out.push("</ul>");

    let html = out.join("");
    codeBlocks.forEach((blk, idx) => {
      const blockHtml =
        `<div class="code-block-wrap">` +
        `<div class="code-block-header"><span>${escapeHtml(blk.lang)}</span>` +
        `<button type="button" class="copy-code-btn">Copy</button></div>` +
        `<pre><code>${escapeHtml(blk.code)}</code></pre></div>`;
      html = html.replace(`@@CODEBLOCK_${idx}@@`, blockHtml);
    });
    return html;
  }

  function enhanceCodeBlocks(container) {
    container.querySelectorAll(".copy-code-btn").forEach((btn) => {
      if (btn.dataset.bound) return;
      btn.dataset.bound = "1";
      btn.addEventListener("click", () => {
        const code = btn.closest(".code-block-wrap")?.querySelector("code")?.textContent || "";
        navigator.clipboard?.writeText(code);
        btn.textContent = "Copied!";
        setTimeout(() => (btn.textContent = "Copy"), 1500);
      });
    });
  }

  document.addEventListener("DOMContentLoaded", init);
})();
