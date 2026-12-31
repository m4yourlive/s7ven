
"use strict";

document.addEventListener("contextmenu", (event) => {
    event.preventDefault();
});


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
const settingsActionItems = document.querySelectorAll(
    "[data-settings-action]"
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
let isNewConversationDraft = false;
let pendingConversationTitle = null;
let conversations = [];
let conversationLoadRequestId = 0;
let conversationSearchTimeout = null;
let isConversationLoading = false;
let isHistoryProcessing = false;

let mediaRecorder = null;
let audioStream = null;
let audioChunks = [];
let isRecording = false;
let isVoiceProcessing = false;
let currentVoiceAudio = null;
let previousNetworkSample = null;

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
        const overlines = {
            settings: "PREFERENCES",
            about: "SYSTEM INFORMATION",
        };

        topbarOverline.textContent =
            overlines[target] || "WORKSPACE";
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

    if (target === "memory" && bridgeReady) {
        loadMemories();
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

    settingsActionItems.forEach((action) => {
        action.hidden = action.dataset.settingsAction !== target;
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
   SETTINGS MANAGEMENT
========================================= */

const settingsSaveButton = document.getElementById("settings-save");
const settingsResetButton = document.getElementById("settings-reset");
const settingsSaveStatus = document.getElementById("settings-save-status");
const startupSetting = document.getElementById("startup-setting");

/* AI Configuration */

const aiModeSetting = document.getElementById("ai-mode-setting");
const aiProviderSetting = document.getElementById("ai-provider-setting");
const aiModelSetting = document.getElementById("ai-model-setting");
const aiBaseUrlSetting = document.getElementById("ai-base-url-setting");
const aiApiKeySetting = document.getElementById("ai-api-key-setting");
const aiRuntimeSetting = document.getElementById("ai-runtime-setting");
const aiDiscoverModelsButton = document.getElementById(
    "ai-discover-models"
);
const aiDiscoveredModels = document.getElementById(
    "ai-discovered-models"
);
const aiDiscoveryStatus = document.getElementById(
    "ai-discovery-status"
);
const aiProviderGroup = document.getElementById("ai-provider-group");
const aiApiKeyGroup = document.getElementById("ai-api-key-group");
const aiRuntimeGroup = document.getElementById("ai-runtime-group");
const aiSettingsSaveButton = document.getElementById(
    "ai-settings-save"
);
const aiSettingsResetButton = document.getElementById(
    "ai-settings-reset"
);

const aiSettingsSaveStatus = document.getElementById(
    "ai-settings-save-status"
);


let savedSettings = null;
let isSettingsSaving = false;

function getSettingsValues() {
    return {
        launch_on_startup: Boolean(startupSetting?.checked),
    };
}

function setSettingsValues(settings) {
    if (startupSetting) {
        startupSetting.checked = Boolean(
            settings.launch_on_startup
        );
    }
}

function hasUnsavedSettings() {
    if (!savedSettings) {
        return false;
    }

    return (
        JSON.stringify(getSettingsValues()) !==
        JSON.stringify(savedSettings)
    );
}

function updateSettingsStatus(message = null) {
    if (!settingsSaveStatus) {
        return;
    }

    if (message) {
        settingsSaveStatus.textContent = message;
        return;
    }

    settingsSaveStatus.textContent = hasUnsavedSettings()
        ? "Unsaved Changes"
        : "All Changes Saved";
}

function updateSettingsButtons() {
    const unsaved = hasUnsavedSettings();

    if (settingsSaveButton) {
        settingsSaveButton.disabled = (
            !bridgeReady ||
            !unsaved ||
            isSettingsSaving
        );
    }

    if (settingsResetButton) {
        settingsResetButton.disabled = (
            !unsaved ||
            isSettingsSaving
        );
    }

    updateSettingsStatus();
}

async function loadSettings() {
    if (!bridgeReady) {
        return false;
    }

    const api = getBridgeAPI();

    if (!api || typeof api.get_settings !== "function") {
        updateSettingsStatus("Settings service unavailable.");
        return false;
    }

    try {
        const result = await api.get_settings();

        if (!result?.success) {
            throw new Error(
                result?.error || "Unable to load settings."
            );
        }

        setSettingsValues(result);

        savedSettings = getSettingsValues();

        updateSettingsButtons();

        return true;

    } catch (error) {
        showError(error, "Unable to load settings.");
        updateSettingsStatus("Failed to Load Settings.");
        return false;
    }
}

function resetSettings() {
    if (!savedSettings || isSettingsSaving) {
        return;
    }

    setSettingsValues(savedSettings);
    updateSettingsButtons();
}

async function saveSettings() {
    if (
        !bridgeReady ||
        !hasUnsavedSettings() ||
        isSettingsSaving
    ) {
        return false;
    }

    const api = getBridgeAPI();

    if (!api || typeof api.save_settings !== "function") {
        updateSettingsStatus("Settings service unavailable.");
        return false;
    }

    isSettingsSaving = true;
    updateSettingsButtons();
    updateSettingsStatus("Saving Changes...");

    try {
        const valuesToSave = getSettingsValues();
        const result = await api.save_settings(valuesToSave);

        if (!result?.success) {
            throw new Error(
                result?.error || "Unable to save settings."
            );
        }

        // Re-read persisted values. The save response is not guaranteed to
        // contain the complete settings payload.
        const persisted = await api.get_settings();

        if (!persisted?.success) {
            throw new Error(
                persisted?.error || "Settings were saved but could not be verified."
            );
        }

        setSettingsValues(persisted);
        savedSettings = getSettingsValues();

        updateSettingsButtons();
        updateSettingsStatus("Changes Saved Successfully.");

        return true;

    } catch (error) {
        showError(error, "Unable to save settings.");
        updateSettingsStatus("Failed to Save Changes.");
        return false;

    } finally {
        isSettingsSaving = false;
        updateSettingsButtons();
    }
}

function initializeSettingsInterface() {
    document.querySelectorAll(
        '#general-settings input, #general-settings select'
    ).forEach((control) => {
        control.addEventListener("input", updateSettingsButtons);
        control.addEventListener("change", updateSettingsButtons);
    });

    settingsSaveButton?.addEventListener(
        "click",
        saveSettings
    );

    settingsResetButton?.addEventListener(
        "click",
        resetSettings
    );

    updateSettingsButtons();
}

/* =========================================
   AI CONFIGURATION MANAGEMENT
========================================= */

let savedAISettings = null;
let aiSettingsDraft = null;
let isAISettingsSaving = false;
let aiSettingsLoaded = false;
let activeAIMode = "api";

const aiPersonalityFields = {
    personality_preset: ["ai-personality-preset", "default"],
    assistant_name: ["ai-assistant-name", ""],
    response_style: ["ai-response-style", "adaptive"],
    custom_instructions: ["ai-custom-instructions", ""],
};

function getAISettingsValues() {
    if (!aiSettingsDraft) {
        return null;
    }

    return {
        mode: aiModeSetting?.value || "api",
        provider: aiProviderSetting?.value || "openai",
        model: aiSettingsDraft.model,
        local_model: aiSettingsDraft.local_model,
        api_base_url: aiSettingsDraft.api_base_url,
        local_base_url: aiSettingsDraft.local_base_url,
        local_runtime: aiRuntimeSetting?.value || "ollama",
        api_key: aiApiKeySetting?.value || "",
        ...Object.fromEntries(Object.entries(aiPersonalityFields).map(([key, [id, fallback]]) =>
            [key, document.getElementById(id)?.value.trim() || fallback]
        )),
    };
}

function hasUnsavedAISettings() {
    if (!savedAISettings || !aiSettingsDraft) {
        return false;
    }

    const current = getAISettingsValues();

    return (
        current.mode !== savedAISettings.mode ||
        current.provider !== savedAISettings.provider ||
        current.model !== savedAISettings.model ||
        current.local_model !== savedAISettings.local_model ||
        current.api_base_url !== savedAISettings.api_base_url ||
        current.local_base_url !== savedAISettings.local_base_url ||
        current.local_runtime !== savedAISettings.local_runtime ||
        Object.keys(aiPersonalityFields).some((key) => current[key] !== savedAISettings[key]) ||
        Boolean(current.api_key)
    );
}

function updateAISettingsVisibility() {
    const isLocal = aiModeSetting?.value === "local";
    const isOllama = isLocal && aiRuntimeSetting?.value === "ollama";

    if (aiProviderGroup) {
        aiProviderGroup.hidden = isLocal;
    }

    if (aiApiKeyGroup) {
        aiApiKeyGroup.hidden = isLocal;
    }

    if (aiRuntimeGroup) {
        aiRuntimeGroup.hidden = !isLocal;
    }

    if (aiDiscoverModelsButton) {
        aiDiscoverModelsButton.hidden = !isOllama;
    }

    if (aiDiscoveredModels) {
        aiDiscoveredModels.hidden = true;
        aiDiscoveredModels.replaceChildren();
    }

    if (aiDiscoveryStatus) {
        aiDiscoveryStatus.hidden = true;
        aiDiscoveryStatus.textContent = "";
    }

    if (aiModelSetting) {
        aiModelSetting.value = isLocal
            ? aiSettingsDraft?.local_model || ""
            : aiSettingsDraft?.model || "";

        aiModelSetting.placeholder = isLocal
            ? "qwen3.5:4b"
            : "gpt-4o-mini";
    }

    if (aiBaseUrlSetting) {
        aiBaseUrlSetting.value = isLocal
            ? aiSettingsDraft?.local_base_url || ""
            : aiSettingsDraft?.api_base_url || "";

        aiBaseUrlSetting.placeholder = isLocal
            ? (isOllama ? "http://localhost:11434" : "http://localhost:8080")
            : "https://api.example.com/v1";
    }
}

function captureAISettingsDraft(
    mode = aiModeSetting?.value || "api"
) {
    if (!aiSettingsDraft) {
        return;
    }

    const isLocal = mode === "local";

    if (isLocal) {
        aiSettingsDraft.local_model =
            aiModelSetting?.value.trim() || "";

        aiSettingsDraft.local_base_url =
            aiBaseUrlSetting?.value.trim() || null;
    } else {
        aiSettingsDraft.model =
            aiModelSetting?.value.trim() || "";

        aiSettingsDraft.api_base_url =
            aiBaseUrlSetting?.value.trim() || null;
    }

    aiSettingsDraft.provider =
        aiProviderSetting?.value || "openai";

    aiSettingsDraft.local_runtime =
        aiRuntimeSetting?.value || "ollama";
}

function setAISettingsValues(settings) {
    aiSettingsDraft = {
        mode: settings.mode || "api",
        provider: settings.provider || "openai",
        model: settings.model || "",
        local_model: settings.local_model || "",
        api_base_url: settings.api_base_url || null,
        local_base_url: settings.local_base_url || null,
        local_runtime: settings.local_runtime || "ollama",
    };

    for (const [key, [id, fallback]] of Object.entries(aiPersonalityFields)) {
        const field = document.getElementById(id);
        aiSettingsDraft[key] = settings[key] || fallback;
        if (field) field.value = aiSettingsDraft[key];
    }

    activeAIMode = aiSettingsDraft.mode;

    if (aiModeSetting) {
        aiModeSetting.value = activeAIMode;
    }

    if (aiProviderSetting) {
        if (!Array.from(aiProviderSetting.options).some(
            (option) => option.value === aiSettingsDraft.provider
        )) {
            aiProviderSetting.add(new Option(aiSettingsDraft.provider, aiSettingsDraft.provider));
        }
        aiProviderSetting.value = aiSettingsDraft.provider;
    }

    if (aiRuntimeSetting) {
        aiRuntimeSetting.value = aiSettingsDraft.local_runtime;
    }

    if (aiApiKeySetting) {
        aiApiKeySetting.value = "";
        aiApiKeySetting.placeholder = settings.api_key_configured
            ? "API key already configured"
            : "Enter a new API key";
    }

    updateAISettingsVisibility();
    updateAISettingsButtons();
}

async function loadAISettings() {
    if (!bridgeReady) {
        return false;
    }

    const api = getBridgeAPI();

    if (!api || typeof api.get_ai_settings !== "function") {
        console.error("AI settings service unavailable.");
        return false;
    }

    try {
        const result = await api.get_ai_settings();

        if (!result?.success) {
            throw new Error(
                result?.error || "Unable to load AI settings."
            );
        }

        setAISettingsValues(result);

        savedAISettings = {
            ...aiSettingsDraft,
            api_key_configured: result.api_key_configured,
        };

        aiSettingsLoaded = true;
        updateAISettingsButtons();
        await loadModelCapabilities(api);

        return true;

    } catch (error) {
        showError(error, "Unable to load AI settings.");
        return false;
    }
}

async function saveAISettings() {
    if (
        !bridgeReady ||
        !aiSettingsLoaded ||
        !hasUnsavedAISettings() ||
        isAISettingsSaving
    ) {
        return false;
    }

    const api = getBridgeAPI();

    if (!api || typeof api.save_ai_settings !== "function") {
        console.error("AI settings save service unavailable.");
        return false;
    }

    captureAISettingsDraft();

    const values = getAISettingsValues();

    if (
        values.mode === "local"
            ? !values.local_model
            : !values.model
    ) {
        showError(
            new Error("Model identifier is required."),
            "Invalid AI settings."
        );
        return false;
    }

    if (values.mode === "api" && !values.api_key &&
        (values.provider !== savedAISettings.provider ||
         values.api_base_url !== savedAISettings.api_base_url)) {
        showError(new Error("Enter an API key for the new provider or endpoint."),
                  "Invalid AI settings.");
        return false;
    }

    isAISettingsSaving = true;
    updateAISettingsButtons("SAVING AI CONFIGURATION...");

    try {
        const result = await api.save_ai_settings(values);

        if (!result?.success) {
            throw new Error(
                result?.error || "Unable to save AI settings."
            );
        }

        if (aiApiKeySetting) {
            aiApiKeySetting.value = "";
        }

        return await loadAISettings();

    } catch (error) {
        showError(error, "Unable to save AI settings.");
        return false;

    } finally {
        isAISettingsSaving = false;
        updateAISettingsButtons();
    }
}

function resetAISettings() {
    if (!savedAISettings || isAISettingsSaving) {
        return;
    }

    setAISettingsValues(savedAISettings);

    if (aiApiKeySetting) {
        aiApiKeySetting.value = "";
    }
}

async function discoverLocalModels() {
    const api = getBridgeAPI();

    if (
        !bridgeReady ||
        !api ||
        typeof api.discover_local_models !== "function" ||
        !aiDiscoverModelsButton ||
        !aiDiscoveryStatus ||
        !aiDiscoveredModels
    ) {
        if (aiDiscoveryStatus) {
            aiDiscoveryStatus.hidden = false;
            aiDiscoveryStatus.textContent = "Model discovery is unavailable.";
        }
        return;
    }

    aiDiscoverModelsButton.disabled = true;
    aiDiscoveryStatus.hidden = false;
    aiDiscoveryStatus.textContent = "Discovering local models...";

    try {
        const endpoint = aiSettingsDraft?.local_base_url;
        const result = await api.discover_local_models({
            local_runtime: aiRuntimeSetting?.value,
            local_base_url: endpoint,
        });
        if (aiModeSetting?.value !== "local" || aiRuntimeSetting?.value !== "ollama" ||
            aiSettingsDraft?.local_base_url !== endpoint) {
            return;
        }

        aiDiscoveredModels.replaceChildren();
        aiDiscoveredModels.hidden = true;

        if (!result?.success) {
            aiDiscoveryStatus.textContent =
                result?.error || "Model discovery failed.";
            return;
        }

        if (!result.models?.length) {
            aiDiscoveryStatus.textContent = "No local models found.";
            return;
        }

        const placeholder = document.createElement("option");
        placeholder.value = "";
        placeholder.textContent = "Select a discovered model";
        aiDiscoveredModels.appendChild(placeholder);

        result.models.forEach((model) => {
            const option = document.createElement("option");
            option.value = model.id;
            option.textContent = model.name;
            aiDiscoveredModels.appendChild(option);
        });

        aiDiscoveredModels.hidden = false;
        aiDiscoveryStatus.textContent =
            `Found ${result.models.length} local model(s).`;

        const currentModel = aiSettingsDraft?.local_model || "";

        aiDiscoveredModels.value = result.models.some(
            (model) => model.id === currentModel
        ) ? currentModel : "";
    } catch (error) {
        console.error("Local model discovery failed:", error);
        aiDiscoveryStatus.textContent =
            "Unable to discover local models.";
    } finally {
        aiDiscoverModelsButton.disabled = false;
    }
}

async function loadModelCapabilities(api) {
    const status = document.getElementById("ai-model-capabilities");
    if (!status || typeof api.get_model_capabilities !== "function") return;
    status.textContent = "";
    status.hidden = true;
    const loadedSettings = savedAISettings;
    try {
        const result = await api.get_model_capabilities();
        if (!result?.success || loadedSettings !== savedAISettings) return;
        const capabilities = result.capabilities;
        const labels = [
            ["supports_streaming", "Streaming"],
            ["supports_function_calling", "Tool calling"],
            ["supports_vision", "Vision"],
            ["supports_structured_output", "Structured output"],
            ["supports_audio", "Audio"],
            ["supports_embeddings", "Embeddings"],
        ].filter(([flag]) => capabilities[flag]).map(([, label]) => label);
        if (capabilities.context_window_tokens) {
            labels.push(`${capabilities.context_window_tokens.toLocaleString()} context tokens`);
        }
        status.textContent = labels.join(" · ");
        status.hidden = hasUnsavedAISettings() || !labels.length;
    } catch {
        status.hidden = true;
    }
}

async function testAIConnection(event) {
    const api = getBridgeAPI();
    const status = document.getElementById("ai-connection-status");
    const button = event.currentTarget;
    if (!status) return;
    if (!aiSettingsLoaded || typeof api?.test_ai_connection !== "function") {
        status.textContent = "Connection testing is unavailable.";
        return;
    }
    captureAISettingsDraft();
    const values = getAISettingsValues();
    if (values.mode === "api" && !values.api_key &&
        (values.provider !== savedAISettings.provider ||
         values.api_base_url !== savedAISettings.api_base_url)) {
        status.textContent = "Enter an API key to test a different provider or endpoint.";
        return;
    }
    button.disabled = true;
    status.textContent = "Testing connection...";
    try {
        const result = await api.test_ai_connection(values);
        const current = getAISettingsValues();
        status.textContent = Object.keys(values).every((key) => current?.[key] === values[key])
            ? (result?.success ? "Connection successful." : (result?.error || "Connection failed."))
            : "Settings changed. Test the current settings again.";
    } catch {
        status.textContent = "Connection test could not be completed.";
    } finally {
        button.disabled = false;
    }
}

async function deleteSavedAIKey(event) {
    const button = event.currentTarget;
    const api = getBridgeAPI();
    const status = document.getElementById("ai-connection-status");
    if (!status || !savedAISettings?.api_key_configured ||
        isAISettingsSaving || hasUnsavedAISettings() ||
        typeof api?.delete_ai_api_key !== "function") return;

    if (!window.confirm("Remove the saved cloud API key from this device and switch to local AI?")) {
        return;
    }

    isAISettingsSaving = true;
    updateAISettingsButtons();
    status.textContent = "Removing saved API key...";
    try {
        const result = await api.delete_ai_api_key();
        if (!result?.success) {
            status.textContent = result?.error || "Could not remove the saved API key.";
            return;
        }
        await loadAISettings();
        status.textContent = "Saved API key removed. Local AI selected.";
    } catch {
        status.textContent = "Could not complete credential removal.";
    } finally {
        isAISettingsSaving = false;
        updateAISettingsButtons();
    }
}

function initializeAISettingsInterface() {
    document.getElementById("ai-delete-key")?.addEventListener("click", deleteSavedAIKey);
    for (const [id] of Object.values(aiPersonalityFields)) {
        document.getElementById(id)?.addEventListener("input", () => updateAISettingsButtons());
    }
    document.getElementById("ai-test-connection")?.addEventListener("click", testAIConnection);
    aiModeSetting?.addEventListener("change", () => {
        captureAISettingsDraft(activeAIMode);
        activeAIMode = aiModeSetting.value;
        updateAISettingsVisibility();
        updateAISettingsButtons();
    });

    aiProviderSetting?.addEventListener("change", () => {
        if (aiApiKeySetting) aiApiKeySetting.value = "";
        if (aiBaseUrlSetting) aiBaseUrlSetting.value = "";
        captureAISettingsDraft();
        updateAISettingsButtons();
    });

    aiRuntimeSetting?.addEventListener("change", () => {
        if (aiBaseUrlSetting) aiBaseUrlSetting.value = "";
        captureAISettingsDraft();
        updateAISettingsVisibility();
        updateAISettingsButtons();
    });

    aiDiscoverModelsButton?.addEventListener(
        "click",
        discoverLocalModels
    );

    aiDiscoveredModels?.addEventListener("change", () => {
        const selectedModel = aiDiscoveredModels.value;

        if (!selectedModel || !aiModelSetting) {
            return;
        }

        aiModelSetting.value = selectedModel;
        captureAISettingsDraft();
        updateAISettingsButtons();
    });

    aiModelSetting?.addEventListener("input", () => {
        captureAISettingsDraft();
        updateAISettingsButtons();
    });

    aiBaseUrlSetting?.addEventListener("input", () => {
        captureAISettingsDraft();
        updateAISettingsButtons();
    });

    aiApiKeySetting?.addEventListener(
        "input",
        updateAISettingsButtons
    );

    aiSettingsSaveButton?.addEventListener(
        "click",
        saveAISettings
    );

    aiSettingsResetButton?.addEventListener(
        "click",
        resetAISettings
    );

    updateAISettingsVisibility();
    updateAISettingsButtons();
}

function updateAISettingsButtons(message = null) {
    const unsaved = hasUnsavedAISettings();
    const deleteKey = document.getElementById("ai-delete-key");
    if (deleteKey) {
        deleteKey.hidden = !savedAISettings?.api_key_configured;
        deleteKey.disabled = isAISettingsSaving || unsaved;
    }
    const capabilities = document.getElementById("ai-model-capabilities");
    if (capabilities) capabilities.hidden = unsaved || !capabilities.textContent;

    if (aiSettingsSaveButton) {
        aiSettingsSaveButton.disabled = (
            !bridgeReady ||
            !aiSettingsLoaded ||
            !unsaved ||
            isAISettingsSaving
        );
    }

    if (aiSettingsResetButton) {
        aiSettingsResetButton.disabled = (
            !aiSettingsLoaded ||
            !unsaved ||
            isAISettingsSaving
        );
    }

    if (aiSettingsSaveStatus) {
        aiSettingsSaveStatus.textContent = message || (
            unsaved
                ? "UNSAVED CHANGES"
                : "ALL CHANGES SAVED"
        );
    }
}

/* =========================================
   MEMORY MANAGEMENT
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
const memoryCategoriesStat = document.querySelector(
    '[data-memory-stat="categories"]'
);
const memoryStorageStat = document.querySelector(
    '[data-memory-stat="storage"]'
);

const memoryEmptyState = document.getElementById("memory-empty-state");
const memoryDetailPanel = document.querySelector(
    ".memory-detail-panel"
);

const MEMORY_LIMIT = 100;

let memories = [];
let selectedMemoryId = null;
let activeMemoryCategory = "all";
let memorySearchQuery = "";
let memoryLoadRequestId = 0;
let isMemoryLoading = false;
let deletingMemoryIds = new Set();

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

function normalizeMemoryCategory(category) {
    const value = String(category || "uncategorized")
        .trim()
        .toLowerCase();

    const aliases = {
        preference: "preferences",
        preferences: "preferences",
        project: "projects",
        projects: "projects",
        personal: "personal",
        knowledge: "knowledge",
    };

    return aliases[value] || value;
}

function formatMemoryDate(value) {
    if (!value) {
        return "Unknown date";
    }

    const date = new Date(value);

    if (Number.isNaN(date.getTime())) {
        return "Unknown date";
    }

    return new Intl.DateTimeFormat(undefined, {
        dateStyle: "medium",
        timeStyle: "short",
    }).format(date);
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

function updateMemoryCounters(total, visible) {
    if (memoryTotalStat) {
        memoryTotalStat.textContent = String(total);
    }

    if (memoryCount) {
        memoryCount.textContent = (
            `${visible} ${visible === 1 ? "RECORD" : "RECORDS"}`
        );
    }

    if (memoryCategoriesStat) {
        const categories = new Set(
            memories.map((memory) =>
                normalizeMemoryCategory(memory.category)
            )
        );

        memoryCategoriesStat.textContent = String(categories.size);
    }

    if (memoryStorageStat) {
        const totalBytes = memories.reduce(
            (sum, memory) => (
                sum + new Blob([
                    String(memory.content || "")
                ]).size
            ),
            0
        );

        memoryStorageStat.textContent = totalBytes < 1024
            ? `${totalBytes} B`
            : `${(totalBytes / 1024).toFixed(2)} KB`;
    }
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
        const content = hasNoRecords
            ? DEFAULT_MEMORY_EMPTY_STATE
            : FILTERED_MEMORY_EMPTY_STATE;

        setElementText(
            memoryEmptyState.querySelector("h3"),
            content.title
        );

        setElementText(
            memoryEmptyState.querySelector("p"),
            content.description
        );
    }
}

function renderMemoryDetail(memory) {
    if (!memoryDetailPanel) {
        return;
    }

    const detailBody = memoryDetailPanel.querySelector(
        ".memory-detail-empty"
    );

    const detailFooter = memoryDetailPanel.querySelector(
        ".memory-detail-footer"
    );

    if (!detailBody) {
        return;
    }

    detailBody.replaceChildren();

    if (!memory) {
        const title = document.createElement("h3");
        const description = document.createElement("p");

        title.textContent = "NO MEMORY SELECTED";
        description.textContent =
            "Select a memory record to inspect its content and metadata.";

        const icon = document.createElement("div");
        icon.className = "memory-detail-icon";
        icon.textContent = "7";

        detailBody.append(icon, title, description);

        if (detailFooter) {
            const footerStatus = detailFooter.lastElementChild;
            setElementText(footerStatus, "AWAITING SELECTION");
        }

        return;
    }

    const title = document.createElement("h3");
    title.textContent = "MEMORY CONTENT";

    const content = document.createElement("p");
    content.className = "memory-detail-content";
    content.textContent = String(memory.content || "");

    const metadata = document.createElement("div");
    metadata.className = "memory-detail-metadata";

    const fields = [
        ["CATEGORY", normalizeMemoryCategory(memory.category)],
        ["IMPORTANCE", String(memory.importance ?? "N/A")],
        ["CREATED", formatMemoryDate(memory.created_at)],
        ["UPDATED", formatMemoryDate(memory.updated_at)],
        ["RECORD ID", String(memory.id)],
    ];

    fields.forEach(([label, value]) => {
        const item = document.createElement("div");
        const itemLabel = document.createElement("span");
        const itemValue = document.createElement("strong");

        item.className = "memory-detail-field";
        itemLabel.textContent = label;
        itemValue.textContent = value;

        item.append(itemLabel, itemValue);
        metadata.appendChild(item);
    });

    const deleteButton = document.createElement("button");
    deleteButton.type = "button";
    deleteButton.className = "memory-delete-button";
    deleteButton.textContent = "DELETE MEMORY";

    deleteButton.addEventListener("click", () => {
        deleteMemory(memory.id);
    });

    detailBody.append(
        title,
        content,
        metadata,
        deleteButton
    );

    if (detailFooter) {
        const footerStatus = detailFooter.lastElementChild;
        setElementText(footerStatus, "RECORD SELECTED");
    }
}

function selectMemory(memoryId) {
    const memory = memories.find(
        (item) => String(item.id) === String(memoryId)
    );

    if (!memory) {
        selectedMemoryId = null;
        renderMemoryDetail(null);
        return;
    }

    selectedMemoryId = String(memory.id);

    renderMemoryDetail(memory);

    memoryList?.querySelectorAll(".memory-card").forEach((card) => {
        const isSelected = (
            card.dataset.memoryId === selectedMemoryId
        );

        card.classList.toggle("active", isSelected);
        card.setAttribute("aria-pressed", String(isSelected));
    });
}

function createMemoryCard(memory) {
    const card = document.createElement("article");
    card.className = "memory-card";
    card.dataset.memoryId = String(memory.id);
    card.dataset.memoryCategory = normalizeMemoryCategory(
        memory.category
    );

    card.setAttribute("role", "button");
    card.setAttribute("tabindex", "0");
    card.setAttribute("aria-pressed", "false");

    const header = document.createElement("div");
    header.className = "memory-card-header";

    const category = document.createElement("span");
    category.className = "memory-card-category";
    category.textContent = normalizeMemoryCategory(
        memory.category
    ).toUpperCase();

    const date = document.createElement("span");
    date.className = "memory-card-date";
    date.textContent = formatMemoryDate(memory.created_at);

    header.append(category, date);

    const content = document.createElement("p");
    content.className = "memory-card-content";
    content.textContent = String(memory.content || "");

    const footer = document.createElement("div");
    footer.className = "memory-card-footer";

    const importance = document.createElement("span");
    importance.className = "memory-card-importance";
    importance.textContent = (
        `IMPORTANCE: ${memory.importance ?? "N/A"}`
    );

    const action = document.createElement("span");
    action.className = "memory-card-action";
    action.textContent = "VIEW DETAILS →";

    footer.append(importance, action);
    card.append(header, content, footer);

    card.addEventListener("click", () => {
        selectMemory(memory.id);
    });

    card.addEventListener("keydown", (event) => {
        if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            selectMemory(memory.id);
        }
    });

    return card;
}


function getMemoryCards() {
    if (!memoryList) {
        return [];
    }

    return Array.from(
        memoryList.querySelectorAll(".memory-card")
    );
}

function filterMemoryCards() {
    const cards = getMemoryCards();
    const normalizedQuery = memorySearchQuery
        .trim()
        .toLowerCase();

    let visibleCount = 0;

    cards.forEach((card) => {
        const category = normalizeMemoryCategory(
            card.dataset.memoryCategory
        );

        const content = (
            card.querySelector(".memory-card-content")
                ?.textContent || ""
        ).toLowerCase();

        const matchesCategory = (
            activeMemoryCategory === "all" ||
            category === activeMemoryCategory
        );

        const matchesSearch = (
            !normalizedQuery ||
            content.includes(normalizedQuery) ||
            category.includes(normalizedQuery)
        );

        const isVisible = matchesCategory && matchesSearch;

        card.hidden = !isVisible;

        if (isVisible) {
            visibleCount += 1;
        }
    });

    updateMemoryCategoryNavigation();
    updateMemoryCounters(memories.length, visibleCount);
    updateMemoryEmptyState(memories.length, visibleCount);

    return {
        total: memories.length,
        visible: visibleCount,
    };
}

async function renderMemoryList() {
    if (!memoryList) {
        return;
    }

    memoryList.querySelectorAll(".memory-card").forEach((card) => {
        card.remove();
    });

    memories.forEach((memory) => {
        memoryList.appendChild(createMemoryCard(memory));
    });

    if (selectedMemoryId) {
        selectMemory(selectedMemoryId);
    } else {
        renderMemoryDetail(null);
    }

    filterMemoryCards();
    await updateMemoryStatistics();
}

async function loadMemories() {
    if (!bridgeReady || !memoryList) {
        return false;
    }

    const api = getBridgeAPI();

    if (!api || typeof api.list_memories !== "function") {
        showError(new Error("Memory list API is unavailable."));
        return false;
    }

    const requestId = ++memoryLoadRequestId;
    isMemoryLoading = true;

    updateSystemStatus("LOADING MEMORIES...");

    try {
        const result = await api.list_memories(
            MEMORY_LIMIT,
            0
        );

        if (requestId !== memoryLoadRequestId) {
            return false;
        }

        if (!result?.success) {
            throw new Error(
                result?.error || "Unable to load memories."
            );
        }

        memories = Array.isArray(result.memories)
            ? result.memories
            : [];

        if (
            selectedMemoryId &&
            !memories.some(
                (memory) => String(memory.id) === selectedMemoryId
            )
        ) {
            selectedMemoryId = null;
        }

        renderMemoryList();

        return true;

    } catch (error) {
        if (requestId === memoryLoadRequestId) {
            showError(error, "Unable to load memories.");

            if (memoryEmptyState) {
                memoryEmptyState.hidden = false;

                setElementText(
                    memoryEmptyState.querySelector("h3"),
                    "MEMORY SERVICE UNAVAILABLE"
                );

                setElementText(
                    memoryEmptyState.querySelector("p"),
                    "Unable to retrieve stored memories. Please try again."
                );
            }
        }

        return false;

    } finally {
        if (requestId === memoryLoadRequestId) {
            isMemoryLoading = false;
            updateSystemStatus("SYSTEM READY");
        }
    }
}

function formatMemoryStorage(bytes) {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) {
        return `${(bytes / 1024).toFixed(1)} KB`;
    }

    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

async function updateMemoryStatistics() {
    const api = getBridgeAPI();

    if (!api || typeof api.get_memory_statistics !== "function") {
        return;
    }

    try {
        const result = await api.get_memory_statistics();

        if (!result?.success) return;

        const total = document.querySelector(
            '[data-memory-stat="total"]'
        );
        const categories = document.querySelector(
            '[data-memory-stat="categories"]'
        );
        const storage = document.querySelector(
            '[data-memory-stat="storage"]'
        );

        if (total) {
            total.textContent = result.total.toLocaleString();
        }

        if (categories) {
            categories.textContent = result.categories.toLocaleString();
        }

        if (storage) {
            storage.textContent = formatMemoryStorage(
                result.storage_bytes
            );
        }
    } catch (error) {
        console.error("Failed to update memory statistics:", error);
    }
}

async function deleteMemory(memoryId) {
    if (!bridgeReady || !memoryId) {
        return false;
    }

    const normalizedId = String(memoryId);

    if (deletingMemoryIds.has(normalizedId)) {
        return false;
    }

    const api = getBridgeAPI();

    if (!api || typeof api.delete_memory !== "function") {
        showError(new Error("Memory deletion API is unavailable."));
        return false;
    }

    const confirmed = window.confirm(
        "Delete this memory permanently? This action cannot be undone."
    );

    if (!confirmed) {
        return false;
    }

    deletingMemoryIds.add(normalizedId);

    try {
        const result = await api.delete_memory(normalizedId);

        if (!result?.success) {
            throw new Error(
                result?.error || "Unable to delete memory."
            );
        }

        if (String(selectedMemoryId) === normalizedId) {
            selectedMemoryId = null;
        }

        await loadMemories();

        return true;

    } catch (error) {
        window.alert(
            showError(error, "Unable to delete memory.")
        );

        return false;

    } finally {
        deletingMemoryIds.delete(normalizedId);
    }
}

function initializeMemorySearch() {
    memorySearchInput?.addEventListener("input", () => {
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
    updateMemoryCategoryNavigation();
    renderMemoryDetail(null);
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

function formatBytes(bytes) {
    if (bytes < 1024) return `${bytes} B`;

    const units = ["KB", "MB", "GB", "TB"];
    let value = bytes / 1024;
    let unitIndex = 0;

    while (value >= 1024 && unitIndex < units.length - 1) {
        value /= 1024;
        unitIndex++;
    }

    return `${value.toFixed(1)} ${units[unitIndex]}`;
}

function formatNetworkSpeed(bytesPerSecond) {
    if (bytesPerSecond < 1024) {
        return `${bytesPerSecond.toFixed(0)} B/s`;
    }

    if (bytesPerSecond < 1024 * 1024) {
        return `${(bytesPerSecond / 1024).toFixed(1)} KB/s`;
    }

    return `${(bytesPerSecond / (1024 * 1024)).toFixed(1)} MB/s`;
}

function formatUptime(seconds) {
    const days = Math.floor(seconds / 86400);
    const hours = Math.floor((seconds % 86400) / 3600);
    const minutes = Math.floor((seconds % 3600) / 60);

    if (days > 0) return `${days}d ${hours}h`;
    if (hours > 0) return `${hours}h ${minutes}m`;

    return `${minutes}m`;
}

async function updateDashboardMetrics() {
    if (!window.pywebview?.api?.get_system_metrics) return;

    try {
        const metrics = await window.pywebview.api.get_system_metrics();

        if (!metrics?.success) return;

        const cpu = document.querySelector('[data-metric="cpu"]');
        const ram = document.querySelector('[data-metric="ram"]');
        const network = document.querySelector('[data-metric="network"]');
        const uptime = document.querySelector('[data-metric="uptime"]');

        if (cpu) {
            cpu.textContent = `${metrics.cpu_percent}%`;
            cpu.closest(".metric-body")
                ?.querySelector(".meter")
                ?.style.setProperty("--value", `${metrics.cpu_percent}%`);
        }

        if (ram) {
            ram.textContent = `${metrics.memory_percent}%`;
            ram.closest(".metric-body")
                ?.querySelector(".meter")
                ?.style.setProperty("--value", `${metrics.memory_percent}%`);
        }

        if (network) {
            const currentTime = Date.now();

            if (previousNetworkSample) {
                const elapsedSeconds =
                    (currentTime - previousNetworkSample.timestamp) / 1000;

                if (elapsedSeconds > 0) {
                    const uploadSpeed = Math.max(
                        0,
                        (metrics.network_sent_bytes -
                            previousNetworkSample.sent) / elapsedSeconds
                    );

                    const downloadSpeed = Math.max(
                        0,
                        (metrics.network_received_bytes -
                            previousNetworkSample.received) / elapsedSeconds
                    );

                    network.textContent =
                        `↑ ${formatNetworkSpeed(uploadSpeed)} / ↓ ${formatNetworkSpeed(downloadSpeed)}`;
                }
            } else {
                network.textContent = "↑ -- / ↓ --";
            }

            previousNetworkSample = {
                timestamp: currentTime,
                sent: metrics.network_sent_bytes,
                received: metrics.network_received_bytes,
            };

            network.classList.remove("is-success");
        }

        if (uptime) {
            uptime.textContent = formatUptime(metrics.uptime_seconds);
        }
    } catch (error) {
        console.error("Failed to update dashboard metrics:", error);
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

    const inputUnavailable = (
        !bridgeReady ||
        isHistoryProcessing ||
        isConversationLoading
    );

    historyMessageInput.disabled = inputUnavailable;
    historyMessageInput.setAttribute(
        "aria-disabled",
        String(inputUnavailable)
    );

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
    updateConversationHeader(
        activeConversationTitleValue,
        Boolean(activeConversationId)
    );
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
    return conversations;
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
        conversationRenameButton.disabled = (
            !bridgeReady ||
            (!hasConversation && !isNewConversationDraft) ||
            isHistoryProcessing ||
            isConversationLoading
        );
    }

    if (conversationDeleteButton) {
        conversationDeleteButton.disabled = (
            !hasConversation ||
            isHistoryProcessing ||
            isConversationLoading
        );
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


async function loadConversations(query = "") {
    if (!bridgeReady || !conversationList) {
        return false;
    }

    const api = getBridgeAPI();
    const normalizedQuery = (
        typeof query === "string" ? query.trim() : ""
    );

    const requestId = ++conversationLoadRequestId;

    const method = normalizedQuery
        ? api?.search_conversations
        : api?.list_conversations;

    if (typeof method !== "function") {
        console.error(
            normalizedQuery
                ? "Conversation search API is unavailable."
                : "Conversation list API is unavailable."
        );

        setConversationEmptyState(
            "Conversation service is unavailable.",
            true
        );

        return false;
    }

    try {
        const result = normalizedQuery
            ? await method.call(
                api,
                normalizedQuery,
                CONVERSATION_LIMIT,
                0
            )
            : await method.call(
                api,
                CONVERSATION_LIMIT,
                0
            );

        // Ignore outdated requests.
        if (requestId !== conversationLoadRequestId) {
            return false;
        }

        if (!result?.success) {
            throw new Error(
                result?.error || (
                    normalizedQuery
                        ? "Unable to search conversations."
                        : "Unable to load conversations."
                )
            );
        }

        conversations = Array.isArray(result.conversations)
            ? result.conversations
            : [];

        renderConversationList();

        return true;
    } catch (error) {
        if (requestId !== conversationLoadRequestId) {
            return false;
        }

        showError(
            error,
            normalizedQuery
                ? "Unable to search conversations."
                : "Unable to load conversations."
        );

        setConversationEmptyState(
            normalizedQuery
                ? "Unable to search conversations. Please try again."
                : "Unable to load conversations. Please try again.",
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
        updateSystemStatus("CONVERSATION ERROR");
        return false;
    }

    isConversationLoading = true;
    setHistoryComposerEnabled(false);
    updateHistoryComposer();
    updateSystemStatus("LOADING CONVERSATION...");

    let succeeded = false;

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
        isNewConversationDraft = false;
        pendingConversationTitle = null;

        updateConversationHeader(
            result.conversation.title,
            true
        );

        renderConversationHistory(result.messages);
        setConversationSelection(activeConversationId);

        if (historyMessageInput) {
            historyMessageInput.focus();
        }

        succeeded = true;
        return true;

    } catch (error) {
        showError(error, "Unable to open conversation.");
        updateSystemStatus("CONVERSATION ERROR");
        return false;

    } finally {
        isConversationLoading = false;
        updateHistoryComposer();
        updateConversationHeader(
            activeConversationTitleValue,
            Boolean(activeConversationId)
        );

        if (succeeded) {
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
    isNewConversationDraft = true;
    pendingConversationTitle = null;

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

function showConversationModal({
    title,
    message,
    inputValue = "",
    confirmLabel = "Confirm",
    danger = false,
    showInput = false,
}) {
    return new Promise((resolve) => {
        const overlay = document.createElement("div");
        overlay.className = "s7-modal-overlay";

        const modal = document.createElement("div");
        modal.className = "s7-modal";

        const heading = document.createElement("h2");
        heading.className = "s7-modal-title";
        heading.textContent = title;

        const description = document.createElement("p");
        description.className = "s7-modal-description";
        description.textContent = message;

        modal.append(heading, description);

        let input = null;

        if (showInput) {
            input = document.createElement("input");
            input.className = "s7-modal-input";
            input.type = "text";
            input.value = inputValue;
            input.maxLength = 120;
            input.placeholder = "Conversation title";
            modal.appendChild(input);
        }

        const actions = document.createElement("div");
        actions.className = "s7-modal-actions";

        const cancelButton = document.createElement("button");
        cancelButton.type = "button";
        cancelButton.className = "s7-modal-button secondary";
        cancelButton.textContent = "Cancel";

        const confirmButton = document.createElement("button");
        confirmButton.type = "button";
        confirmButton.className = danger
            ? "s7-modal-button danger"
            : "s7-modal-button primary";
        confirmButton.textContent = confirmLabel;

        actions.append(cancelButton, confirmButton);
        modal.appendChild(actions);
        overlay.appendChild(modal);
        document.body.appendChild(overlay);

        const finish = (value) => {
            document.removeEventListener("keydown", handleKeydown);
            overlay.remove();
            resolve(value);
        };

        const handleKeydown = (event) => {
            if (event.key === "Escape") {
                finish(null);
            }

            if (
                event.key === "Enter" &&
                showInput &&
                document.activeElement === input
            ) {
                event.preventDefault();
                confirmButton.click();
            }
        };

        cancelButton.addEventListener("click", () => finish(null));

        confirmButton.addEventListener("click", () => {
            if (showInput) {
                const value = input.value.trim();

                if (!value) {
                    input.classList.add("invalid");
                    input.focus();
                    return;
                }

                finish(value);
            } else {
                finish(true);
            }
        });

        overlay.addEventListener("click", (event) => {
            if (event.target === overlay) {
                finish(null);
            }
        });

        document.addEventListener("keydown", handleKeydown);

        requestAnimationFrame(() => {
            if (input) {
                input.focus();
                input.select();
            } else {
                cancelButton.focus();
            }
        });
    });
}


async function renameActiveConversation() {
    const isDraft = !activeConversationId && isNewConversationDraft;

    if (
        (!activeConversationId && !isDraft) ||
        !bridgeReady ||
        isHistoryProcessing ||
        isConversationLoading
    ) {
        return;
    }

    const newTitle = await showConversationModal({
        title: isDraft ? "Name New Conversation" : "Rename Conversation",
        message: isDraft
            ? "Choose a name. It will be saved when you send the first message."
            : "Enter a new name for this conversation.",
        inputValue: activeConversationTitleValue,
        confirmLabel: "Save Changes",
        showInput: true,
    });

    if (newTitle === null) {
        return;
    }

    if (isDraft) {
        pendingConversationTitle = newTitle;
        updateConversationHeader(newTitle, false);
        return;
    }

    const api = getBridgeAPI();

    if (!api || typeof api.rename_conversation !== "function") {
        showError(
            new Error("Rename conversation API is unavailable.")
        );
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

        await loadConversations(
            conversationSearchInput?.value?.trim() || ""
        );

        pendingConversationTitle = null;
        isNewConversationDraft = false;
        setConversationSelection(activeConversationId);

    } catch (error) {
        showError(error, "Unable to rename conversation.");
    }
}

async function persistPendingConversationTitle(api) {
    if (!activeConversationId || !pendingConversationTitle) {
        return true;
    }

    if (!api || typeof api.rename_conversation !== "function") {
        pendingConversationTitle = null;
        showError(
            new Error("Rename conversation API is unavailable.")
        );
        return false;
    }

    const requestedTitle = pendingConversationTitle;

    try {
        const result = await api.rename_conversation(
            activeConversationId,
            requestedTitle
        );

        if (!result?.success) {
            throw new Error(
                result?.error || "Unable to save the new conversation name."
            );
        }

        pendingConversationTitle = null;
        isNewConversationDraft = false;

        updateConversationHeader(
            result.conversation?.title || requestedTitle,
            true
        );

        return true;

    } catch (error) {
        showError(error, "The conversation was created, but its name could not be saved.");
        isNewConversationDraft = false;
        updateConversationHeader(requestedTitle, true);
        return false;
    }
}

/* =========================================
   CONVERSATIONS: DELETE
========================================= */



async function deleteActiveConversation() {
    if (
        !activeConversationId ||
        !bridgeReady ||
        isHistoryProcessing ||
        isConversationLoading
    ) {
        return;
    }

    const confirmed = await showConversationModal({
        title: "Delete Conversation",
        message:
            "This conversation will be permanently deleted. This action cannot be undone.",
        confirmLabel: "Delete",
        danger: true,
    });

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

            if (conversation) {
                conversation.replaceChildren();

                const emptyState = document.createElement("div");
                emptyState.className = "empty-state";

                const title = document.createElement("h2");
                title.textContent = "YOUR PRIVATE AI COMPANION";

                const description = document.createElement("p");
                description.textContent =
                    "Start a conversation with S7VEN.";

                emptyState.append(title, description);
                conversation.appendChild(emptyState);

                conversation.classList.remove(
                    "conversation-has-messages"
                );
            }
        }

        activeConversationId = null;

        updateConversationHeader("New Conversation", false);
        clearConversationHistory();

        const empty = document.createElement("p");
        empty.className = "conversation-empty-history";
        empty.textContent =
            "Select a conversation or start a new one.";

        conversationHistory?.appendChild(empty);

        await loadConversations(
            conversationSearchInput?.value?.trim() || ""
        );

        updateSystemStatus("SYSTEM READY");

    } catch (error) {
        showError(error, "Unable to delete conversation.");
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

    conversationHistory?.querySelector(
        ".conversation-empty-history"
    )?.remove();

    const userMessageElement = appendHistoryMessage({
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

        if (result?.conversation_id) {
            activeConversationId = String(result.conversation_id);
            await persistPendingConversationTitle(api);
        }

        if (result?.success && !activeConversationId) {
            throw new Error(
                "The conversation ID was not returned by S7VEN Core."
            );
        }

        if (!result?.success) {
            if (result?.user_message_saved && activeConversationId) {
                isNewConversationDraft = false;
                updateConversationHeader(
                    activeConversationTitleValue === "New Conversation"
                        ? message.slice(0, 80)
                        : activeConversationTitleValue,
                    true
                );

                appendHistoryMessage({
                    role: "assistant",
                    content:
                        "Your message was saved, but S7VEN could not "
                        + "generate a response. You can try again.",
                });

                await loadConversations();
                setConversationSelection(activeConversationId);

                showError(
                    new Error(result.error || "AI generation failed.")
                );

                return;
            }

            throw new Error(
                result?.error || "Message submission failed."
            );
        }

        if (result.reply) {
            appendHistoryMessage({
                role: "assistant",
                content: result.reply,
            });
        }

        if (activeConversationId) {
            isNewConversationDraft = false;
            updateConversationHeader(
                activeConversationTitleValue === "New Conversation"
                    ? message.slice(0, 80)
                    : activeConversationTitleValue,
                true
            );

            await loadConversations();
            setConversationSelection(activeConversationId);
        }

        if (conversationHistory) {
            conversationHistory.scrollTop = (
                conversationHistory.scrollHeight
            );
        }

    } catch (error) {
        userMessageElement?.remove();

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
        () => {
            const query = conversationSearchInput.value.trim();

            // Invalidate any pending search request.
            conversationLoadRequestId += 1;

            // Cancel the previous debounce timer.
            if (conversationSearchTimeout !== null) {
                clearTimeout(conversationSearchTimeout);
            }

            conversationSearchTimeout = setTimeout(() => {
                conversationSearchTimeout = null;
                loadConversations(query);
            }, 300);
        }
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
            updateConversationHeader(
                activeConversationTitleValue,
                Boolean(activeConversationId)
            );
            await loadSettings();
            await loadAISettings();
            updateComposer();
            updateHistoryComposer();

            initializeApprovalInterface();
            startApprovalPolling();
            updateDashboardMetrics();
            setInterval(() => {
                if (bridgeReady) {
                    updateDashboardMetrics();
                }
            }, 3000);

            if (
                document.querySelector(
                    '[data-page="conversations"]:not([hidden])'
                )
            ) {
                await loadConversations();
            }

            if (
                document.querySelector(
                    '[data-page="memory"]:not([hidden])'
                )
            ) {
                await loadMemories();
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

        isRecording = false;
        updateVoiceButton(false);

        let message = "Unable to start voice recording.";

        switch (error.name) {
            case "NotAllowedError":
            case "PermissionDeniedError":
                message =
                    "Microphone access denied. Check Windows and app permissions.";
                break;

            case "NotFoundError":
            case "DevicesNotFoundError":
                message = "No microphone detected.";
                break;

            case "NotReadableError":
            case "TrackStartError":
                message =
                    "Microphone is unavailable or being used by another app.";
                break;

            case "OverconstrainedError":
                message = "Microphone does not meet the required settings.";
                break;

            case "NotSupportedError":
                message = "Audio recording is not supported.";
                break;

            default:
                message = error.message || message;
        }

        updateVoiceStatus(message);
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
        isRecording = false;
        updateVoiceButton(false);
        stopAudioStream();
        return;
    }

    isRecording = false;
    updateVoiceButton(false);
    updateVoiceStatus("Processing audio...");

    try {
        mediaRecorder.stop();
    } catch (error) {
        console.error("Failed to stop voice recording:", error);
        updateVoiceStatus("Voice error");
        isVoiceProcessing = false;
        updateSystemStatus("VOICE ERROR");
    } finally {
        stopAudioStream();
    }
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
        if (result?.conversation_id) {
            homeConversationId = String(result.conversation_id);
        }

        if (!result?.success) {
            console.error("[S7VEN DEBUG] Audio processing failed:", result);
            throw new Error(
                result?.error || "Voice processing failed."
            );
        }

        console.log("[S7VEN DEBUG] Audio processing succeeded:", {
            transcription: Boolean(result.transcription),
            response: Boolean(result.response),
            audio: Boolean(result.audio),
        });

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
        const message =
            error.message || "Voice processing failed.";

        updateVoiceStatus(message);
        updateSystemStatus("VOICE ERROR");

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

        // Preserve the ID even when generation fails.
        if (result?.conversation_id) {
            homeConversationId = String(result.conversation_id);
        }

        if (!result?.success) {
            if (result?.user_message_saved) {
                appendMessage(
                    "Your message was saved, but S7VEN could not "
                    + "generate a response. You can try again.",
                    "assistant"
                );

                showError(
                    new Error(result.error || "AI generation failed.")
                );

                return;
            }

            throw new Error(
                result?.error || "Message submission failed."
            );
        }

        if (result.reply) {
            appendMessage(result.reply, "assistant");
        }

        if (!homeConversationId) {
            console.warn(
                "No conversation ID returned. "
                + "Message persistence could not be confirmed."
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
initializeSettingsInterface();
initializeAISettingsInterface();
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

/*GREETINGS*/
function updateGreeting() {
    const greetingElement = document.getElementById("greeting-text");

    if (!greetingElement) return;

    const hour = new Date().getHours();

    let greeting;

    if (hour >= 5 && hour < 12) {
        greeting = "Good Morning";
    } else if (hour >= 12 && hour < 17) {
        greeting = "Good Afternoon";
    } else if (hour >= 17 && hour < 21) {
        greeting = "Good Evening";
    } else {
        greeting = "Good Night";
    }

    greetingElement.textContent = greeting.replace(/[,:;.!?]+$/, "");
}

updateGreeting();
window.setInterval(updateGreeting, 60_000);
window.addEventListener("focus", updateGreeting);