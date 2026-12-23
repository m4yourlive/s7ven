
"use strict";

/* =========================================
   CONSTANTS
========================================= */

const MAX_MESSAGE_LENGTH = 4000;
const MAX_COMPOSER_HEIGHT = 150;
const CHARACTER_WARNING_THRESHOLD = 0.9;
const APPROVAL_POLL_INTERVAL = 1000;
const CONVERSATION_LIMIT = 100;

/* =========================================
   DOM ELEMENTS
========================================= */

const messageInput = document.getElementById("message-input");
const sendButton = document.getElementById("send-button");
const messageForm = document.getElementById("message-form");
const conversation = document.getElementById("conversation");
const systemStatus = document.querySelector(".system-status");

const characterCounter = document.getElementById("character-counter");

const navigationItems = document.querySelectorAll("[data-nav-target]");
const pages = document.querySelectorAll("[data-page]");

const settingsNavigationItems = document.querySelectorAll(
    "[data-settings-target]"
);
const settingsSections = document.querySelectorAll(
    "[data-settings-section]"
);

const topbarTitle = document.querySelector(".topbar-title");
const topbarOverline = document.querySelector(".topbar-overline");

const voiceButton = document.getElementById("voice-button");
const voiceStatus = document.getElementById("voice-status");

/* Conversations page */

const conversationNewButton = document.getElementById(
    "conversation-new"
);
const conversationSearchInput = document.getElementById(
    "conversation-search"
);
const conversationList = document.getElementById(
    "conversation-list"
);
const conversationListCount = document.getElementById(
    "conversation-list-count"
);
const conversationEmptyState = document.getElementById(
    "conversation-empty-state"
);

const activeConversationTitle = document.getElementById(
    "active-conversation-title"
);
const conversationRenameButton = document.getElementById(
    "conversation-rename"
);
const conversationDeleteButton = document.getElementById(
    "conversation-delete"
);
const conversationHistory = document.getElementById(
    "conversation-history"
);

const historyMessageForm = document.getElementById(
    "history-message-form"
);
const historyMessageInput = document.getElementById(
    "history-message-input"
);
const historySendButton = document.getElementById(
    "history-send-button"
);
const historyCharacterCounter = document.getElementById(
    "history-character-counter"
);

/* =========================================
   APPLICATION STATE
========================================= */

let bridgeReady = false;
let isProcessing = false;
let bridgeInitializationPromise = null;

let homeConversationId = null;

let activeConversationId = null;
let activeConversationTitleValue = "New Conversation";
let conversations = [];
let isConversationLoading = false;
let isHistoryProcessing = false;

let mediaRecorder = null;
let audioStream = null;
let audioChunks = [];
let isRecording = false;
let isVoiceProcessing = false;
let currentVoiceAudio = null;

/* =========================================
   TOOL APPROVAL STATE
========================================= */

let approvalPollTimer = null;
let approvalPollInProgress = false;
let approvalResolutionInProgress = false;
let activeApprovalRequestId = null;
let lastApprovalPollError = null;

/* =========================================
   SHARED HELPERS
========================================= */

function getBridgeAPI() {
    return window.pywebview?.api || null;
}

function setElementText(element, value) {
    if (element) {
        element.textContent = String(value ?? "");
    }
}

function showError(error, fallback = "An unexpected error occurred.") {
    const message = error?.message || fallback;
    console.error(message, error);
    return message;
}

function formatConversationDate(value) {
    if (!value) {
        return "";
    }

    const date = new Date(value);

    if (Number.isNaN(date.getTime())) {
        return "";
    }

    return new Intl.DateTimeFormat(undefined, {
        dateStyle: "medium",
        timeStyle: "short",
    }).format(date);
}

/* =========================================
   PAGE NAVIGATION
========================================= */

function setActivePage(target) {
    const selectedPage = Array.from(pages).find(
        (page) => page.dataset.page === target
    );

    if (!selectedPage) {
        return false;
    }

    pages.forEach((page) => {
        const isActive = page === selectedPage;

        page.hidden = !isActive;
        page.setAttribute("aria-hidden", String(!isActive));
    });

    if (topbarOverline) {
        topbarOverline.textContent = target === "settings"
            ? "PREFERENCES"
            : "WORKSPACE";
    }

    return true;
}

function setActiveNavigation(target) {
    const selectedItem = Array.from(navigationItems).find(
        (item) => item.dataset.navTarget === target
    );

    if (!selectedItem || !setActivePage(target)) {
        return false;
    }

    navigationItems.forEach((item) => {
        const isActive = item === selectedItem;

        item.classList.toggle("active", isActive);

        if (isActive) {
            item.setAttribute("aria-current", "page");
        } else {
            item.removeAttribute("aria-current");
        }
    });

    if (topbarTitle) {
        const label = selectedItem.querySelector(".nav-label");

        if (label) {
            topbarTitle.textContent = label.textContent.trim();
        }
    }

    if (target === "conversations" && bridgeReady) {
        loadConversations();
    }

    return true;
}

function initializeNavigation() {
    navigationItems.forEach((item) => {
        item.addEventListener("click", (event) => {
            event.preventDefault();

            const target = item.dataset.navTarget;

            if (target) {
                setActiveNavigation(target);
            }
        });
    });

    const initialActiveItem = document.querySelector(
        "[data-nav-target].active"
    );

    if (initialActiveItem) {
        setActiveNavigation(initialActiveItem.dataset.navTarget);
    }
}

/* =========================================
   SETTINGS CATEGORY NAVIGATION
========================================= */

