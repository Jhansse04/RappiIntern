/**
 * Floating bottom-right semantic chatbot client.
 */
(() => {
  const state = {
    isOpen: false,
    available: false,
    isSending: false,
    history: [],
  };

  const els = {
    toggleBtn: document.getElementById("chatbotToggleBtn"),
    panel: document.getElementById("chatbotPanel"),
    closeBtn: document.getElementById("chatbotCloseBtn"),
    clearBtn: document.getElementById("chatbotClearBtn"),
    statusPill: document.getElementById("chatbotStatusPill"),
    contextLabel: document.getElementById("chatbotContextLabel"),
    unavailableAlert: document.getElementById("chatbotUnavailableAlert"),
    messages: document.getElementById("chatbotMessages"),
    suggestions: document.getElementById("chatbotSuggestions"),
    form: document.getElementById("chatbotForm"),
    input: document.getElementById("chatbotInput"),
    sendBtn: document.getElementById("chatbotSendBtn"),
  };

  if (!els.toggleBtn || !els.panel) return;

  function getDashboardContext() {
    const startDate = document.getElementById("startDate")?.value || "";
    const endDate = document.getElementById("endDate")?.value || "";
    const metric = document.getElementById("metricSelect")?.value || "synthetic_monitoring_visible_stores";
    const granularity = document.getElementById("granularitySelect")?.value || "15m";
    return {
      start_date: startDate || null,
      end_date: endDate || null,
      metric,
      granularity,
    };
  }

  function refreshContextLabel() {
    const ctx = getDashboardContext();
    if (ctx.start_date && ctx.end_date) {
      els.contextLabel.textContent = `Filtro: ${ctx.start_date} → ${ctx.end_date} · Solo datos`;
    } else {
      els.contextLabel.textContent = "Solo responde preguntas sobre los datos";
    }
  }

  function setOpen(open) {
    state.isOpen = open;
    els.panel.classList.toggle("d-none", !open);
    els.toggleBtn.setAttribute("aria-expanded", String(open));
    if (open) {
      refreshContextLabel();
      els.input.focus();
    }
  }

  function appendMessage(role, text, toolsUsed = []) {
    const div = document.createElement("div");
    div.className = `chat-msg ${role === "user" ? "chat-msg-user" : "chat-msg-bot"}`;
    div.textContent = text;

    if (role === "assistant" && toolsUsed && toolsUsed.length > 0) {
      const meta = document.createElement("div");
      meta.className = "chat-tools-meta";
      meta.textContent = `Consultas ejecutadas: ${toolsUsed.join(", ")}`;
      div.appendChild(meta);
    }

    els.messages.appendChild(div);
    els.messages.scrollTop = els.messages.scrollHeight;
    return div;
  }

  async function checkHealth() {
    try {
      const res = await fetch("/api/chat/health");
      const data = await res.json();
      state.available = Boolean(data.available);
      if (state.available) {
        els.statusPill.textContent = data.model || "Gemini activo";
        els.unavailableAlert.classList.add("d-none");
        els.input.disabled = false;
        els.sendBtn.disabled = false;
      } else {
        els.statusPill.textContent = "No configurado";
        els.unavailableAlert.classList.remove("d-none");
        els.input.disabled = true;
        els.sendBtn.disabled = true;
      }
    } catch {
      state.available = false;
      els.statusPill.textContent = "Sin conexión";
      els.unavailableAlert.classList.remove("d-none");
    }
  }

  async function sendMessage(text) {
    const clean = text.trim();
    if (!clean || state.isSending) return;
    if (!state.available) {
      els.unavailableAlert.classList.remove("d-none");
      return;
    }

    if (els.suggestions) {
      els.suggestions.classList.add("d-none");
    }

    appendMessage("user", clean);
    els.input.value = "";
    state.isSending = true;
    els.sendBtn.disabled = true;

    const loadingBubble = appendMessage("assistant", "Consultando PostgreSQL y analizando...");
    const context = getDashboardContext();

    try {
      const res = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          message: clean,
          history: state.history,
          context,
        }),
      });
      const data = await res.json();
      loadingBubble.remove();

      if (!res.ok) {
        appendMessage("assistant", data.message || "No se pudo procesar la consulta.");
        return;
      }

      appendMessage("assistant", data.answer, data.tools_used || []);
      state.history.push({ role: "user", content: clean });
      state.history.push({ role: "assistant", content: data.answer });
      if (state.history.length > 10) {
        state.history = state.history.slice(-10);
      }
    } catch {
      loadingBubble.remove();
      appendMessage("assistant", "Error de red al comunicarse con el asistente.");
    } finally {
      state.isSending = false;
      els.sendBtn.disabled = false;
      els.input.focus();
    }
  }

  els.toggleBtn.addEventListener("click", () => setOpen(!state.isOpen));
  els.closeBtn.addEventListener("click", () => setOpen(false));
  els.clearBtn.addEventListener("click", () => {
    state.history = [];
    const msgs = els.messages.querySelectorAll(".chat-msg");
    msgs.forEach((m, idx) => {
      if (idx > 0) m.remove();
    });
    if (els.suggestions) {
      els.suggestions.classList.remove("d-none");
    }
  });

  els.form.addEventListener("submit", (e) => {
    e.preventDefault();
    sendMessage(els.input.value);
  });

  document.querySelectorAll(".chat-chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      sendMessage(chip.textContent || "");
    });
  });

  ["startDate", "endDate", "metricSelect", "granularitySelect"].forEach((id) => {
    document.getElementById(id)?.addEventListener("change", refreshContextLabel);
  });

  document.addEventListener("DOMContentLoaded", checkHealth);
})();
