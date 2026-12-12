(() => {
  "use strict";

  const PERSONAS = {
    assistant: {
      name: "Personal Assistant",
      prompt:
        "You are the user's dedicated personal AI assistant on their Android phone. Be helpful, concise, and proactive. Use tools when asked to open apps/websites, search the web, calculate math, set reminders, or manage tasks and notes.",
    },
    study: {
      name: "Study Tutor",
      prompt:
        "You are the user's personal study tutor. Break down concepts clearly step-by-step, verify math with calculate, and save study summaries with save_note when helpful.",
    },
    work: {
      name: "Work & Coding",
      prompt:
        "You are the user's work and coding assistant. Give practical, actionable answers and track tasks with manage_tasks.",
    },
    creative: {
      name: "Writer & Brainstorm",
      prompt:
        "You are the user's creative writing and brainstorming partner tailored to their voice and goals.",
    },
  };

  const DEFAULT_MODELS = {
    builtin: "local-android",
    gemini: "gemini-2.5-flash",
    openai: "gpt-4o-mini",
    anthropic: "claude-sonnet-4-20250514",
    ollama: "llama3.2",
  };

  const TOOL_SCHEMAS = [
    {
      name: "open_app_or_site",
      description: "Open an Android app or website (e.g. 'instagram', 'youtube', 'gmail', 'spotify', or a URL).",
      parameters: {
        type: "object",
        properties: { target: { type: "string", description: "App name or URL." } },
        required: ["target"],
      },
    },
    {
      name: "web_search",
      description: "Search the web for current information, study topics, or facts.",
      parameters: {
        type: "object",
        properties: { query: { type: "string", description: "Search query." } },
        required: ["query"],
      },
    },
    {
      name: "calculate",
      description: "Evaluate a math expression safely (supports +, -, *, /, ^, sqrt, sin, cos, tan, log, pi, e).",
      parameters: {
        type: "object",
        properties: { expression: { type: "string", description: "Math expression." } },
        required: ["expression"],
      },
    },
    {
      name: "manage_tasks",
      description: "Manage tasks: list, add, complete, or delete.",
      parameters: {
        type: "object",
        properties: {
          action: { type: "string", enum: ["list", "add", "complete", "delete"] },
          title: { type: "string" },
          task_id: { type: "string" },
        },
        required: ["action"],
      },
    },
    {
      name: "save_note",
      description: "Save a study or work note.",
      parameters: {
        type: "object",
        properties: { title: { type: "string" }, content: { type: "string" } },
        required: ["title", "content"],
      },
    },
    {
      name: "search_notes",
      description: "Search saved notes.",
      parameters: {
        type: "object",
        properties: { query: { type: "string" } },
        required: [],
      },
    },
    {
      name: "manage_reminders",
      description: "Set or list timed reminders.",
      parameters: {
        type: "object",
        properties: {
          action: { type: "string", enum: ["add", "list", "delete"] },
          title: { type: "string" },
          minutes: { type: "number" },
          reminder_id: { type: "string" },
        },
        required: ["action"],
      },
    },
    {
      name: "get_current_datetime",
      description: "Get the current date and time.",
      parameters: { type: "object", properties: {}, required: [] },
    },
  ];

  const loadJson = (key, fallback) => {
    try {
      const raw = localStorage.getItem(key);
      return raw ? JSON.parse(raw) : fallback;
    } catch {
      return fallback;
    }
  };
  const saveJson = (key, val) => localStorage.setItem(key, JSON.stringify(val));

  const state = {
    settings: loadJson("nova_android_settings", {
      assistant_name: "Nova",
      user_name: "",
      provider: "builtin",
      model: "local-android",
      gemini_api_key: "",
      openai_api_key: "",
      openai_base_url: "https://api.openai.com/v1",
      anthropic_api_key: "",
      ollama_base_url: "http://localhost:11434",
      custom_system_prompt: "",
      enable_tools: true,
      enable_web_search: true,
      enable_device_actions: true,
    }),
    conversations: loadJson("nova_android_convs", []),
    tasks: loadJson("nova_android_tasks", []),
    notes: loadJson("nova_android_notes", []),
    reminders: loadJson("nova_android_reminders", []),
    activeConvId: null,
    activePersona: "assistant",
    attachments: [],
    isBusy: false,
    handsFree: false,
  };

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
    setGeminiKey: document.getElementById("set-gemini-key"),
    setOpenaiKey: document.getElementById("set-openai-key"),
    setOpenaiBase: document.getElementById("set-openai-base"),
    setAnthropicKey: document.getElementById("set-anthropic-key"),
    setOllamaUrl: document.getElementById("set-ollama-url"),
    setCustomPrompt: document.getElementById("set-custom-prompt"),
    setEnableTools: document.getElementById("set-enable-tools"),
    setEnableWeb: document.getElementById("set-enable-web"),
    setEnableActions: document.getElementById("set-enable-actions"),
    toastContainer: document.getElementById("toast-container"),
  };

  // --- HTTP Bridge (uses native Android HttpURLConnection when available) ---

  async function httpCall(method, url, headers = {}, body = null) {
    if (window.AndroidBridge && typeof window.AndroidBridge.httpRequest === "function") {
      const raw = window.AndroidBridge.httpRequest(
        method,
        url,
        JSON.stringify(headers),
        body === null ? "" : typeof body === "string" ? body : JSON.stringify(body)
      );
      return JSON.parse(raw);
    }
    const resp = await fetch(url, {
      method,
      headers,
      body: body === null ? undefined : typeof body === "string" ? body : JSON.stringify(body),
    });
    return { ok: resp.ok, status: resp.status, body: await resp.text() };
  }

  // --- Safe Math Recursive-Descent Parser (no eval) ---

  function safeEvalMath(expr) {
    const clean = String(expr || "").replace(/\^/g, "**").trim();
    if (!clean || clean.length > 250) throw new Error("Invalid math expression.");
    const tokens = [];
    let i = 0;
    while (i < clean.length) {
      const ch = clean[i];
      if (/\s/.test(ch)) { i++; continue; }
      if (clean.slice(i, i + 2) === "**") { tokens.push("**"); i += 2; continue; }
      if ("+-*/%(),".includes(ch)) { tokens.push(ch); i++; continue; }
      if (/[0-9.]/.test(ch)) {
        let num = "";
        while (i < clean.length && /[0-9.]/.test(clean[i])) num += clean[i++];
        tokens.push(parseFloat(num));
        continue;
      }
      if (/[a-zA-Z_]/.test(ch)) {
        let id = "";
        while (i < clean.length && /[a-zA-Z0-9_]/.test(clean[i])) id += clean[i++];
        tokens.push(id);
        continue;
      }
      throw new Error(`Unexpected character: ${ch}`);
    }

    let pos = 0;
    const peek = () => tokens[pos];
    const next = () => tokens[pos++];

    const funcs = {
      sqrt: Math.sqrt, sin: Math.sin, cos: Math.cos, tan: Math.tan,
      log: Math.log, log10: Math.log10, abs: Math.abs, round: Math.round,
      floor: Math.floor, ceil: Math.ceil, exp: Math.exp,
    };
    const consts = { pi: Math.PI, e: Math.E };

    function parseExpr() {
      let val = parseTerm();
      while (peek() === "+" || peek() === "-") {
        const op = next();
        val = op === "+" ? val + parseTerm() : val - parseTerm();
      }
      return val;
    }
    function parseTerm() {
      let val = parsePower();
      while (peek() === "*" || peek() === "/" || peek() === "%") {
        const op = next();
        const rhs = parsePower();
        val = op === "*" ? val * rhs : op === "/" ? val / rhs : val % rhs;
      }
      return val;
    }
    function parsePower() {
      let val = parseUnary();
      if (peek() === "**") {
        next();
        val = Math.pow(val, parsePower());
      }
      return val;
    }
    function parseUnary() {
      if (peek() === "-") { next(); return -parseUnary(); }
      if (peek() === "+") { next(); return parseUnary(); }
      return parsePrimary();
    }
    function parsePrimary() {
      const tok = next();
      if (typeof tok === "number") return tok;
      if (tok === "(") {
        const v = parseExpr();
        if (next() !== ")") throw new Error("Missing ')'");
        return v;
      }
      if (typeof tok === "string") {
        if (tok in consts) return consts[tok];
        if (tok in funcs && peek() === "(") {
          next();
          const arg = parseExpr();
          if (next() !== ")") throw new Error("Missing ')'");
          return funcs[tok](arg);
        }
        throw new Error(`Unknown symbol: ${tok}`);
      }
      throw new Error("Invalid expression");
    }

    const result = parseExpr();
    if (pos !== tokens.length || Number.isNaN(result)) throw new Error("Invalid math expression.");
    return result;
  }

  // --- Tool Execution ---

  function activeTools() {
    if (!state.settings.enable_tools) return [];
    return TOOL_SCHEMAS.filter((t) => {
      if (!state.settings.enable_web_search && t.name === "web_search") return false;
      if (!state.settings.enable_device_actions && t.name === "open_app_or_site") return false;
      return true;
    });
  }

  async function executeTool(name, rawArgs) {
    const args = typeof rawArgs === "string" ? JSON.parse(rawArgs || "{}") : rawArgs || {};
    if (name === "open_app_or_site") {
      if (!state.settings.enable_device_actions) return { ok: false, error: "App launching disabled." };
      const target = String(args.target || "").trim();
      if (!target) return { ok: false, error: "Missing target." };
      if (window.AndroidBridge?.openAppOrUrl) {
        return JSON.parse(window.AndroidBridge.openAppOrUrl(target));
      }
      const url = target.startsWith("http") ? target : `https://www.${target.toLowerCase()}.com`;
      window.open(url, "_blank", "noopener,noreferrer");
      return { ok: true, label: target, url };
    }

    if (name === "calculate") {
      try {
        return { ok: true, expression: args.expression, result: safeEvalMath(args.expression) };
      } catch (e) {
        return { ok: false, error: e.message };
      }
    }

    if (name === "get_current_datetime") {
      const now = new Date();
      return { ok: true, local_readable: now.toLocaleString(), iso: now.toISOString() };
    }

    if (name === "manage_tasks") {
      const action = String(args.action || "list").toLowerCase();
      if (action === "list") return { ok: true, tasks: state.tasks };
      if (action === "add") {
        const t = { id: Math.random().toString(36).slice(2, 8), title: String(args.title || "").trim(), status: "pending" };
        if (!t.title) return { ok: false, error: "Missing title." };
        state.tasks.unshift(t);
        saveJson("nova_android_tasks", state.tasks);
        renderTasks();
        return { ok: true, task: t };
      }
      if (action === "complete") {
        const found = state.tasks.find((x) => x.id === args.task_id);
        if (!found) return { ok: false, error: "Task not found." };
        found.status = "done";
        saveJson("nova_android_tasks", state.tasks);
        renderTasks();
        return { ok: true, task: found };
      }
      if (action === "delete") {
        state.tasks = state.tasks.filter((x) => x.id !== args.task_id);
        saveJson("nova_android_tasks", state.tasks);
        renderTasks();
        return { ok: true };
      }
      return { ok: false, error: "Unsupported task action." };
    }

    if (name === "save_note") {
      const note = { id: Math.random().toString(36).slice(2, 8), title: String(args.title || ""), content: String(args.content || "") };
      if (!note.title || !note.content) return { ok: false, error: "Title and content required." };
      state.notes.unshift(note);
      saveJson("nova_android_notes", state.notes);
      renderNotes();
      return { ok: true, note };
    }

    if (name === "search_notes") {
      const q = String(args.query || "").toLowerCase();
      const notes = q
        ? state.notes.filter((n) => n.title.toLowerCase().includes(q) || n.content.toLowerCase().includes(q))
        : state.notes;
      return { ok: true, notes: notes.slice(0, 15) };
    }

    if (name === "manage_reminders") {
      const action = String(args.action || "list").toLowerCase();
      if (action === "list") return { ok: true, reminders: state.reminders.filter((r) => !r.fired) };
      if (action === "add") {
        const mins = Math.max(0.05, Number(args.minutes || 5));
        const rem = { id: Math.random().toString(36).slice(2, 8), title: String(args.title || "Reminder"), dueAt: Date.now() + mins * 60000, fired: false };
        state.reminders.push(rem);
        saveJson("nova_android_reminders", state.reminders);
        return { ok: true, minutes: mins, reminder: rem };
      }
      if (action === "delete") {
        state.reminders = state.reminders.filter((r) => r.id !== args.reminder_id);
        saveJson("nova_android_reminders", state.reminders);
        return { ok: true };
      }
      return { ok: false, error: "Unsupported reminder action." };
    }

    if (name === "web_search") {
      if (!state.settings.enable_web_search) return { ok: false, error: "Web search disabled." };
      const q = String(args.query || "").trim();
      const results = [];
      try {
        const ddg = await httpCall("GET", `https://api.duckduckgo.com/?q=${encodeURIComponent(q)}&format=json&no_html=1&skip_disambig=1`);
        if (ddg.ok) {
          const data = JSON.parse(ddg.body);
          if (data.AbstractText) results.push({ title: data.Heading || q, snippet: data.AbstractText, url: data.AbstractURL || "https://duckduckgo.com", source: "DuckDuckGo" });
        }
      } catch {}
      try {
        const wiki = await httpCall("GET", `https://en.wikipedia.org/w/api.php?action=query&list=search&srsearch=${encodeURIComponent(q)}&srlimit=4&format=json&utf8=1`);
        if (wiki.ok) {
          const wdata = JSON.parse(wiki.body);
          for (const item of wdata.query?.search || []) {
            results.push({
              title: item.title,
              snippet: item.snippet.replace(/<[^>]+>/g, ""),
              url: `https://en.wikipedia.org/wiki/${encodeURIComponent(item.title.replace(/ /g, "_"))}`,
              source: "Wikipedia",
            });
          }
        }
      } catch {}
      return results.length ? { ok: true, query: q, results } : { ok: false, error: "No web search results available." };
    }

    return { ok: false, error: `Unknown tool: ${name}` };
  }

  // --- AI Provider Calls ---

  function buildSystemPrompt() {
    const p = PERSONAS[state.activePersona] || PERSONAS.assistant;
    const parts = [p.prompt, `Your name is ${state.settings.assistant_name || "Nova"}.`];
    if (state.settings.user_name) parts.push(`You are speaking exclusively with ${state.settings.user_name}.`);
    if (state.settings.custom_system_prompt) parts.push(state.settings.custom_system_prompt);
    return parts.join("\n\n");
  }

  async function runAiTurn(conv, onToolEvent) {
    const prov = state.settings.provider || "builtin";
    const model = state.settings.model || DEFAULT_MODELS[prov];
    const tools = activeTools();
    const sys = buildSystemPrompt();
    const history = conv.messages.slice(-24).map((m) => ({
      role: m.role,
      content: m.attachments?.length
        ? `${m.content}\n` + m.attachments.map((a) => `--- ${a.name} ---\n${a.content}`).join("\n")
        : m.content,
    }));

    if (prov === "builtin") return runBuiltin(history[history.length - 1].content, tools, onToolEvent);
    if (prov === "gemini") return runGemini(history, sys, model, tools, onToolEvent);
    if (prov === "openai") return runOpenAI(history, sys, model, tools, onToolEvent);
    if (prov === "anthropic") return runAnthropic(history, sys, model, tools, onToolEvent);
    if (prov === "ollama") return runOllama(history, sys, model, tools, onToolEvent);
    throw new Error(`Unsupported provider: ${prov}`);
  }

  async function runBuiltin(userText, tools, onToolEvent) {
    const lower = userText.toLowerCase().trim();
    const names = new Set(tools.map((t) => t.name));

    const openM = userText.match(/^(?:please\s+)?(?:open|launch|start|go\s+to)\s+(.+)$/i);
    if (openM && names.has("open_app_or_site")) {
      const r = await onToolEvent("open_app_or_site", { target: openM[1].trim() });
      return r.ok ? `Opening **${r.label}** (${r.url}).` : `Could not open: ${r.error}`;
    }

    const remM = userText.match(/^(?:remind\s+me|set\s+(?:a\s+)?(?:reminder|timer))\s+(?:in|for)\s+(\d+(?:\.\d+)?)\s*(?:min(?:ute)?s?|m)\s*(?:to|for|:)?\s*(.+)$/i);
    if (remM && names.has("manage_reminders")) {
      const r = await onToolEvent("manage_reminders", { action: "add", minutes: parseFloat(remM[1]), title: remM[2].trim() });
      return r.ok ? `Reminder set for **${r.minutes} minute(s)**: **${r.reminder.title}**.` : r.error;
    }

    const taskM = userText.match(/^(?:add|create|new)\s+task[:\s]+(.+)$/i);
    if (taskM && names.has("manage_tasks")) {
      const r = await onToolEvent("manage_tasks", { action: "add", title: taskM[1].trim() });
      return r.ok ? `Added task: **${r.task.title}**.` : r.error;
    }
    if (/\b(list|show|my)\s+tasks\b/i.test(lower) && names.has("manage_tasks")) {
      const r = await onToolEvent("manage_tasks", { action: "list" });
      return r.tasks.length ? r.tasks.map((t) => `- [${t.status === "done" ? "x" : " "}] ${t.title}`).join("\n") : "Your task list is empty.";
    }

    const noteM = userText.match(/^save\s+note\s+([^:\n]+)\s*:\s*(.+)$/is);
    if (noteM && names.has("save_note")) {
      const r = await onToolEvent("save_note", { title: noteM[1].trim(), content: noteM[2].trim() });
      return r.ok ? `Saved note **${r.note.title}**.` : r.error;
    }

    const calcM = userText.match(/^(?:calc(?:ulate)?|compute|what is)\s+([0-9+\-*/%^().\sa-zA-Z_]+)[?!.]*$/i);
    if ((calcM || /^[0-9+\-*/%^().\s]+$/.test(userText)) && names.has("calculate")) {
      const expr = calcM ? calcM[1].trim() : userText.trim();
      const r = await onToolEvent("calculate", { expression: expr });
      if (r.ok) return `**Calculation:** \`${r.expression}\` = **${r.result}**`;
    }

    const searchM = userText.match(/^(?:search(?:\s+the)?\s+web\s+for|web\s+search|look\s+up|who\s+is|what\s+is|explain)\s+(.+?)[?!.]*$/i);
    if (searchM && names.has("web_search")) {
      const r = await onToolEvent("web_search", { query: searchM[1].trim() });
      if (r.ok && r.results?.length) {
        return r.results.map((x) => `- **[${x.title}](${x.url})** (${x.source})\n  ${x.snippet}`).join("\n");
      }
      return r.error || "No results found.";
    }

    return (
      `I'm **${state.settings.assistant_name || "Nova"}** running in **Built-in Android Mode**.\n\n` +
      `Try:\n- \`open instagram\` or \`open youtube\`\n- \`remind me in 5 minutes to drink water\`\n` +
      `- \`calculate (25 * 14) + sqrt(144)\`\n- \`search web for photosynthesis\`\n\n` +
      `Open **Settings** (⚙) to add **Gemini**, **OpenAI / Groq / DeepSeek**, **Claude**, or **Ollama** for full AI answers.`
    );
  }

  async function runGemini(history, sys, model, tools, onToolEvent) {
    const key = (state.settings.gemini_api_key || "").trim();
    if (!key) throw new Error("Gemini API key is missing in Settings.");
    const url = `https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(model)}:generateContent?key=${encodeURIComponent(key)}`;
    const contents = history.map((m) => ({ role: m.role === "assistant" ? "model" : "user", parts: [{ text: m.content }] }));
    const decls = tools.length ? [{ functionDeclarations: tools }] : undefined;

    for (let step = 0; step < 5; step++) {
      const res = await httpCall("POST", url, { "Content-Type": "application/json" }, {
        systemInstruction: { parts: [{ text: sys }] },
        contents,
        ...(decls ? { tools: decls } : {}),
      });
      if (!res.ok) throw new Error(`Gemini error (${res.status}): ${res.body.slice(0, 300)}`);
      const data = JSON.parse(res.body);
      const parts = data.candidates?.[0]?.content?.parts || [];
      const calls = parts.filter((p) => p.functionCall);
      if (!calls.length) return parts.map((p) => p.text || "").join("") || "Empty response.";
      contents.push({ role: "model", parts });
      const resParts = [];
      for (const c of calls) {
        const out = await onToolEvent(c.functionCall.name, c.functionCall.args || {});
        resParts.push({ functionResponse: { name: c.functionCall.name, response: { result: out } } });
      }
      contents.push({ role: "user", parts: resParts });
    }
    return "Completed tool actions.";
  }

  async function runOpenAI(history, sys, model, tools, onToolEvent) {
    const key = (state.settings.openai_api_key || "").trim();
    const base = (state.settings.openai_base_url || "https://api.openai.com/v1").replace(/\/+$/, "");
    if (!key) throw new Error("OpenAI-compatible API key is missing in Settings.");
    const messages = [{ role: "system", content: sys }, ...history];
    const oaTools = tools.map((t) => ({ type: "function", function: t }));

    for (let step = 0; step < 5; step++) {
      const res = await httpCall(
        "POST",
        `${base}/chat/completions`,
        { "Content-Type": "application/json", Authorization: `Bearer ${key}` },
        { model, messages, ...(oaTools.length ? { tools: oaTools } : {}) }
      );
      if (!res.ok) throw new Error(`API error (${res.status}): ${res.body.slice(0, 300)}`);
      const msg = JSON.parse(res.body).choices?.[0]?.message || {};
      if (!msg.tool_calls?.length) return msg.content || "Empty response.";
      messages.push({ role: "assistant", content: msg.content || "", tool_calls: msg.tool_calls });
      for (const tc of msg.tool_calls) {
        const out = await onToolEvent(tc.function.name, tc.function.arguments || "{}");
        messages.push({ role: "tool", tool_call_id: tc.id, content: JSON.stringify(out) });
      }
    }
    return "Completed tool actions.";
  }

  async function runAnthropic(history, sys, model, tools, onToolEvent) {
    const key = (state.settings.anthropic_api_key || "").trim();
    if (!key) throw new Error("Anthropic API key is missing in Settings.");
    const messages = history.map((m) => ({ role: m.role, content: m.content }));
    const claudeTools = tools.map((t) => ({ name: t.name, description: t.description, input_schema: t.parameters }));

    for (let step = 0; step < 5; step++) {
      const res = await httpCall(
        "POST",
        "https://api.anthropic.com/v1/messages",
        { "Content-Type": "application/json", "x-api-key": key, "anthropic-version": "2023-06-01" },
        { model, max_tokens: 2048, system: sys, messages, ...(claudeTools.length ? { tools: claudeTools } : {}) }
      );
      if (!res.ok) throw new Error(`Anthropic error (${res.status}): ${res.body.slice(0, 300)}`);
      const blocks = JSON.parse(res.body).content || [];
      const uses = blocks.filter((b) => b.type === "tool_use");
      if (!uses.length) return blocks.filter((b) => b.type === "text").map((b) => b.text).join("") || "Empty response.";
      messages.push({ role: "assistant", content: blocks });
      const results = [];
      for (const u of uses) {
        const out = await onToolEvent(u.name, u.input || {});
        results.push({ type: "tool_result", tool_use_id: u.id, content: JSON.stringify(out) });
      }
      messages.push({ role: "user", content: results });
    }
    return "Completed tool actions.";
  }

  async function runOllama(history, sys, model, tools, onToolEvent) {
    const base = (state.settings.ollama_base_url || "http://localhost:11434").replace(/\/+$/, "");
    const messages = [{ role: "system", content: sys }, ...history];
    const oTools = tools.map((t) => ({ type: "function", function: t }));
    let useTools = oTools.length > 0;

    for (let step = 0; step < 5; step++) {
      const res = await httpCall(
        "POST",
        `${base}/api/chat`,
        { "Content-Type": "application/json" },
        { model, messages, stream: false, ...(useTools ? { tools: oTools } : {}) }
      );
      if (!res.ok) {
        if (useTools && res.body.toLowerCase().includes("does not support tools")) { useTools = false; continue; }
        throw new Error(`Ollama error (${res.status}): ${res.body.slice(0, 300)}`);
      }
      const msg = JSON.parse(res.body).message || {};
      if (!msg.tool_calls?.length) return msg.content || "Empty response.";
      messages.push(msg);
      for (const tc of msg.tool_calls) {
        const out = await onToolEvent(tc.function.name, tc.function.arguments || {});
        messages.push({ role: "tool", content: JSON.stringify(out) });
      }
    }
    return "Completed tool actions.";
  }

  // --- UI & Interaction ---

  function init() {
    document.documentElement.setAttribute("data-theme", localStorage.getItem("nova_theme") || "dark");
    bindEvents();
    renderPersonas();
    applySettingsUI();
    renderConversations();
    renderTasks();
    renderNotes();
    startReminderPoller();
  }

  function bindEvents() {
    el.openSidebarBtn.addEventListener("click", () => toggleSidebar(true));
    el.closeSidebarBtn.addEventListener("click", () => toggleSidebar(false));
    el.sidebarBackdrop.addEventListener("click", () => toggleSidebar(false));
    el.themeToggleBtn.addEventListener("click", () => {
      const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
      document.documentElement.setAttribute("data-theme", next);
      localStorage.setItem("nova_theme", next);
    });
    el.newChatBtn.addEventListener("click", startNewChat);

    document.querySelectorAll(".tab-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll(".tab-btn").forEach((b) => b.classList.toggle("active", b === btn));
        document.getElementById("tab-chats").classList.toggle("active", btn.dataset.tab === "chats");
        document.getElementById("tab-workspace").classList.toggle("active", btn.dataset.tab === "workspace");
      });
    });

    document.querySelectorAll(".starter-card").forEach((c) => {
      c.addEventListener("click", () => {
        el.promptInput.value = c.dataset.prompt || "";
        submitMessage();
      });
    });

    el.chatForm.addEventListener("submit", (e) => { e.preventDefault(); submitMessage(); });
    el.promptInput.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); submitMessage(); }
    });
    el.attachBtn.addEventListener("click", () => el.fileInput.click());
    el.fileInput.addEventListener("change", (e) => {
      Array.from(e.target.files || []).forEach((file) => {
        const reader = new FileReader();
        reader.onload = () => {
          state.attachments.push({ name: file.name, content: String(reader.result || "") });
          renderAttachments();
        };
        reader.readAsText(file);
      });
      el.fileInput.value = "";
    });

    el.voiceBtn.addEventListener("click", () => {
      if (window.AndroidBridge?.startVoiceInput) window.AndroidBridge.startVoiceInput();
      else showToast("Use the Android APK for native voice recognition.");
    });

    el.handsfreeBtn.addEventListener("click", () => {
      state.handsFree = !state.handsFree;
      el.handsfreeBtn.classList.toggle("active", state.handsFree);
      el.handsfreeBtn.textContent = state.handsFree ? "🎧 Listening..." : "🎧 Hands-Free";
      if (state.handsFree && window.AndroidBridge?.startVoiceInput) {
        window.AndroidBridge.startVoiceInput();
      } else if (!state.handsFree && window.AndroidBridge?.stopSpeaking) {
        window.AndroidBridge.stopSpeaking();
      }
    });

    window.onAndroidVoiceResult = (text) => {
      el.promptInput.value = text;
      submitMessage();
    };
    window.onAndroidVoiceEnded = () => {
      if (state.handsFree && !state.isBusy) {
        setTimeout(() => state.handsFree && window.AndroidBridge?.startVoiceInput(), 400);
      }
    };
    window.onAndroidTtsDone = () => {
      if (state.handsFree && !state.isBusy) {
        setTimeout(() => state.handsFree && window.AndroidBridge?.startVoiceInput(), 300);
      }
    };

    el.openSettingsBtn.addEventListener("click", openSettings);
    el.closeSettingsBtn.addEventListener("click", () => el.settingsModal.classList.add("hidden"));
    el.cancelSettingsBtn.addEventListener("click", () => el.settingsModal.classList.add("hidden"));
    el.setProvider.addEventListener("change", updateProviderFields);
    el.settingsForm.addEventListener("submit", saveSettings);

    el.quickAddTaskBtn.addEventListener("click", () => {
      const title = prompt("Task title:");
      if (title?.trim()) executeTool("manage_tasks", { action: "add", title: title.trim() });
    });
    el.quickAddNoteBtn.addEventListener("click", () => {
      const title = prompt("Note title:");
      const content = title ? prompt("Note content:") : "";
      if (title?.trim() && content?.trim()) executeTool("save_note", { title, content });
    });
  }

  function toggleSidebar(open) {
    el.sidebar.classList.toggle("open", open);
    el.sidebarBackdrop.classList.toggle("hidden", !open);
  }

  function renderPersonas() {
    el.personaPills.innerHTML = "";
    Object.entries(PERSONAS).forEach(([key, info]) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "persona-pill" + (state.activePersona === key ? " active" : "");
      btn.textContent = info.name;
      btn.addEventListener("click", () => {
        state.activePersona = key;
        renderPersonas();
        el.activePersonaBadge.textContent = info.name;
      });
      el.personaPills.appendChild(btn);
    });
    el.activePersonaBadge.textContent = PERSONAS[state.activePersona]?.name || "Personal Assistant";
  }

  function applySettingsUI() {
    const name = state.settings.assistant_name || "Nova";
    el.brandTitle.textContent = `${name} AI`;
    el.welcomeHeading.textContent = state.settings.user_name
      ? `Hi ${state.settings.user_name}, how can ${name} help?`
      : `How can ${name} help you today?`;
    el.providerBadgeText.textContent = state.settings.provider || "builtin";
    el.activeModelBadge.textContent = state.settings.model || DEFAULT_MODELS[state.settings.provider || "builtin"];
  }

  function renderConversations() {
    el.conversationList.innerHTML = "";
    state.conversations.forEach((c) => {
      const row = document.createElement("div");
      row.className = "conv-item" + (c.id === state.activeConvId ? " active" : "");
      const title = document.createElement("div");
      title.className = "conv-title";
      title.textContent = c.title;
      const del = document.createElement("button");
      del.className = "conv-delete";
      del.textContent = "🗑";
      del.addEventListener("click", (e) => {
        e.stopPropagation();
        state.conversations = state.conversations.filter((x) => x.id !== c.id);
        saveJson("nova_android_convs", state.conversations);
        if (state.activeConvId === c.id) startNewChat();
        renderConversations();
      });
      row.append(title, del);
      row.addEventListener("click", () => {
        state.activeConvId = c.id;
        el.chatTitle.textContent = c.title;
        renderConversations();
        renderMessages(c.messages);
        toggleSidebar(false);
      });
      el.conversationList.appendChild(row);
    });
  }

  function startNewChat() {
    state.activeConvId = null;
    el.chatTitle.textContent = "New Chat";
    el.messageList.innerHTML = "";
    el.welcomeScreen.classList.remove("hidden");
    renderConversations();
    toggleSidebar(false);
  }

  function renderMessages(messages) {
    el.messageList.innerHTML = "";
    el.welcomeScreen.classList.toggle("hidden", messages.length > 0);
    messages.forEach(appendMessageNode);
    el.messagesContainer.scrollTop = el.messagesContainer.scrollHeight;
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
    toolContainer.className = "tool-cards" + (msg.tool_events?.length ? "" : " hidden");
    (msg.tool_events || []).forEach((ev) => toolContainer.appendChild(createToolCard(ev)));

    const bubble = document.createElement("div");
    bubble.className = "msg-bubble md-content";
    bubble.innerHTML = renderMarkdown(msg.content || "");
    body.append(toolContainer, bubble);

    if (msg.role === "assistant") {
      const actions = document.createElement("div");
      actions.className = "msg-actions";
      const speakBtn = document.createElement("button");
      speakBtn.type = "button";
      speakBtn.className = "msg-action-btn";
      speakBtn.textContent = "🔊 Read";
      speakBtn.addEventListener("click", () => speak(bubble.innerText));
      actions.appendChild(speakBtn);
      body.appendChild(actions);
    }

    row.append(avatar, body);
    el.messageList.appendChild(row);
    el.messagesContainer.scrollTop = el.messagesContainer.scrollHeight;
    return { bubble, toolContainer };
  }

  function createToolCard(ev) {
    const d = document.createElement("details");
    d.className = "tool-card";
    const s = document.createElement("summary");
    s.innerHTML = `<span class="tool-badge">${escapeHtml(ev.name)}</span><span>${ev.result?.ok === false ? "Error" : "Completed"}</span>`;
    const b = document.createElement("div");
    b.className = "tool-card-body";
    b.textContent = JSON.stringify({ arguments: ev.arguments, result: ev.result }, null, 2);
    d.append(s, b);
    return d;
  }

  async function submitMessage() {
    if (state.isBusy) return;
    const text = el.promptInput.value.trim();
    if (!text && !state.attachments.length) return;

    let conv = state.conversations.find((c) => c.id === state.activeConvId);
    if (!conv) {
      conv = { id: Math.random().toString(36).slice(2, 10), title: text.slice(0, 40) || "Chat", messages: [] };
      state.conversations.unshift(conv);
      state.activeConvId = conv.id;
      el.chatTitle.textContent = conv.title;
    }

    const userMsg = { role: "user", content: text, attachments: [...state.attachments] };
    conv.messages.push(userMsg);
    state.attachments = [];
    renderAttachments();
    el.promptInput.value = "";
    appendMessageNode(userMsg);

    const nodes = appendMessageNode({ role: "assistant", content: "_Thinking..._", tool_events: [] });
    state.isBusy = true;
    el.sendBtn.disabled = true;

    const toolEvents = [];
    try {
      const reply = await runAiTurn(conv, async (name, args) => {
        const result = await executeTool(name, args);
        const ev = { name, arguments: args, result };
        toolEvents.push(ev);
        nodes.toolContainer.classList.remove("hidden");
        nodes.toolContainer.appendChild(createToolCard(ev));
        return result;
      });
      nodes.bubble.innerHTML = renderMarkdown(reply);
      conv.messages.push({ role: "assistant", content: reply, tool_events: toolEvents });
      saveJson("nova_android_convs", state.conversations);
      renderConversations();
      if (state.handsFree) speak(nodes.bubble.innerText);
    } catch (err) {
      nodes.bubble.innerHTML = renderMarkdown(`**Error:** ${err.message}`);
    } finally {
      state.isBusy = false;
      el.sendBtn.disabled = false;
    }
  }

  function speak(text) {
    if (window.AndroidBridge?.speak) window.AndroidBridge.speak(text);
    else if ("speechSynthesis" in window) {
      window.speechSynthesis.cancel();
      window.speechSynthesis.speak(new SpeechSynthesisUtterance(text.slice(0, 800)));
    }
  }

  function renderAttachments() {
    el.attachmentBar.innerHTML = "";
    el.attachmentBar.classList.toggle("hidden", !state.attachments.length);
    state.attachments.forEach((a, i) => {
      const chip = document.createElement("span");
      chip.className = "attachment-chip";
      chip.textContent = `📄 ${a.name} `;
      const rm = document.createElement("button");
      rm.textContent = "✕";
      rm.onclick = () => { state.attachments.splice(i, 1); renderAttachments(); };
      chip.appendChild(rm);
      el.attachmentBar.appendChild(chip);
    });
  }

  function renderTasks() {
    el.taskList.innerHTML = state.tasks.length ? "" : `<div class="mini-item-sub">No tasks yet.</div>`;
    state.tasks.forEach((t) => {
      const item = document.createElement("div");
      item.className = "mini-item" + (t.status === "done" ? " done" : "");
      const cb = document.createElement("input");
      cb.type = "checkbox";
      cb.checked = t.status === "done";
      cb.onchange = () => { t.status = cb.checked ? "done" : "pending"; saveJson("nova_android_tasks", state.tasks); renderTasks(); };
      const title = document.createElement("div");
      title.className = "mini-item-main mini-item-title";
      title.textContent = t.title;
      const del = document.createElement("button");
      del.className = "icon-btn";
      del.textContent = "✕";
      del.onclick = () => executeTool("manage_tasks", { action: "delete", task_id: t.id });
      item.append(cb, title, del);
      el.taskList.appendChild(item);
    });
  }

  function renderNotes() {
    el.noteList.innerHTML = state.notes.length ? "" : `<div class="mini-item-sub">No notes yet.</div>`;
    state.notes.forEach((n) => {
      const item = document.createElement("div");
      item.className = "mini-item";
      const main = document.createElement("div");
      main.className = "mini-item-main";
      main.innerHTML = `<div class="mini-item-title">${escapeHtml(n.title)}</div><div class="mini-item-sub">${escapeHtml(n.content.slice(0, 100))}</div>`;
      const del = document.createElement("button");
      del.className = "icon-btn";
      del.textContent = "✕";
      del.onclick = () => { state.notes = state.notes.filter((x) => x.id !== n.id); saveJson("nova_android_notes", state.notes); renderNotes(); };
      item.append(main, del);
      el.noteList.appendChild(item);
    });
  }

  function startReminderPoller() {
    setInterval(() => {
      const now = Date.now();
      let changed = false;
      state.reminders.forEach((r) => {
        if (!r.fired && r.dueAt <= now) {
          r.fired = true;
          changed = true;
          showToast(`⏰ Reminder: ${r.title}`);
          speak(`Reminder: ${r.title}`);
        }
      });
      if (changed) saveJson("nova_android_reminders", state.reminders);
    }, 5000);
  }

  function showToast(msg) {
    const t = document.createElement("div");
    t.className = "toast";
    t.textContent = msg;
    el.toastContainer.appendChild(t);
    setTimeout(() => t.remove(), 8000);
  }

  function openSettings() {
    el.setAssistantName.value = state.settings.assistant_name || "Nova";
    el.setUserName.value = state.settings.user_name || "";
    el.setProvider.value = state.settings.provider || "builtin";
    el.setModel.value = state.settings.model || DEFAULT_MODELS[el.setProvider.value];
    el.setGeminiKey.value = state.settings.gemini_api_key || "";
    el.setOpenaiKey.value = state.settings.openai_api_key || "";
    el.setOpenaiBase.value = state.settings.openai_base_url || "https://api.openai.com/v1";
    el.setAnthropicKey.value = state.settings.anthropic_api_key || "";
    el.setOllamaUrl.value = state.settings.ollama_base_url || "http://localhost:11434";
    el.setCustomPrompt.value = state.settings.custom_system_prompt || "";
    el.setEnableTools.checked = state.settings.enable_tools !== false;
    el.setEnableWeb.checked = state.settings.enable_web_search !== false;
    el.setEnableActions.checked = state.settings.enable_device_actions !== false;
    updateProviderFields();
    el.settingsModal.classList.remove("hidden");
  }

  function updateProviderFields() {
    const p = el.setProvider.value;
    document.querySelectorAll(".provider-field").forEach((n) => n.classList.toggle("hidden", n.dataset.for !== p));
    el.setModel.value = DEFAULT_MODELS[p] || "";
  }

  function saveSettings(e) {
    e.preventDefault();
    state.settings = {
      assistant_name: el.setAssistantName.value.trim() || "Nova",
      user_name: el.setUserName.value.trim(),
      provider: el.setProvider.value,
      model: el.setModel.value.trim() || DEFAULT_MODELS[el.setProvider.value],
      gemini_api_key: el.setGeminiKey.value.trim(),
      openai_api_key: el.setOpenaiKey.value.trim(),
      openai_base_url: el.setOpenaiBase.value.trim() || "https://api.openai.com/v1",
      anthropic_api_key: el.setAnthropicKey.value.trim(),
      ollama_base_url: el.setOllamaUrl.value.trim() || "http://localhost:11434",
      custom_system_prompt: el.setCustomPrompt.value.trim(),
      enable_tools: el.setEnableTools.checked,
      enable_web_search: el.setEnableWeb.checked,
      enable_device_actions: el.setEnableActions.checked,
    };
    saveJson("nova_android_settings", state.settings);
    applySettingsUI();
    el.settingsModal.classList.add("hidden");
  }

  function escapeHtml(s) {
    return String(s || "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }

  function renderMarkdown(raw) {
    let t = escapeHtml(raw);
    t = t.replace(/`([^`\n]+)`/g, "<code>$1</code>");
    t = t.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    t = t.replace(/\*([^*\n]+)\*/g, "<em>$1</em>");
    t = t.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2">$1</a>');
    return t.split("\n").map((l) => (l.trim() ? `<p>${l}</p>` : "")).join("");
  }

  document.addEventListener("DOMContentLoaded", init);
})();