function setActiveSettingsSection(target) {
    const selectedItem = Array.from(settingsNavigationItems).find(
        (item) => item.dataset.settingsTarget === target
    );

    const selectedSection = Array.from(settingsSections).find(
        (section) => section.dataset.settingsSection === target
    );

    if (!selectedItem || !selectedSection) {
        return;
    }

    settingsNavigationItems.forEach((item) => {
        const isActive = item === selectedItem;

        item.classList.toggle("active", isActive);
        item.setAttribute(
            "aria-current",
            isActive ? "true" : "false"
        );
    });

    settingsSections.forEach((section) => {
        const isActive = section === selectedSection;

        section.hidden = !isActive;
        section.setAttribute("aria-hidden", String(!isActive));
    });
}

function initializeSettingsNavigation() {
    settingsNavigationItems.forEach((item) => {
        item.addEventListener("click", (event) => {
            event.preventDefault();

            const target = item.dataset.settingsTarget;

            if (target) {
                setActiveSettingsSection(target);
            }
        });
    });

    const initialActiveItem = document.querySelector(
        "[data-settings-target].active"
    );

    if (initialActiveItem) {
        setActiveSettingsSection(
            initialActiveItem.dataset.settingsTarget
        );
    }
}

/* =========================================
   MEMORY SEARCH & CATEGORY FILTERING
========================================= */

const memoryList = document.getElementById("memory-list");
const memorySearchInput = document.getElementById("memory-search");

const memoryCategoryButtons = document.querySelectorAll(
    "[data-memory-filter]"
);

const memoryCount = document.querySelector("[data-memory-count]");
const memoryTotalStat = document.querySelector(
    '[data-memory-stat="total"]'
);
const memoryEmptyState = document.getElementById("memory-empty-state");

const memoryEmptyTitle = memoryEmptyState?.querySelector("h3");
const memoryEmptyDescription = memoryEmptyState?.querySelector("p");

let activeMemoryCategory = "all";
let memorySearchQuery = "";

const DEFAULT_MEMORY_EMPTY_STATE = {
    title: "NO MEMORIES FOUND",
    description:
        "Your stored memories will appear here once S7VEN starts remembering information.",
};

const FILTERED_MEMORY_EMPTY_STATE = {
    title: "NO MATCHING MEMORIES",
    description:
        "Try another search term or select a different category.",
};

function getMemoryCards() {
    if (!memoryList) {
        return [];
    }

    return Array.from(
        memoryList.querySelectorAll(".memory-card")
    );
}

function updateMemoryCategoryNavigation() {
    memoryCategoryButtons.forEach((button) => {
        const isActive = (
            button.dataset.memoryFilter === activeMemoryCategory
        );

        button.classList.toggle("active", isActive);
        button.setAttribute("aria-pressed", String(isActive));
    });
}

function updateMemoryEmptyState(total, visible) {
    if (!memoryEmptyState) {
        return;
    }

    const hasNoRecords = total === 0;
    const hasNoMatches = total > 0 && visible === 0;

    memoryEmptyState.hidden = !(
        hasNoRecords || hasNoMatches
    );

    if (!memoryEmptyState.hidden) {
        const emptyContent = hasNoRecords
            ? DEFAULT_MEMORY_EMPTY_STATE
            : FILTERED_MEMORY_EMPTY_STATE;

        setElementText(memoryEmptyTitle, emptyContent.title);
        setElementText(
            memoryEmptyDescription,
            emptyContent.description
        );
    }
}

function updateMemoryCounters(total, visible) {
    setElementText(memoryTotalStat, total);

    if (memoryCount) {
        memoryCount.textContent = (
            `${visible} ${visible === 1 ? "RECORD" : "RECORDS"}`
        );
    }
}

function filterMemoryCards() {
    const cards = getMemoryCards();

    const normalizedQuery = memorySearchQuery
        .trim()
        .toLowerCase();

    let visibleCount = 0;

    cards.forEach((card) => {
        const category = (
            card.dataset.memoryCategory || ""
        ).toLowerCase();

        const searchableContent = (
            card.textContent || ""
        ).toLowerCase();

        const matchesCategory = (
            activeMemoryCategory === "all" ||
            category === activeMemoryCategory
        );

        const matchesSearch = (
            !normalizedQuery ||
            searchableContent.includes(normalizedQuery)
        );

        const isVisible = matchesCategory && matchesSearch;

        card.hidden = !isVisible;

        if (isVisible) {
            visibleCount += 1;
        }
    });

    updateMemoryCategoryNavigation();
    updateMemoryCounters(cards.length, visibleCount);
    updateMemoryEmptyState(cards.length, visibleCount);

    return {
        total: cards.length,
        visible: visibleCount,
    };
}

function initializeMemorySearch() {
    if (!memorySearchInput) {
        return;
    }

    memorySearchInput.addEventListener("input", () => {
        memorySearchQuery = memorySearchInput.value;
        filterMemoryCards();
    });
}

function initializeMemoryFilters() {
    memoryCategoryButtons.forEach((button) => {
        button.addEventListener("click", () => {
            const category = button.dataset.memoryFilter;

            if (!category) {
                return;
            }

            activeMemoryCategory = category;
            filterMemoryCards();
        });
    });
}

function initializeMemoryInterface() {
    initializeMemorySearch();
    initializeMemoryFilters();
    filterMemoryCards();
}

function refreshMemoryInterface() {
    return filterMemoryCards();
}

/* =========================================
   SYSTEM STATUS
========================================= */

function updateSystemStatus(status) {
    if (!systemStatus) {
        return;
    }

    const statusText = systemStatus.lastElementChild;

    if (statusText) {
        statusText.textContent = status;
    }
}

/* =========================================
   HOME MESSAGE COMPOSER
========================================= */

