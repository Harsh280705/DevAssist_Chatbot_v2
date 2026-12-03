<template>
  <div class="h-full flex bg-bg text-text overflow-hidden">
    <!-- Sidebar -->
    <aside :class="['flex flex-col border-r border-border bg-sidebar transition-all duration-200 shrink-0', sidebarOpen ? 'w-80' : 'w-16']">
      <div class="flex items-center gap-3 px-4 py-5 border-b border-border">
        <div class="w-10 h-10 rounded-xl bg-primary flex items-center justify-center text-white font-bold text-lg shrink-0 shadow-soft">D</div>
        <div v-if="sidebarOpen" class="min-w-0">
          <div class="font-semibold tracking-tight leading-tight text-text">DevAssist</div>
          <div class="text-[11px] text-muted">Developer workspace</div>
        </div>
        <button class="ml-auto text-muted hover:text-text p-1 rounded-lg hover:bg-elevated" @click="sidebarOpen=!sidebarOpen" :aria-label="sidebarOpen ? 'Collapse sidebar' : 'Expand sidebar'">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 12h18M3 6h18M3 18h18"/></svg>
        </button>
      </div>

      <div class="p-3 space-y-2">
        <button class="w-full flex items-center gap-2 px-3 py-2.5 rounded-xl bg-primary text-white font-medium hover:opacity-90 transition shadow-soft" @click="newChat" :title="sidebarOpen?'':'New Chat'">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><path d="M12 5v14M5 12h14"/></svg>
          <span v-if="sidebarOpen">New conversation</span>
        </button>
        <button class="w-full flex items-center gap-2 px-3 py-2.5 rounded-xl border border-border bg-surface hover:bg-elevated transition text-sm text-text" @click="fileInput?.click()" :title="sidebarOpen?'':'Upload Document'">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M17 8l-5-5-5 5M12 3v12"/></svg>
          <span v-if="sidebarOpen">Upload document</span>
        </button>
        <input ref="fileInput" type="file" accept=".pdf,.txt,.md" class="hidden" @change="handleUpload" />
      </div>

      <div v-if="sidebarOpen" class="px-3 pb-2">
        <div class="relative">
          <svg class="absolute left-3 top-2.5 text-muted" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/></svg>
          <input v-model="searchQuery" type="text" placeholder="Search conversations" class="w-full bg-surface border border-border rounded-xl pl-9 pr-3 py-2 text-sm focus:outline-none focus:border-primary focus:ring-1 focus:ring-primary/30" />
        </div>
      </div>

      <div v-if="sidebarOpen" class="flex-1 overflow-y-auto px-2 pb-3">
        <!-- Pinned -->
        <div v-if="pinnedConvs.length" class="mb-2">
          <div class="text-[11px] uppercase tracking-wider text-muted px-3 py-2 font-semibold">Pinned</div>
          <div class="space-y-0.5">
            <div v-for="c in pinnedConvs" :key="c.id" class="group relative">
              <button
                class="w-full text-left px-3 py-2 rounded-xl text-sm flex items-center gap-2 transition"
                :class="activeConvId===c.id ? 'bg-sage text-text' : 'text-muted hover:bg-elevated hover:text-text'"
                @click="selectConversation(c.id)"
              >
                <svg class="shrink-0 text-primary" width="13" height="13" viewBox="0 0 24 24" fill="currentColor"><path d="M16 3H8a2 2 0 0 0-2 2v16l6-3 6 3V5a2 2 0 0 0-2-2z"/></svg>
                <span class="truncate flex-1">{{ c.title }}</span>
                <span class="opacity-0 group-hover:opacity-100 transition text-muted" @click.stop="openMenu(c.id, $event)">
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor"><circle cx="5" cy="12" r="2"/><circle cx="12" cy="12" r="2"/><circle cx="19" cy="12" r="2"/></svg>
                </span>
              </button>
            </div>
          </div>
        </div>

        <!-- Grouped history -->
        <div v-for="group in groupedConvs" :key="group.label">
          <div v-if="group.items.length">
            <div class="text-[11px] uppercase tracking-wider text-muted px-3 py-2 font-semibold">{{ group.label }}</div>
            <div class="space-y-0.5 mb-2">
              <div v-for="c in group.items" :key="c.id" class="group relative">
                <button
                  class="w-full text-left px-3 py-2 rounded-xl text-sm flex items-center gap-2 transition"
                  :class="activeConvId===c.id ? 'bg-sage text-text' : 'text-muted hover:bg-elevated hover:text-text'"
                  @click="selectConversation(c.id)"
                >
                  <span class="truncate flex-1">{{ c.title }}</span>
                  <span class="opacity-0 group-hover:opacity-100 transition text-muted" @click.stop="openMenu(c.id, $event)">
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor"><circle cx="5" cy="12" r="2"/><circle cx="12" cy="12" r="2"/><circle cx="19" cy="12" r="2"/></svg>
                  </span>
                </button>
              </div>
            </div>
          </div>
        </div>

        <div v-if="filteredConvs.length===0" class="text-sm text-muted px-3 py-6 text-center">No conversations found</div>

        <!-- Documents -->
        <div class="mt-2">
          <div class="text-[11px] uppercase tracking-wider text-muted px-3 py-2 font-semibold">Uploaded documents</div>
          <div v-if="documentLoadError" class="text-sm text-danger px-3">
            {{ documentLoadError }}
            <button class="underline hover:text-text" @click="loadDocuments">Retry</button>
          </div>
          <div v-else-if="docs.length===0" class="text-sm text-muted px-3">No documents yet.</div>
          <div class="space-y-1.5 px-1">
            <div v-for="d in docs" :key="d.id" class="flex items-center gap-2 px-2 py-1.5 rounded-xl bg-surface border border-border text-sm">
              <svg class="shrink-0 text-secondary" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 1-2 2v16a2 2 0 0 1 2 2h12a2 2 0 0 1 2-2V8z"/><path d="M14 2v6h6"/></svg>
              <span class="truncate flex-1">{{ d.name }}</span>
              <span class="text-xs text-success">{{ d.chunks }}</span>
              <button class="text-muted hover:text-danger text-xs" @click="removeDoc(d.id)" title="Remove">✕</button>
            </div>
          </div>
        </div>
      </div>

      <div v-if="!sidebarOpen" class="flex-1 flex flex-col items-center gap-3 py-3">
        <button class="p-2 rounded-xl hover:bg-elevated text-muted" @click="newChat" title="New conversation">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 5v14M5 12h14"/></svg>
        </button>
        <button class="p-2 rounded-xl hover:bg-elevated text-muted" @click="fileInput?.click()" title="Upload document">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M17 8l-5-5-5 5M12 3v12"/></svg>
        </button>
      </div>
    </aside>

    <!-- Main -->
    <main class="flex-1 flex flex-col min-w-0 bg-bg">
      <header class="px-8 py-4 border-b border-border bg-surface flex items-center justify-between gap-4">
        <div class="min-w-0">
          <h1 class="text-lg font-semibold truncate text-text">{{ activeTitle }}</h1>
          <p class="text-xs text-muted">DevAssist · programming-only assistant</p>
        </div>
        <div class="flex items-center gap-2 shrink-0">
          <button v-if="messages.length" class="text-xs px-3 py-1.5 rounded-xl border border-border hover:bg-elevated text-muted transition" @click="regenerateLast" :disabled="generating">Regenerate</button>
        </div>
      </header>

      <div ref="scrollBox" class="flex-1 overflow-y-auto px-6 sm:px-10 py-8">
        <!-- Editorial welcome -->
        <div v-if="messages.length===0" class="max-w-4xl mx-auto fade-in">
          <div class="mb-10">
            <div class="text-xs uppercase tracking-[0.2em] text-primary font-semibold mb-3">DevAssist Workspace</div>
            <h2 class="text-4xl font-bold tracking-tight text-text leading-tight">Think clearly.<br/>Build confidently.</h2>
            <p class="text-muted mt-4 max-w-2xl text-base leading-relaxed">
              A focused environment for software engineering — algorithms, debugging, system design, and
              grounded answers over your own documents. Ask a question below to begin.
            </p>
          </div>

          <div class="mb-8">
            <div class="text-sm font-semibold text-text mb-3">Explore your workspace</div>
            <div class="flex flex-wrap gap-2">
              <button v-for="p in prompts" :key="p" class="px-4 py-2 rounded-full border border-border bg-surface hover:bg-sage hover:border-primary/40 transition text-sm text-text" @click="sendPrompt(p)">
                {{ p }}
              </button>
            </div>
          </div>

          <div class="rounded-2xl border border-border bg-surface p-5">
            <div class="text-sm font-semibold text-text mb-1">Document-aware answers</div>
            <p class="text-sm text-muted leading-relaxed">
              Upload PDF, TXT or Markdown files. DevAssist chunks, embeds and retrieves the most relevant
              passages (top-3) to ground its responses. Drag a file onto the composer or use the upload button
              in the sidebar.
            </p>
          </div>

          <div class="mt-6 text-xs text-muted">
            Shortcuts: <kbd class="px-1.5 py-0.5 rounded border border-border bg-surface">Ctrl+K</kbd> new conversation ·
            <kbd class="px-1.5 py-0.5 rounded border border-border bg-surface">/</kbd> focus input ·
            <kbd class="px-1.5 py-0.5 rounded border border-border bg-surface">Enter</kbd> send ·
            <kbd class="px-1.5 py-0.5 rounded border border-border bg-surface">Shift+Enter</kbd> newline
          </div>
        </div>

        <!-- Messages -->
        <div class="max-w-5xl mx-auto space-y-6">
          <div v-for="(m, idx) in messages" :key="idx" :class="['flex fade-in', m.role==='user' ? 'justify-end' : 'justify-start']">
            <div :class="['rounded-2xl px-6 py-5 border', m.role==='user' ? 'bg-sage border-primary/20 max-w-2xl' : 'bg-surface border-border w-full']">
              <div class="flex items-center justify-between mb-3">
                <div class="text-xs font-semibold" :class="m.role==='user' ? 'text-primary' : 'text-secondary'">{{ m.role === 'user' ? 'You' : 'DevAssist' }}</div>
                <div v-if="m.role==='assistant' && m.content" class="flex items-center gap-1">
                  <button class="text-muted hover:text-text p-1 rounded-lg" @click="copyText(m.content)" title="Copy response">
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>
                  </button>
                  <button class="text-muted hover:text-text p-1 rounded-lg" @click="setFeedback(idx, 'up')" :class="feedback[idx]==='up'?'text-success':''" title="Helpful">
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 9V5a3 3 0 0 0-3-3l-4 9v11h11.28a2 2 0 0 0 2-1.7l1.38-9a2 2 0 0 0-2-2.3H14z"/><path d="M7 22H4a2 2 0 0 1-2-2v-7a2 2 0 0 1 2-2h3"/></svg>
                  </button>
                  <button class="text-muted hover:text-text p-1 rounded-lg" @click="setFeedback(idx, 'down')" :class="feedback[idx]==='down'?'text-danger':''" title="Not helpful">
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M10 15v4a3 3 0 0 0 3 3l4-9V2H5.72a2 2 0 0 0-2 1.7l-1.38 9a2 2 0 0 0 2 2.3H10z"/><path d="M17 2h2.67A2.31 2.31 0 0 1 22 4v7a2.31 2.31 0 0 1-2.33 2H17"/></svg>
                  </button>
                </div>
              </div>
              <div class="prose max-w-none" v-html="renderMarkdown(m.content)"></div>
            </div>
          </div>

          <div v-if="generating" class="flex justify-start fade-in">
            <div class="rounded-2xl px-6 py-5 border border-border bg-surface w-full max-w-2xl">
              <div class="text-xs font-semibold text-secondary mb-3">DevAssist</div>
              <div class="flex items-center gap-2 text-muted text-sm">
                <span class="thinking-dot">●</span><span class="thinking-dot" style="animation-delay:.2s">●</span><span class="thinking-dot" style="animation-delay:.4s">●</span>
                <span class="ml-2">Generating response…</span>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div v-if="error" class="px-6 sm:px-10 py-2 text-danger text-sm flex items-center gap-3">
        <span>{{ error }}</span>
        <button class="underline hover:text-text" @click="retryLast">Retry</button>
      </div>

      <!-- Composer -->
      <div class="border-t border-border bg-surface px-6 sm:px-10 py-4">
        <div
          class="max-w-5xl mx-auto rounded-2xl border bg-bg transition"
          :class="dragOver ? 'border-primary bg-sage' : 'border-border'"
          @dragover.prevent="dragOver=true"
          @dragleave.prevent="dragOver=false"
          @drop.prevent="handleDrop"
        >
          <div v-if="attachment" class="flex items-center gap-2 px-4 py-2.5 border-b border-border text-sm">
            <svg class="text-secondary" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 1-2 2v16a2 2 0 0 1 2 2h12a2 2 0 0 1 2-2V8z"/><path d="M14 2v6h6"/></svg>
            <span class="truncate flex-1">{{ attachment.name }}</span>
            <span class="text-xs text-muted">{{ formatSize(attachment.size) }}</span>
            <button class="text-muted hover:text-danger" @click="attachment=null" title="Remove attachment">✕</button>
          </div>
          <div class="flex items-end gap-2 p-3">
            <button class="p-2 rounded-xl text-muted hover:text-text hover:bg-elevated transition" @click="fileInput?.click()" title="Attach document">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21.44 11.05 12.25 20.24a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48"/></svg>
            </button>
            <textarea
              ref="inputRef"
              v-model="input"
              rows="1"
              class="flex-1 resize-none bg-transparent px-2 py-2 text-sm focus:outline-none max-h-40 text-text placeholder:text-muted"
              placeholder="Ask a programming question…"
              :disabled="generating"
              @keydown.enter.exact.prevent="handleEnter"
              @input="autoGrow"
            ></textarea>
            <button
              v-if="!generating"
              class="px-5 py-2 rounded-xl bg-primary text-white font-medium disabled:opacity-40 disabled:cursor-not-allowed transition hover:opacity-90"
              :disabled="!input.trim() && !attachment"
              @click="sendMessage"
            >Send</button>
            <button
              v-else
              class="px-5 py-2 rounded-xl bg-danger/10 text-danger border border-danger/30 font-medium transition"
              @click="stopGeneration"
            >Stop</button>
          </div>
        </div>
        <div class="text-[11px] text-muted mt-2 text-center">Enter to send · Shift+Enter for newline · PDF, TXT, MD supported</div>
      </div>
    </main>

    <!-- Context menu -->
    <div v-if="menuConvId" class="fixed z-50 bg-surface border border-border rounded-xl shadow-soft py-1 w-44" :style="{ left: menuPos.x + 'px', top: menuPos.y + 'px' }" @click.stop>
      <button class="w-full text-left px-3 py-2 text-sm hover:bg-elevated text-text" @click="startRename(menuConvId)">Rename</button>
      <button class="w-full text-left px-3 py-2 text-sm hover:bg-elevated text-text" @click="togglePin(menuConvId)">{{ isPinned(menuConvId) ? 'Unpin' : 'Pin to top' }}</button>
      <button class="w-full text-left px-3 py-2 text-sm text-danger hover:bg-elevated" @click="confirmDelete(menuConvId)">Delete</button>
    </div>
    <div v-if="menuConvId" class="fixed inset-0 z-40" @click="menuConvId=null"></div>

    <!-- Rename modal -->
    <div v-if="renamingId" class="fixed inset-0 z-50 flex items-center justify-center bg-black/40">
      <div class="bg-surface border border-border rounded-2xl p-6 w-full max-w-md shadow-soft">
        <h3 class="font-semibold mb-3 text-text">Rename conversation</h3>
        <input v-model="renameValue" class="w-full bg-bg border border-border rounded-xl px-3 py-2 text-sm focus:outline-none focus:border-primary" @keydown.enter="saveRename" @keydown.esc="renamingId=null" autofocus />
        <div class="flex justify-end gap-2 mt-4">
          <button class="px-4 py-2 rounded-xl border border-border hover:bg-elevated text-sm" @click="renamingId=null">Cancel</button>
          <button class="px-4 py-2 rounded-xl bg-primary text-white text-sm font-medium hover:opacity-90" @click="saveRename">Save</button>
        </div>
      </div>
    </div>

    <!-- Delete confirm modal -->
    <div v-if="deleteConfirmId" class="fixed inset-0 z-50 flex items-center justify-center bg-black/40">
      <div class="bg-surface border border-border rounded-2xl p-6 w-full max-w-md shadow-soft">
        <h3 class="font-semibold mb-2 text-text">Delete conversation?</h3>
        <p class="text-sm text-muted mb-4">This action is permanent and cannot be undone. The conversation and its messages will be removed.</p>
        <div class="flex justify-end gap-2">
          <button class="px-4 py-2 rounded-xl border border-border hover:bg-elevated text-sm" @click="deleteConfirmId=null">Cancel</button>
          <button class="px-4 py-2 rounded-xl bg-danger text-white text-sm font-medium" @click="deleteConversation(deleteConfirmId)">Delete</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, nextTick, onMounted, onBeforeUnmount } from "vue"