function updateCharacterCounter() {
    if (!messageInput || !characterCounter) {
        return;
    }

    const length = messageInput.value.length;
    const percentage = length / MAX_MESSAGE_LENGTH;

    characterCounter.textContent = (
        `${length} / ${MAX_MESSAGE_LENGTH}`
    );

    characterCounter.classList.toggle(
        "near-limit",
        percentage >= CHARACTER_WARNING_THRESHOLD
    );
}

function resizeMessageInput() {
    if (!messageInput) {
        return;
    }

    messageInput.style.height = "auto";

    const nextHeight = Math.min(
        messageInput.scrollHeight,
        MAX_COMPOSER_HEIGHT
    );

    messageInput.style.height = `${nextHeight}px`;
}

function updateComposer() {
    if (!messageInput || !sendButton) {
        return;
    }

    const message = messageInput.value;
    const hasMessage = message.trim().length > 0;

    const canSend = (
        hasMessage &&
        message.length <= MAX_MESSAGE_LENGTH &&
        bridgeReady &&
        !isProcessing
    );

    sendButton.disabled = !canSend;

    updateCharacterCounter();
    resizeMessageInput();
}

function setComposerProcessing(processing) {
    isProcessing = processing;

    if (!messageInput || !sendButton) {
        return;
    }

    messageInput.disabled = processing;

    sendButton.classList.toggle("is-loading", processing);
    sendButton.setAttribute("aria-busy", String(processing));
    sendButton.setAttribute(
        "aria-label",
        processing ? "S7VEN is responding" : "Send message"
    );

    const icon = sendButton.querySelector(".send-button-icon");

    if (icon) {
        icon.textContent = processing ? "..." : "↑";
    }

    updateComposer();
}

/* =========================================
   HOME CONVERSATION DISPLAY
========================================= */

function removeEmptyState() {
    if (!conversation) {
        return;
    }

    const emptyState = conversation.querySelector(".empty-state");

    if (emptyState) {
        emptyState.remove();
    }

    conversation.classList.add("conversation-has-messages");
}

function scrollConversationToBottom() {
    if (conversation) {
        conversation.scrollTop = conversation.scrollHeight;
    }
}

function appendMessage(content, sender) {
    if (!conversation) {
        return null;
    }

    const normalizedSender = sender === "user"
        ? "user"
        : "assistant";

    removeEmptyState();

    const messageElement = document.createElement("article");
    const labelElement = document.createElement("span");
    const contentElement = document.createElement("p");

    messageElement.className = (
        `message message-${normalizedSender}`
    );

    messageElement.dataset.sender = normalizedSender;

    messageElement.setAttribute(
        "aria-label",
        normalizedSender === "user"
            ? "Your message"
            : "S7VEN response"
    );

    labelElement.className = "message-label";
    labelElement.textContent = normalizedSender === "user"
        ? "YOU"
        : "S7VEN";

    contentElement.className = "message-content";
    contentElement.textContent = String(content);

    messageElement.append(labelElement, contentElement);
    conversation.appendChild(messageElement);

    scrollConversationToBottom();

    return messageElement;
}

/* =========================================
   CONVERSATIONS: DISPLAY
========================================= */

function setConversationEmptyState(message, visible = true) {
    if (!conversationEmptyState) {
        return;
    }

    conversationEmptyState.hidden = !visible;

    const description = conversationEmptyState.querySelector("p");

    if (description && message) {
        description.textContent = message;
    }
}

function setHistoryComposerEnabled(enabled) {
    if (historyMessageInput) {
        historyMessageInput.disabled = !enabled;
    }

    if (historySendButton) {
        historySendButton.disabled = !enabled;
    }
}

function updateHistoryComposer() {
    if (!historyMessageInput || !historySendButton) {
        return;
    }

    const length = historyMessageInput.value.length;
    const hasMessage = historyMessageInput.value.trim().length > 0;

    if (historyCharacterCounter) {
        historyCharacterCounter.textContent = (
            `${length} / ${MAX_MESSAGE_LENGTH}`
        );

        historyCharacterCounter.classList.toggle(
            "near-limit",
            length / MAX_MESSAGE_LENGTH >= CHARACTER_WARNING_THRESHOLD
        );
    }

    historySendButton.disabled = (
        !bridgeReady ||
        !hasMessage ||
        length > MAX_MESSAGE_LENGTH ||
        isHistoryProcessing ||
        isConversationLoading
    );
}

function setHistoryProcessing(processing) {
    isHistoryProcessing = processing;

    if (historyMessageInput) {
        historyMessageInput.disabled = processing;
    }

    if (historySendButton) {
        historySendButton.classList.toggle("is-loading", processing);
        historySendButton.setAttribute(
            "aria-busy",
            String(processing)
        );

        const icon = historySendButton.querySelector(
            ".send-button-icon"
        );

        if (icon) {
            icon.textContent = processing ? "..." : "↑";
        }
    }

    updateHistoryComposer();
}

function clearConversationHistory() {
    if (!conversationHistory) {
        return;
    }

    conversationHistory.replaceChildren();
}

function appendHistoryMessage(message) {
    if (!conversationHistory || !message) {
        return null;
    }

    const role = String(message.role || "assistant").toLowerCase();
    const isUser = role === "user";

    const article = document.createElement("article");
    const roleElement = document.createElement("span");
    const contentElement = document.createElement("p");

    article.className = (
        `conversation-message conversation-message-${isUser ? "user" : "assistant"}`
    );

    article.dataset.role = isUser ? "user" : "assistant";

    roleElement.className = "conversation-message-role";
    roleElement.textContent = isUser ? "YOU" : "S7VEN";

    contentElement.className = "conversation-message-content";
    contentElement.textContent = String(message.content ?? "");

    article.append(roleElement, contentElement);

    if (message.created_at) {
        article.title = formatConversationDate(message.created_at);
    }

    conversationHistory.appendChild(article);

    return article;
}

function renderConversationHistory(messages) {
    clearConversationHistory();

    if (!Array.isArray(messages) || messages.length === 0) {
        const empty = document.createElement("p");
        empty.className = "conversation-empty-history";
        empty.textContent = "No messages in this conversation yet.";
        conversationHistory?.appendChild(empty);
        return;
    }

    messages.forEach(appendHistoryMessage);

    if (conversationHistory) {
        conversationHistory.scrollTop = conversationHistory.scrollHeight;
    }
}

/* =========================================
   CONVERSATIONS: LIST
========================================= */

function getFilteredConversations() {
    const query = (
        conversationSearchInput?.value || ""
    ).trim().toLowerCase();

    if (!query) {
        return conversations;
    }

    return conversations.filter((item) => {
        const title = String(item.title || "").toLowerCase();
        const description = String(
            item.description || ""
        ).toLowerCase();

        return (
            title.includes(query) ||
            description.includes(query)
        );
    });
}

function renderConversationList() {
    if (!conversationList) {
        return;
    }

    conversationList.replaceChildren();

    const filtered = getFilteredConversations();

    if (conversationListCount) {
        conversationListCount.textContent = String(filtered.length);
    }

    if (conversationEmptyState) {
        conversationEmptyState.hidden = filtered.length > 0;

        const emptyTitle = conversationEmptyState.querySelector("h3");
        const emptyDescription = conversationEmptyState.querySelector("p");

        if (filtered.length === 0) {
            if (emptyTitle) {
                emptyTitle.textContent = conversations.length
                    ? "NO MATCHING CONVERSATIONS"
                    : "NO CONVERSATIONS YET";
            }

            if (emptyDescription) {
                emptyDescription.textContent = conversations.length
                    ? "Try another search term."
                    : "Start a new conversation to see it here.";
            }
        }
    }

    filtered.forEach((item) => {
        const button = document.createElement("button");
        const title = document.createElement("span");
        const date = document.createElement("span");

        button.type = "button";
        button.className = "conversation-list-item";
        button.dataset.conversationId = String(item.id);

        if (item.id === activeConversationId) {
            button.classList.add("active");
            button.setAttribute("aria-current", "true");
        }

        title.className = "conversation-list-item-title";
        title.textContent = String(item.title || "Untitled Conversation");

        date.className = "conversation-list-item-date";
        date.textContent = formatConversationDate(
            item.updated_at || item.created_at
        );

        button.append(title, date);

        button.addEventListener("click", () => {
            openConversation(item.id);
        });

        conversationList.appendChild(button);
    });
}

function updateConversationHeader(title, hasConversation) {
    activeConversationTitleValue = title || "New Conversation";

    setElementText(
        activeConversationTitle,
        activeConversationTitleValue
    );

    if (conversationRenameButton) {
        conversationRenameButton.disabled = !hasConversation;
    }

    if (conversationDeleteButton) {
        conversationDeleteButton.disabled = !hasConversation;
    }
}

function setConversationSelection(id) {
    if (!conversationList) {
        return;
    }

    conversationList.querySelectorAll(
        ".conversation-list-item"
    ).forEach((item) => {
        const isActive = item.dataset.conversationId === String(id);

        item.classList.toggle("active", isActive);

        if (isActive) {
            item.setAttribute("aria-current", "true");
        } else {
            item.removeAttribute("aria-current");
        }
    });
}

/* =========================================
   CONVERSATIONS: LOAD AND OPEN
========================================= */

async function loadConversations() {
    if (!bridgeReady || !conversationList) {
        return false;
    }

    const api = getBridgeAPI();

    if (!api || typeof api.list_conversations !== "function") {
        console.error("Conversation list API is unavailable.");
        setConversationEmptyState(
            "Conversation service is unavailable.",
            true
        );
        return false;
    }

    try {
        const result = await api.list_conversations(
            CONVERSATION_LIMIT,
            0
        );

        if (!result?.success) {
            throw new Error(
                result?.error || "Unable to load conversations."
            );
        }

        conversations = Array.isArray(result.conversations)
            ? result.conversations
            : [];

        renderConversationList();

        return true;
    } catch (error) {
        showError(error, "Unable to load conversations.");
        setConversationEmptyState(
            "Unable to load conversations. Please try again.",
            true
        );
        return false;
    }
}

async function openConversation(conversationId) {
    if (
        !bridgeReady ||
        !conversationId ||
        isConversationLoading
    ) {
        return false;
    }

    const api = getBridgeAPI();

    if (!api || typeof api.get_conversation !== "function") {
        console.error("Conversation detail API is unavailable.");
        return false;
    }

    isConversationLoading = true;
    setHistoryComposerEnabled(false);
    updateHistoryComposer();
    updateSystemStatus("LOADING CONVERSATION...");

    try {
        const result = await api.get_conversation(
            String(conversationId),
            500,
            0
        );

        if (!result?.success || !result.conversation) {
            throw new Error(
                result?.error || "Unable to open conversation."
            );
        }

        activeConversationId = String(result.conversation.id);
        updateConversationHeader(
            result.conversation.title,
            true
        );

        renderConversationHistory(result.messages);
        setConversationSelection(activeConversationId);

        setHistoryComposerEnabled(true);

        if (historyMessageInput) {
            historyMessageInput.focus();
        }

        return true;
    } catch (error) {
        showError(error, "Unable to open conversation.");
        updateSystemStatus("CONVERSATION ERROR");
        return false;
    } finally {
        isConversationLoading = false;
        setHistoryComposerEnabled(true);
        updateHistoryComposer();

        if (bridgeReady) {
            updateSystemStatus("SYSTEM READY");
        }
    }
}