import { marked } from "marked"
import hljs from "highlight.js"

const sidebarOpen = ref(true)
const messages = ref([])
const input = ref("")
const generating = ref(false)
const connected = ref(false)
const error = ref("")
const docs = ref([])
const documentLoadError = ref("")
const uploadStatus = ref("")
const fileInput = ref(null)
const scrollBox = ref(null)
const inputRef = ref(null)

const conversations = ref([])
const activeConvId = ref(null)
const searchQuery = ref("")
const renamingId = ref(null)
const renameValue = ref("")
const deleteConfirmId = ref(null)
const menuConvId = ref(null)
const menuPos = ref({ x: 0, y: 0 })
const feedback = ref({})
const dragOver = ref(false)
const attachment = ref(null)
const model = ref("")
const abortCtrl = ref(null)
const streamingMsgIndex = ref(null)
const connectedConvId = ref(null)
const closingIntentionally = ref(false)
const currentRequestId = ref(null)

const prompts = [
  "Explain a complex algorithm with code",
  "Debug my Python code",
  "Compare two programming concepts",
  "Explain a programming document",
]

let ws = null
let reconnectTimer = null

const API_BASE = import.meta.env.VITE_API_BASE || ""
const WS_URL = import.meta.env.VITE_WS_URL || ((window.location.protocol === "https:" ? "wss:" : "ws:") + "//" + window.location.host + "/ws/chat")