/* =========================================
   CONVERSATIONS: NEW
========================================= */

function startNewConversation() {
    if (isHistoryProcessing || isConversationLoading) {
        return;
    }

    activeConversationId = null;

    updateConversationHeader("New Conversation", false);
    clearConversationHistory();

    const empty = document.createElement("p");
    empty.className = "conversation-empty-history";
    empty.textContent = (
        "Send a message to start a new conversation."
    );

    conversationHistory?.appendChild(empty);

    setConversationSelection(null);
    updateHistoryComposer();

    if (historyMessageInput) {
        historyMessageInput.value = "";
        historyMessageInput.focus();
    }

    updateSystemStatus("NEW CONVERSATION");
}

/* =========================================
   CONVERSATIONS: RENAME
========================================= */

async function renameActiveConversation() {
    if (!activeConversationId || !bridgeReady) {
        return;
    }

    const api = getBridgeAPI();

    if (!api || typeof api.rename_conversation !== "function") {
        showError(
            new Error("Rename conversation API is unavailable.")
        );
        return;
    }

    const proposedTitle = window.prompt(
        "Enter a new conversation title:",
        activeConversationTitleValue
    );

    if (proposedTitle === null) {
        return;
    }

    const newTitle = proposedTitle.trim();

    if (!newTitle) {
        window.alert("Conversation title cannot be empty.");
        return;
    }

    try {
        const result = await api.rename_conversation(
            activeConversationId,
            newTitle
        );

        if (!result?.success) {
            throw new Error(
                result?.error || "Unable to rename conversation."
            );
        }

        const updated = result.conversation;

        updateConversationHeader(
            updated?.title || newTitle,
            true
        );

        await loadConversations();
        setConversationSelection(activeConversationId);

    } catch (error) {
        window.alert(
            showError(error, "Unable to rename conversation.")
        );
    }
}

/* =========================================
   CONVERSATIONS: DELETE
========================================= */

async function deleteActiveConversation() {
    if (!activeConversationId || !bridgeReady) {
        return;
    }

    const confirmed = window.confirm(
        "Delete this conversation permanently? This action cannot be undone."
    );

    if (!confirmed) {
        return;
    }

    const api = getBridgeAPI();

    if (!api || typeof api.delete_conversation !== "function") {
        showError(
            new Error("Delete conversation API is unavailable.")
        );
        return;
    }

    const deletedId = activeConversationId;

    try {
        const result = await api.delete_conversation(deletedId);

        if (!result?.success) {
            throw new Error(
                result?.error || "Unable to delete conversation."
            );
        }

        if (homeConversationId === deletedId) {
            homeConversationId = null;
        }

        activeConversationId = null;

        updateConversationHeader("New Conversation", false);
        clearConversationHistory();

        const empty = document.createElement("p");
        empty.className = "conversation-empty-history";
        empty.textContent = (
            "Select a conversation or start a new one."
        );

        conversationHistory?.appendChild(empty);

        await loadConversations();

    } catch (error) {
        window.alert(
            showError(error, "Unable to delete conversation.")
        );
    }
}

/* =========================================
   CONVERSATIONS: SEND MESSAGE
========================================= */

async function handleHistoryMessageSubmit(event) {
    event.preventDefault();

    if (
        !historyMessageInput ||
        !bridgeReady ||
        isHistoryProcessing
    ) {
        return;
    }

    const message = historyMessageInput.value.trim();

    if (
        !message ||
        message.length > MAX_MESSAGE_LENGTH
    ) {
        return;
    }

    const api = getBridgeAPI();

    if (!api || typeof api.send_message !== "function") {
        showError(new Error("Message API is unavailable."));
        return;
    }

    historyMessageInput.value = "";
    updateHistoryComposer();

    const emptyHistory = conversationHistory?.querySelector(
        ".conversation-empty-history"
    );

    emptyHistory?.remove();

    appendHistoryMessage({
        role: "user",
        content: message,
    });

    setHistoryProcessing(true);
    updateSystemStatus("S7VEN IS THINKING...");

    try {
        const result = await api.send_message(
            message,
            activeConversationId
        );

        if (!result?.success) {
            throw new Error(
                result?.error || "Message submission failed."
            );
        }

        if (result.conversation_id) {
            activeConversationId = String(result.conversation_id);
        }

        if (result.reply) {
            appendHistoryMessage({
                role: "assistant",
                content: result.reply,
            });
        }

        if (activeConversationId) {
            updateConversationHeader(
                activeConversationTitleValue === "New Conversation"
                    ? message.slice(0, 80)
                    : activeConversationTitleValue,
                true
            );

            await loadConversations();
            setConversationSelection(activeConversationId);
        } else {
            console.warn(
                "The message was processed without a conversation ID. Persistence could not be confirmed."
            );
        }

        if (conversationHistory) {
            conversationHistory.scrollTop = (
                conversationHistory.scrollHeight
            );
        }

    } catch (error) {
        appendHistoryMessage({
            role: "assistant",
            content: "Unable to communicate with S7VEN Core.",
        });

        showError(error, "Message submission failed.");

    } finally {
        setHistoryProcessing(false);
        updateSystemStatus("SYSTEM READY");
        historyMessageInput?.focus();
    }
}

/* =========================================
   CONVERSATIONS: INITIALIZATION
========================================= */

function initializeConversationInterface() {
    conversationNewButton?.addEventListener(
        "click",
        startNewConversation
    );

    conversationSearchInput?.addEventListener(
        "input",
        renderConversationList
    );

    conversationRenameButton?.addEventListener(
        "click",
        renameActiveConversation
    );

    conversationDeleteButton?.addEventListener(
        "click",
        deleteActiveConversation
    );

    historyMessageForm?.addEventListener(
        "submit",
        handleHistoryMessageSubmit
    );

    historyMessageInput?.addEventListener(
        "input",
        updateHistoryComposer
    );

    historyMessageInput?.addEventListener(
        "keydown",
        (event) => {
            if (
                event.key === "Enter" &&
                !event.shiftKey &&
                !event.isComposing
            ) {
                event.preventDefault();

                if (
                    historyMessageForm &&
                    historySendButton &&
                    !historySendButton.disabled
                ) {
                    historyMessageForm.requestSubmit();
                }
            }
        }
    );

    updateConversationHeader("New Conversation", false);
    updateHistoryComposer();
}

/* =========================================
   PYTHON BRIDGE
========================================= */

async function initializeBridge() {
    if (bridgeInitializationPromise) {
        return bridgeInitializationPromise;
    }

    bridgeInitializationPromise = (async () => {
        try {
            const api = getBridgeAPI();

            if (
                !api ||
                typeof api.ping !== "function" ||
                typeof api.get_app_info !== "function"
            ) {
                throw new Error("Python bridge is unavailable.");
            }

            const result = await api.ping();

            if (!result?.success) {
                throw new Error("Python bridge connection failed.");
            }

            const appInfo = await api.get_app_info();

            if (!appInfo || typeof appInfo.name !== "string") {
                throw new Error(
                    "Invalid application information received."
                );
            }

            bridgeReady = true;

            updateSystemStatus(`${appInfo.name} CONNECTED`);
            updateComposer();
            updateHistoryComposer();

            initializeApprovalInterface();
            startApprovalPolling();

            if (
                document.querySelector(
                    '[data-page="conversations"]:not([hidden])'
                )
            ) {
                await loadConversations();
            }

            console.info("S7VEN Python bridge connected.");

            return true;

        } catch (error) {
            bridgeReady = false;

            updateSystemStatus("BRIDGE UNAVAILABLE");
            updateComposer();
            updateHistoryComposer();

            console.error(
                "Bridge initialization failed:",
                error
            );

            return false;

        } finally {
            bridgeInitializationPromise = null;
        }
    })();

    return bridgeInitializationPromise;
}

/* =========================================
   TOOL APPROVAL INTERFACE
========================================= */

const approvalOverlay = document.getElementById("approval-overlay");
const approvalStatus = document.getElementById("approval-status");
const approvalToolName = document.getElementById("approval-tool-name");
const approvalArguments = document.getElementById(
    "approval-arguments-content"
);
const approvalError = document.getElementById("approval-error");

const approvalApproveButton = document.getElementById(
    "approval-approve"
);
const approvalRejectButton = document.getElementById(
    "approval-reject"
);

function setApprovalError(message) {
    if (!approvalError) {
        return;
    }

    approvalError.textContent = message || "";
    approvalError.hidden = !message;
}

function setApprovalButtonsDisabled(disabled) {
    if (approvalApproveButton) {
        approvalApproveButton.disabled = disabled;
    }

    if (approvalRejectButton) {
        approvalRejectButton.disabled = disabled;
    }
}

function showApprovalDialog(request) {
    if (
        !approvalOverlay ||
        !approvalStatus ||
        !approvalToolName ||
        !approvalArguments
    ) {
        console.error(
            "Approval dialog elements are missing from index.html."
        );
        return false;
    }

    if (!request || !request.request_id) {
        return false;
    }

    activeApprovalRequestId = request.request_id;

    approvalStatus.textContent = "PENDING";
    approvalToolName.textContent = (
        request.tool_name || "Unknown tool"
    );

    try {
        approvalArguments.textContent = JSON.stringify(
            request.arguments ?? {},
            null,
            2
        );
    } catch {
        approvalArguments.textContent = (
            "Unable to display action parameters."
        );
    }

    setApprovalError(null);
    setApprovalButtonsDisabled(false);

    approvalOverlay.hidden = false;
    approvalOverlay.setAttribute("aria-hidden", "false");

    approvalApproveButton?.focus();

    return true;
}

function hideApprovalDialog() {
    if (!approvalOverlay) {
        return;
    }

    approvalOverlay.hidden = true;
    approvalOverlay.setAttribute("aria-hidden", "true");

    activeApprovalRequestId = null;
    approvalResolutionInProgress = false;

    setApprovalButtonsDisabled(false);
    setApprovalError(null);
}

function initializeApprovalInterface() {
    if (
        !approvalOverlay ||
        !approvalApproveButton ||
        !approvalRejectButton
    ) {
        console.warn(
            "Tool approval interface is unavailable. Check index.html."
        );
        return;
    }

    if (approvalOverlay.dataset.initialized === "true") {
        return;
    }

    approvalOverlay.dataset.initialized = "true";

    approvalApproveButton.addEventListener("click", () => {
        resolveActiveApproval(true);
    });

    approvalRejectButton.addEventListener("click", () => {
        resolveActiveApproval(false);
    });

    approvalOverlay.addEventListener("click", (event) => {
        if (event.target === approvalOverlay) {
            return;
        }
    });

    document.addEventListener("keydown", (event) => {
        if (
            event.key === "Escape" &&
            !approvalOverlay.hidden
        ) {
            event.preventDefault();
        }
    });
}