marked.setOptions({
  highlight(code, lang) {
    if (lang && hljs.getLanguage(lang)) return hljs.highlight(code, { language: lang }).value
    return hljs.highlightAuto(code).value
  },
  breaks: true,
})

function renderMarkdown(text) {
  try {
    let html = marked.parse(text || "")
    html = html.replace(/<pre><code(?: class="language-(\w+)")?>([\s\S]*?)<\/code><\/pre>/g, (m, lang, code) => {
      const language = lang || "text"
      return `<div class="code-wrap my-3"><div class="code-header"><span>${language}</span><button onclick="copyCodeBlock(this)">Copy</button></div><pre><code class="language-${language}">${code}</code></pre></div>`
    })
    return html
  } catch {
    return text
  }
}

window.copyCodeBlock = function (btn) {
  const pre = btn.parentElement.nextElementSibling
  const code = pre?.querySelector("code")?.innerText || ""
  navigator.clipboard?.writeText(code)
  btn.textContent = "Copied"
  setTimeout(() => (btn.textContent = "Copy"), 1500)
}

const filteredConvs = computed(() => {
  const q = searchQuery.value.toLowerCase().trim()
  if (!q) return conversations.value
  return conversations.value.filter(c =>
    (c.title || "").toLowerCase().includes(q) || (c.preview || "").toLowerCase().includes(q)
  )
})