async function pollPendingConfirmations() {
    if (
        !bridgeReady ||
        approvalPollInProgress ||
        approvalResolutionInProgress
    ) {
        return;
    }

    const api = getBridgeAPI();

    if (
        !api ||
        typeof api.list_pending_confirmations !== "function"
    ) {
        return;
    }

    approvalPollInProgress = true;

    try {
        const result = await api.list_pending_confirmations();

        if (!result?.success) {
            throw new Error(
                result?.error ||
                "Unable to retrieve pending approvals."
            );
        }

        lastApprovalPollError = null;

        const confirmations = Array.isArray(result.confirmations)
            ? result.confirmations
            : [];

        if (!confirmations.length) {
            if (!approvalResolutionInProgress) {
                hideApprovalDialog();
            }

            return;
        }

        const activeRequest = confirmations.find(
            (request) => (
                request.request_id === activeApprovalRequestId
            )
        );

        if (activeRequest) {
            return;
        }

        showApprovalDialog(confirmations[0]);

    } catch (error) {
        const message = error?.message || String(error);

        if (lastApprovalPollError !== message) {
            console.error("Approval polling failed:", error);
            lastApprovalPollError = message;
        }

    } finally {
        approvalPollInProgress = false;
    }
}

async function resolveActiveApproval(approved) {
    if (
        !activeApprovalRequestId ||
        approvalResolutionInProgress
    ) {
        return;
    }

    const api = getBridgeAPI();

    if (!api || typeof api.resolve_confirmation !== "function") {
        setApprovalError("The approval service is unavailable.");
        return;
    }

    const requestId = activeApprovalRequestId;

    approvalResolutionInProgress = true;
    setApprovalButtonsDisabled(true);
    setApprovalError(null);

    if (approvalStatus) {
        approvalStatus.textContent = (
            approved ? "APPROVING..." : "REJECTING..."
        );
    }

    try {
        const result = await api.resolve_confirmation(
            requestId,
            approved,
            null
        );

        if (!result?.success) {
            throw new Error(
                result?.error || "Unable to submit the decision."
            );
        }

        hideApprovalDialog();
        await pollPendingConfirmations();

    } catch (error) {
        approvalResolutionInProgress = false;
        setApprovalButtonsDisabled(false);

        if (approvalStatus) {
            approvalStatus.textContent = "PENDING";
        }

        setApprovalError(
            error?.message || "Unable to submit the decision."
        );

        console.error("Approval resolution failed:", error);
    }
}

function startApprovalPolling() {
    if (approvalPollTimer !== null) {
        return;
    }

    pollPendingConfirmations();

    approvalPollTimer = window.setInterval(
        pollPendingConfirmations,
        APPROVAL_POLL_INTERVAL
    );
}

/* =========================================
   VOICE RECORDING
========================================= */

function updateVoiceStatus(status) {
    if (!voiceStatus) {
        return;
    }

    const textNode = Array.from(voiceStatus.childNodes).find(
        (node) => (
            node.nodeType === Node.TEXT_NODE &&
            node.textContent.trim()
        )
    );

    if (textNode) {
        textNode.textContent = ` ${status}`;
    }
}

function updateVoiceButton(recording) {
    if (!voiceButton) {
        return;
    }

    voiceButton.classList.toggle("is-recording", recording);
    voiceButton.setAttribute("aria-pressed", String(recording));

    voiceButton.setAttribute(
        "aria-label",
        recording ? "Stop voice recording" : "Start voice recording"
    );

    voiceButton.title = recording
        ? "Stop recording"
        : "Push to talk";
}

async function startVoiceRecording() {
    if (!bridgeReady) {
        updateVoiceStatus("Bridge unavailable");
        console.error(
            "Voice recording blocked: Python bridge is not ready."
        );
        return;
    }

    if (isProcessing || isVoiceProcessing || isRecording) {
        return;
    }

    try {
        updateVoiceStatus("Checking voice settings...");

        const api = getBridgeAPI();

        if (!api || typeof api.get_voice_settings !== "function") {
            throw new Error("Voice settings API is unavailable.");
        }

        if (!navigator.mediaDevices?.getUserMedia) {
            throw new Error("Audio recording is not supported.");
        }

        if (!window.MediaRecorder) {
            throw new Error("MediaRecorder is not supported.");
        }

        const settings = await api.get_voice_settings();

        if (!settings?.success) {
            throw new Error(
                settings?.error || "Unable to load voice settings."
            );
        }

        if (!settings.enabled || !settings.input_enabled) {
            throw new Error(
                "Voice input is disabled in settings."
            );
        }

        audioStream = await navigator.mediaDevices.getUserMedia({
            audio: true,
        });

        const mimeType = MediaRecorder.isTypeSupported(
            "audio/webm;codecs=opus"
        )
            ? "audio/webm;codecs=opus"
            : "audio/webm";

        mediaRecorder = new MediaRecorder(audioStream, { mimeType });
        audioChunks = [];

        mediaRecorder.addEventListener("dataavailable", (event) => {
            if (event.data.size > 0) {
                audioChunks.push(event.data);
            }
        });

        mediaRecorder.addEventListener(
            "stop",
            handleVoiceRecordingStop,
            { once: true }
        );

        mediaRecorder.start();

        isRecording = true;
        updateVoiceButton(true);
        updateVoiceStatus("Listening...");
        updateSystemStatus("VOICE RECORDING");

    } catch (error) {
        stopAudioStream();
        updateVoiceButton(false);
        updateVoiceStatus(error.message || "Voice error");
        updateSystemStatus("VOICE ERROR");

        console.error("Voice recording failed:", error);
    }
}

function stopAudioStream() {
    if (audioStream) {
        audioStream.getTracks().forEach((track) => track.stop());
        audioStream = null;
    }
}

function stopVoiceRecording() {
    if (!mediaRecorder || mediaRecorder.state === "inactive") {
        return;
    }

    isRecording = false;
    updateVoiceButton(false);
    updateVoiceStatus("Processing audio...");

    mediaRecorder.stop();
    stopAudioStream();
}