const pinnedConvs = computed(() => filteredConvs.value.filter(c => c.pinned))
const groupedConvs = computed(() => {
  const now = Date.now()
  const day = 86400000
  const regular = filteredConvs.value.filter(c => !c.pinned)
  const groups = { Today: [], "Previous 7 Days": [], Older: [] }
  for (const c of regular) {
    const age = now - (c.updated_at * 1000)
    if (age < day) groups.Today.push(c)
    else if (age < 7 * day) groups["Previous 7 Days"].push(c)
    else groups.Older.push(c)
  }
  return Object.entries(groups).map(([label, items]) => ({ label, items }))
})

const activeTitle = computed(() => {
  const c = conversations.value.find(x => x.id === activeConvId.value)
  return c ? c.title : "New conversation"
})

const isPinned = (id) => conversations.value.find(c => c.id === id)?.pinned

async function loadConversations() {
  try {
    const res = await fetch(API_BASE + "/conversations?search=" + encodeURIComponent(searchQuery.value))
    if (!res.ok) throw new Error("Could not load conversations")
    const data = await res.json()
    conversations.value = data.conversations || []
  } catch (e) {
    error.value = e.message || "Could not load conversations"
  }
}

async function loadDocuments() {
  try {
    const res = await fetch(API_BASE + "/documents")
    let data
    try {
      data = await res.json()
    } catch {
      throw new Error(`Document API returned invalid JSON (HTTP ${res.status})`)
    }
    if (!res.ok) {
      const detail = typeof data.detail === "string" ? `: ${data.detail}` : ""
      throw new Error(`Could not load uploaded documents (HTTP ${res.status})${detail}`)
    }
    if (!Array.isArray(data.documents)) {
      throw new Error("Document API response is missing the documents list")
    }
    if (data.documents.some(d =>
      !d || typeof d.id !== "string" || typeof d.name !== "string" ||
      typeof d.status !== "string"
    )) {
      throw new Error("Document API returned invalid document metadata")
    }
    docs.value = data.documents
    documentLoadError.value = ""
    return true
  } catch (e) {
    documentLoadError.value = e.message || "Could not load uploaded documents"
    return false
  }
}

async function newChat() {
  try {
    const res = await fetch(API_BASE + "/conversations", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({}) })
    if (!res.ok) throw new Error("Could not create conversation")
    const conv = await res.json()
    conversations.value.unshift(conv)
    activeConvId.value = conv.id
    window.localStorage.setItem("devassist.activeConversation", conv.id)
    messages.value = []
    streamingMsgIndex.value = null
    currentRequestId.value = null
    error.value = ""
  } catch (e) {
    error.value = e.message || "Could not create conversation"
    return
  }
  await nextTick()
  inputRef.value?.focus()
}

async function selectConversation(id) {
  menuConvId.value = null
  streamingMsgIndex.value = null
  currentRequestId.value = null
  try {
    const res = await fetch(API_BASE + "/conversations/" + id)
    if (!res.ok) throw new Error("Could not load conversation")
    const conv = await res.json()
    activeConvId.value = id
    window.localStorage.setItem("devassist.activeConversation", id)
    messages.value = (conv.messages || []).map(m => ({ role: m.role, content: m.content }))
  } catch (e) {
    error.value = e.message || "Could not load conversation"
  }
  scrollToBottom()
}

async function togglePin(id) {
  const c = conversations.value.find(x => x.id === id)
  if (!c) return
  const newPinned = !c.pinned
  c.pinned = newPinned
  menuConvId.value = null
  try {
    await fetch(API_BASE + "/conversations/" + id, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ pinned: newPinned }) })
    await loadConversations()
  } catch {}
}