async function playVoiceAudio(base64Audio, audioFormat = "mp3") {
    if (!base64Audio) {
        return;
    }

    const mimeTypes = {
        mp3: "audio/mpeg",
        wav: "audio/wav",
        webm: "audio/webm",
    };

    const mimeType = mimeTypes[audioFormat];

    if (!mimeType) {
        throw new Error("Unsupported audio format.");
    }

    const binary = atob(base64Audio);
    const bytes = new Uint8Array(binary.length);

    for (let index = 0; index < binary.length; index += 1) {
        bytes[index] = binary.charCodeAt(index);
    }

    const audioBlob = new Blob([bytes], {
        type: mimeType,
    });

    const audioUrl = URL.createObjectURL(audioBlob);
    const audio = new Audio(audioUrl);

    currentVoiceAudio = audio;

    const playbackFinished = new Promise((resolve, reject) => {
        audio.addEventListener("ended", resolve, { once: true });

        audio.addEventListener(
            "error",
            () => reject(new Error("TTS playback failed.")),
            { once: true }
        );
    });

    try {
        await audio.play();
        await playbackFinished;

    } finally {
        if (currentVoiceAudio === audio) {
            currentVoiceAudio = null;
        }

        URL.revokeObjectURL(audioUrl);
    }
}

async function handleVoiceRecordingStop() {
    const recorder = mediaRecorder;
    mediaRecorder = null;

    if (!audioChunks.length || !recorder) {
        updateVoiceStatus("Voice standby");
        return;
    }

    isVoiceProcessing = true;
    updateVoiceStatus("Processing audio...");
    updateSystemStatus("PROCESSING VOICE...");

    try {
        const audioBlob = new Blob(audioChunks, {
            type: recorder.mimeType || "audio/webm",
        });

        audioChunks = [];

        const arrayBuffer = await audioBlob.arrayBuffer();
        const bytes = new Uint8Array(arrayBuffer);

        let binary = "";

        bytes.forEach((byte) => {
            binary += String.fromCharCode(byte);
        });

        const payload = btoa(binary);
        const api = getBridgeAPI();

        const result = await api.process_audio(
            payload,
            "webm",
            24000,
            homeConversationId
        );

        if (!result?.success) {
            throw new Error(
                result?.error || "Voice processing failed."
            );
        }

        if (result.transcription) {
            appendMessage(result.transcription, "user");
        }

        if (result.response) {
            appendMessage(result.response, "assistant");
        }

        if (result.audio) {
            updateVoiceStatus("Speaking...");

            await playVoiceAudio(
                result.audio,
                result.audio_format
            );
        }

        updateVoiceStatus("Voice standby");

    } catch (error) {
        updateVoiceStatus("Voice error");
        console.error("Voice processing failed:", error);

    } finally {
        isVoiceProcessing = false;
        updateSystemStatus("SYSTEM READY");
    }
}

/* =========================================
   HOME MESSAGE SUBMISSION
========================================= */

async function handleMessageSubmit(event) {
    event.preventDefault();

    if (
        !messageInput ||
        !sendButton ||
        !bridgeReady ||
        isProcessing
    ) {
        return;
    }

    const message = messageInput.value.trim();

    if (
        !message ||
        message.length > MAX_MESSAGE_LENGTH
    ) {
        return;
    }

    const api = getBridgeAPI();

    if (!api || typeof api.send_message !== "function") {
        appendMessage(
            "Message service is unavailable.",
            "assistant"
        );
        return;
    }

    messageInput.value = "";

    updateComposer();
    appendMessage(message, "user");

    setComposerProcessing(true);
    updateSystemStatus("S7VEN IS THINKING...");

    try {
        const result = await api.send_message(
            message,
            homeConversationId
        );

        if (!result?.success) {
            throw new Error(
                result?.error || "Message submission failed."
            );
        }

        if (result.conversation_id) {
            homeConversationId = String(result.conversation_id);
        }

        if (result.reply) {
            appendMessage(result.reply, "assistant");
        }

        if (!homeConversationId) {
            console.warn(
                "No conversation ID returned. Message persistence could not be confirmed."
            );
        }

    } catch (error) {
        appendMessage(
            "Unable to communicate with S7VEN Core.",
            "assistant"
        );

        showError(error, "Message bridge error.");

    } finally {
        setComposerProcessing(false);

        updateSystemStatus(
            bridgeReady ? "SYSTEM READY" : "BRIDGE UNAVAILABLE"
        );

        updateComposer();
        messageInput.focus();
    }
}

/* =========================================
   EVENT LISTENERS
========================================= */

if (messageInput) {
    messageInput.addEventListener("input", updateComposer);

    messageInput.addEventListener("keydown", (event) => {
        if (
            event.key === "Enter" &&
            !event.shiftKey &&
            !event.isComposing
        ) {
            event.preventDefault();

            if (
                messageForm &&
                sendButton &&
                !sendButton.disabled
            ) {
                messageForm.requestSubmit();
            }
        }
    });
}

if (messageForm) {
    messageForm.addEventListener(
        "submit",
        handleMessageSubmit
    );
}

if (voiceButton) {
    voiceButton.addEventListener("click", () => {
        if (isRecording) {
            stopVoiceRecording();
        } else {
            startVoiceRecording();
        }
    });
}

/* =========================================
   INITIALIZATION
========================================= */

initializeNavigation();
initializeSettingsNavigation();
initializeMemoryInterface();
initializeConversationInterface();

window.addEventListener(
    "pywebviewready",
    initializeBridge,
    { once: true }
);

if (window.pywebview?.api) {
    initializeBridge();
}

updateComposer();
updateHistoryComposer();