function openMenu(id, ev) {
  const rect = ev.target.getBoundingClientRect()
  menuPos.value = { x: Math.min(rect.right, window.innerWidth - 180), y: rect.bottom + 4 }
  menuConvId.value = id
}

function startRename(id) {
  const c = conversations.value.find(x => x.id === id)
  renamingId.value = id
  renameValue.value = c ? c.title : ""
  menuConvId.value = null
}

async function saveRename() {
  const id = renamingId.value
  const title = renameValue.value.trim()
  if (!id || !title) { renamingId.value = null; return }
  const c = conversations.value.find(x => x.id === id)
  if (c) c.title = title
  renamingId.value = null
  try {
    await fetch(API_BASE + "/conversations/" + id, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ title }) })
    await loadConversations()
  } catch {}
}

function confirmDelete(id) {
  deleteConfirmId.value = id
  menuConvId.value = null
}

async function deleteConversation(id) {
  conversations.value = conversations.value.filter(c => c.id !== id)
  if (activeConvId.value === id) {
    activeConvId.value = null
    window.localStorage.removeItem("devassist.activeConversation")
    messages.value = []
  }
  deleteConfirmId.value = null
  try {
    await fetch(API_BASE + "/conversations/" + id, { method: "DELETE" })
    await loadConversations()
  } catch {}
}

function connect() {
  try {
    const url = activeConvId.value ? WS_URL + "?conversation_id=" + activeConvId.value : WS_URL
    ws = new WebSocket(url)
    ws.onopen = () => { connected.value = true; connectedConvId.value = activeConvId.value }
    ws.onclose = () => {
      if (closingIntentionally.value) {
        closingIntentionally.value = false
        connected.value = false
        connectedConvId.value = null
        return
      }
      connected.value = false
      connectedConvId.value = null
      currentRequestId.value = null
      if (generating.value) {
        generating.value = false
        streamingMsgIndex.value = null
        error.value = error.value || "Connection closed. Please try again."
      }
      scheduleReconnect()
    }
    ws.onerror = () => { connected.value = false }
    ws.onmessage = (ev) => {
      if (ev.target !== ws) return
      let payload
      try { payload = JSON.parse(ev.data) } catch { return }
      if (payload.request_id && currentRequestId.value && payload.request_id !== currentRequestId.value) return
      if (!generating.value && payload.status === "streaming") return
      if (payload.status === "streaming" && payload.token) {
        if (streamingMsgIndex.value === null || !messages.value[streamingMsgIndex.value] || messages.value[streamingMsgIndex.value].role !== "assistant") {
          messages.value.push({ role: "assistant", content: "" })
          streamingMsgIndex.value = messages.value.length - 1
        }
        const idx = streamingMsgIndex.value
        if (idx !== null && messages.value[idx]) {
          messages.value[idx].content += payload.token
          scrollToBottom()
        }
      } else if (payload.status === "done") {
        generating.value = false
        streamingMsgIndex.value = null
        currentRequestId.value = null
        scrollToBottom()
        loadConversations()
      } else if (payload.status === "error") {
        generating.value = false
        streamingMsgIndex.value = null
        currentRequestId.value = null
        error.value = payload.message || payload.error || "AI service error. Please try again."
      }
    }
  } catch (e) {
    connected.value = false
    scheduleReconnect()
  }
}

function scheduleReconnect() {
  if (reconnectTimer) return
  reconnectTimer = setTimeout(() => { reconnectTimer = null; connect() }, 3000)
}

function scrollToBottom() {
  nextTick(() => {
    if (scrollBox.value) scrollBox.value.scrollTop = scrollBox.value.scrollHeight
  })
}

function autoGrow() {
  const el = inputRef.value
  if (!el) return
  el.style.height = "auto"
  el.style.height = Math.min(el.scrollHeight, 160) + "px"
}

async function sendMessage() {
  const text = input.value.trim()
  if ((!text && !attachment.value) || generating.value) return
  error.value = ""
  let fullText = text
  if (attachment.value) {
    fullText = text + (text ? "\n\n" : "") + "[Attached: " + attachment.value.name + "]"
  }
  if (!activeConvId.value) {
    await newChat()
    if (!activeConvId.value) return
  }
  streamingMsgIndex.value = null
  const rid = (crypto.randomUUID && crypto.randomUUID()) || ("r" + Date.now() + Math.random())
  currentRequestId.value = rid
  messages.value.push({ role: "user", content: fullText })
  input.value = ""
  if (inputRef.value) inputRef.value.style.height = "auto"
  attachment.value = null
  generating.value = true
  scrollToBottom()
  // reconnect if conversation changed
  if (ws && ws.readyState === WebSocket.OPEN && connectedConvId.value !== activeConvId.value) {
    closingIntentionally.value = true
    try { ws.close() } catch {}
    ws = null
  }
  if (!ws || ws.readyState !== WebSocket.OPEN) {
    connect()
    setTimeout(() => sendWs(fullText), 600)
    return
  }
  sendWs(fullText)
}

function sendWs(text) {
  try {
    ws.send(JSON.stringify({ message: text, request_id: currentRequestId.value }))
  } catch (e) {
    generating.value = false
    error.value = "Failed to send message"
  }
}

function sendPrompt(p) {
  input.value = p
  sendMessage()
}

function handleEnter(e) {
  if (e.shiftKey) return
  e.preventDefault()
  sendMessage()
}

async function handleUpload(e) {
  const file = e.target.files?.[0]
  if (!file) return
  await uploadFile(file)
  if (fileInput.value) fileInput.value.value = ""
}

async function handleDrop(e) {
  dragOver.value = false
  const file = e.dataTransfer?.files?.[0]
  if (!file) return
  await uploadFile(file)
}

async function uploadFile(file) {
  uploadStatus.value = "Uploading " + file.name + "..."
  error.value = ""
  const form = new FormData()
  form.append("file", file)
  try {
    const res = await fetch(API_BASE + "/upload", { method: "POST", body: form })
    const data = await res.json()
    if (!res.ok) throw new Error(data.detail || data.error || "Upload failed")
    if (!await loadDocuments()) throw new Error(documentLoadError.value)
    uploadStatus.value = `Uploaded ${data.filename} (${data.chunks_processed} chunks)`
    setTimeout(() => (uploadStatus.value = ""), 4000)
  } catch (err) {
    error.value = err.message
    uploadStatus.value = ""
  }
}

function removeDoc(id) {
  docs.value = docs.value.filter(d => d.id !== id)
}

function stopGeneration() {
  generating.value = false
  streamingMsgIndex.value = null
  currentRequestId.value = null
  try { ws?.close() } catch {}
  ws = null
  scheduleReconnect()
}

function copyText(t) {
  navigator.clipboard?.writeText(t)
}

function setFeedback(idx, kind) {
  feedback.value[idx] = feedback.value[idx] === kind ? null : kind
}

function regenerateLast() {
  let lastUser = null
  for (let i = messages.value.length - 1; i >= 0; i--) {
    if (messages.value[i].role === "user") { lastUser = messages.value[i].content; break }
  }
  if (!lastUser) return
  if (messages.value.length && messages.value[messages.value.length-1].role === "assistant") {
    messages.value.pop()
  }
  input.value = lastUser
  sendMessage()
}

function retryLast() {
  error.value = ""
  let lastUser = null
  for (let i = messages.value.length - 1; i >= 0; i--) {
    if (messages.value[i].role === "user") { lastUser = messages.value[i].content; break }
  }
  if (lastUser) {
    input.value = lastUser
    sendMessage()
  }
}

function formatSize(b) {
  if (b < 1024) return b + " B"
  if (b < 1024*1024) return (b/1024).toFixed(1) + " KB"
  return (b/1024/1024).toFixed(1) + " MB"
}

function onKey(e) {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
    e.preventDefault()
    newChat()
  }
  if (e.key === "/" && document.activeElement?.tagName !== "TEXTAREA" && document.activeElement?.tagName !== "INPUT") {
    e.preventDefault()
    inputRef.value?.focus()
  }
}

onMounted(async () => {
  await Promise.all([loadConversations(), loadDocuments()])
  const savedId = window.localStorage.getItem("devassist.activeConversation")
  const selected = conversations.value.find(c => c.id === savedId) || conversations.value[0]
  if (selected) await selectConversation(selected.id)
  connect()
  window.addEventListener("keydown", onKey)
})

onBeforeUnmount(() => {
  window.removeEventListener("keydown", onKey)
  try { ws?.close() } catch {}
})
</script>

<style scoped>
.code-wrap { border: 1px solid #E4E2D8; border-radius: 8px; overflow: hidden; }
</style>
