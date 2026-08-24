(function() {
    "use strict";

    const ROOT = (window.gradio_config && window.gradio_config.root) || "";
    const CURRENT_ENDPOINT = `${ROOT}/forge-model-compat-badges/current`;
    const TYPES_ENDPOINT = `${ROOT}/forge-model-compat-badges/types`;
    const OVERRIDE_ENDPOINT = `${ROOT}/forge-model-compat-badges/override`;
    const BATCH_SIZE = 80;
    const state = {
        currentType: "Unknown",
        currentDetail: {type: "Unknown", source: "", evidence: "", confidence: 0},
        hasType: false,
        checkpoint: "",
        cardTypes: new Map(),
        loadingKeys: new Set(),
        visibleCards: new Set(),
        scheduled: false,
        observer: null,
        cardObserver: null,
        refreshTimer: null,
        openMenu: null,
    };
    const ALLOWED_PAGES = new Set(["checkpoints", "lora"]);
    const TYPE_OPTIONS = [
        ["auto", "Auto"],
        ["Unknown", "?"],
        ["sd", "SD1"],
        ["sd2", "SD2"],
        ["xl", "SDXL"],
        ["lcm", "LCM"],
        ["pony", "Pony"],
        ["il", "IL"],
        ["noob", "Noob"],
        ["flux", "Flux"],
        ["klein", "Flux2"],
        ["qwen", "Qwen"],
        ["anima", "Anima"],
        ["zit", "Z"],
        ["wan", "Wan"],
        ["wan-video", "WanV"],
        ["video", "Video"],
        ["lumina", "Lumina"],
        ["pixart", "PixArt"],
        ["cascade", "Cascade"],
        ["aura", "Aura"],
        ["chroma", "Chroma"],
        ["hidream", "HiDream"],
        ["kolors", "Kolors"],
        ["playground", "PGv2"],
        ["ernie", "Ernie"],
    ];

    function getApp() {
        return typeof gradioApp === "function" ? gradioApp() : document;
    }

    function clamp(value, min, max) {
        return Math.min(Math.max(value, min), max);
    }

    function normalizeVersion(value) {
        const text = String(value || "").replace(/^SD?Version\./i, "").trim();
        const key = text.toLowerCase().replace(/[-_\s.]/g, "");
        const aliases = {
            sd: "sd",
            sd1: "sd",
            sd15: "sd",
            stablediffusion15: "sd",
            sd14: "sd",
            stablediffusion14: "sd",
            sd2: "sd2",
            sd21: "sd2",
            stablediffusion21: "sd2",
            xl: "xl",
            sdxl: "xl",
            lcm: "lcm",
            sdxl10: "xl",
            sdxl09: "xl",
            sdxllcm: "xl",
            sdxllightning: "xl",
            sdxlhyper: "xl",
            sdxldistilled: "xl",
            sdxlturbo: "xl",
            turbolcm: "lcm",
            anima: "anima",
            animabase: "anima",
            animapreview: "anima",
            stablediffusionxl10: "xl",
            pony: "pony",
            ponyv7: "pony",
            illustrious: "il",
            illustrious01: "il",
            il: "il",
            ilxl: "il",
            noobai: "noob",
            noob: "noob",
            flux: "flux",
            flux1: "flux",
            flux1d: "flux",
            flux1s: "flux",
            fluxkontext: "flux",
            fluxkrea: "flux",
            flux2: "klein",
            klein: "klein",
            qwen: "qwen",
            qwenimage: "qwen",
            qwen2: "qwen",
            qwenimage2: "qwen",
            lumina: "lumina",
            luminaimage: "lumina",
            zit: "zit",
            zimage: "zit",
            zimagebase: "zit",
            zimageturbo: "zit",
            wan: "wan",
            wanimage: "wan",
            wanvideo: "wan-video",
            ltxv: "video",
            hunyuanvideo: "video",
            pixart: "pixart",
            pixarta: "pixart",
            pixartsigma: "pixart",
            pixarte: "pixart",
            stablecascade: "cascade",
            auraflow: "aura",
            chroma: "chroma",
            hidream: "hidream",
            kolors: "kolors",
            playgroundv2: "playground",
            anima: "anima",
            ernie: "ernie",
        };
        return aliases[key] || "Unknown";
    }

    function normalizeDetail(value, fallbackSource) {
        if (value && typeof value === "object") {
            const type = normalizeVersion(value.type);
            return {
                type,
                source: value.source || fallbackSource || "",
                evidence: value.evidence || "",
                confidence: Number(value.confidence || 0),
            };
        }

        return {
            type: normalizeVersion(value),
            source: fallbackSource || "",
            evidence: value || "",
            confidence: 0,
        };
    }

    function shortLabel(version) {
        return {
            sd: "SD1",
            sd2: "SD2",
            xl: "XL",
            lcm: "LCM",
            pony: "Pony",
            il: "IL",
            noob: "Noob",
            flux: "Flux",
            klein: "Flux2",
            qwen: "Qwen",
            lumina: "Lumina",
            zit: "Z",
            wan: "Wan",
            "wan-video": "WanV",
            video: "Video",
            pixart: "PixArt",
            cascade: "Cascade",
            aura: "Aura",
            chroma: "Chroma",
            hidream: "HiDream",
            kolors: "Kolors",
            playground: "PGv2",
            anima: "Anima",
            ernie: "Ernie",
            Unknown: "?",
        }[version] || "?";
    }

    function cardPage(card) {
        const container = card.closest(".extra-network-cards[id]");
        const match = container && container.id.match(/^(txt2img|img2img)_(.+)_cards$/);
        return match ? match[2] : "";
    }

    function isSupportedCard(card) {
        const page = cardPage(card);
        return ALLOWED_PAGES.has(page) && !card.matches('[data-no-favorite="true"], [data-no-better-card="true"], .forge-prompt-sets-add-card');
    }

    function cardVersion(card) {
        const cached = state.cardTypes.get(cardKey(card));
        if (cached && cached.source === "user override") return cached;
        if (cached && cached.type && cached.type !== "Unknown") return cached;

        const direct = card.getAttribute("data-sort-sdversion") || card.getAttribute("data-sort-SDversion");
        const directVersion = normalizeVersion(direct);
        if (directVersion !== "Unknown") return normalizeDetail({type: directVersion, source: "card.data-sort-sdversion", evidence: direct, confidence: 100});

        for (const attr of Array.from(card.attributes || [])) {
            if (attr.name.toLowerCase() === "data-sort-sdversion") {
                const attrVersion = normalizeVersion(attr.value);
                if (attrVersion !== "Unknown") return normalizeDetail({type: attrVersion, source: attr.name, evidence: attr.value, confidence: 100});
            }
        }

        return cached || normalizeDetail("Unknown");
    }

    function cardIdentity(card) {
        const page = cardPage(card);
        const name = (card.getAttribute("data-name") || "").trim();
        const sortPath = card.dataset.sortPath || "";
        return {
            key: [page, sortPath, name].join("|"),
            page,
            name,
            sort_path: sortPath,
        };
    }

    function cardKey(card) {
        return cardIdentity(card).key;
    }

    function ensureBadge(card) {
        let badge = card.querySelector(".fmb-model-badge");
        if (badge) return badge;

        card.style.position = card.style.position || "relative";
        badge = document.createElement("div");
        badge.className = "fmb-model-badge";
        badge.tabIndex = 0;
        badge.setAttribute("role", "button");
        badge.setAttribute("aria-label", "Change model base type");
        badge.addEventListener("pointerdown", (event) => event.stopPropagation());
        badge.addEventListener("mousedown", (event) => event.stopPropagation());
        badge.addEventListener("click", (event) => {
            event.preventDefault();
            event.stopPropagation();
            toggleTypeMenu(card, badge);
        });
        badge.addEventListener("keydown", (event) => {
            if (event.key === "Enter" || event.key === " ") {
                event.preventDefault();
                event.stopPropagation();
                toggleTypeMenu(card, badge);
            }
        });
        card.appendChild(badge);
        return badge;
    }

    function closeTypeMenu() {
        if (state.openMenu && state.openMenu.isConnected) state.openMenu.remove();
        state.openMenu = null;
    }

    function toggleTypeMenu(card, badge) {
        if (state.openMenu && state.openMenu.dataset.cardKey === cardKey(card)) {
            closeTypeMenu();
            return;
        }
        closeTypeMenu();

        const menu = document.createElement("div");
        menu.className = "fmb-type-menu";
        menu.dataset.cardKey = cardKey(card);
        menu.addEventListener("pointerdown", (event) => event.stopPropagation());
        menu.addEventListener("mousedown", (event) => event.stopPropagation());
        menu.addEventListener("click", (event) => event.stopPropagation());

        const detail = cardVersion(card);
        TYPE_OPTIONS.forEach(([type, label]) => {
            const option = document.createElement("button");
            option.type = "button";
            option.className = "fmb-type-option";
            option.textContent = label;
            option.dataset.type = type;
            if ((type === "auto" && detail.source !== "user override") || type === detail.type) {
                option.dataset.active = "true";
            }
            option.addEventListener("click", async (event) => {
                event.preventDefault();
                event.stopPropagation();
                await saveOverride(card, type);
            });
            menu.appendChild(option);
        });

        document.body.appendChild(menu);
        state.openMenu = menu;
        requestAnimationFrame(() => {
            const badgeRect = badge.getBoundingClientRect();
            const width = Math.min(224, window.innerWidth - 16);
            const menuHeight = Math.min(menu.scrollHeight || 360, window.innerHeight - 16);
            const preferBelow = badgeRect.bottom + 6;
            const preferAbove = badgeRect.top - menuHeight - 6;
            const top = preferBelow + menuHeight <= window.innerHeight - 8
                ? preferBelow
                : clamp(preferAbove, 8, window.innerHeight - menuHeight - 8);
            const left = clamp(badgeRect.right - width, 8, window.innerWidth - width - 8);
            menu.style.width = `${width}px`;
            menu.style.top = `${top}px`;
            menu.style.left = `${left}px`;
        });
    }

    async function saveOverride(card, type) {
        const identity = cardIdentity(card);
        closeTypeMenu();
        try {
            const response = await fetch(OVERRIDE_ENDPOINT, {
                method: "POST",
                headers: {"Content-Type": "application/json"},
                body: JSON.stringify({...identity, type}),
            });
            const data = await response.json();
            if (!response.ok || !data.ok) throw new Error(data.error || response.statusText);

            state.cardTypes.set(identity.key, normalizeDetail(data.detail, "backend"));
            applyBadge(card);
            if (identity.page === "checkpoints") {
                await refreshCurrentType();
            } else {
                visibleSupportedCards().forEach(applyBadge);
            }
        } catch (error) {
            console.warn("[ModelCompatBadges] Failed to save model type override", error);
        }
    }

    function badgeState(detail, page) {
        if (!state.hasType) return "neutral";
        if (detail.type === "Unknown") return "neutral";
        return compatibilityStatus(state.currentType, detail.type, page);
    }

    function compatibilityStatus(current, card, page) {
        if (!current || !card || current === "Unknown" || card === "Unknown") return "neutral";
        if (current === card) return "match";
        if (page === "checkpoints") return "maybe";

        const xlish = new Set(["xl", "pony", "il", "noob"]);
        if (xlish.has(current) && xlish.has(card)) return "maybe";
        if ((current === "lcm" && (card === "sd" || xlish.has(card))) || (card === "lcm" && (current === "sd" || xlish.has(current)))) return "maybe";

        if ((current === "anima" && card === "qwen") || (current === "qwen" && card === "anima")) return "maybe";

        return "incompatible";
    }

    function statusTitle(status) {
        return {
            match: "compatible",
            maybe: "maybe compatible",
            incompatible: "not compatible",
            neutral: "unknown compatibility",
        }[status] || "unknown compatibility";
    }

    function applyBadge(card) {
        if (!isSupportedCard(card)) {
            const existing = card.querySelector(".fmb-model-badge");
            if (existing) existing.remove();
            return;
        }

        const page = cardPage(card);
        const detail = cardVersion(card);
        const badge = ensureBadge(card);
        const status = badgeState(detail, page);

        badge.textContent = shortLabel(detail.type);
        badge.dataset.status = status;
        badge.dataset.modelType = detail.type;
        badge.dataset.override = detail.source === "user override" ? "true" : "false";
        badge.title = state.hasType
            ? `Card model: ${detail.type}; current checkpoint model: ${state.currentType}; ${statusTitle(status)}${detail.source ? `; source: ${detail.source}` : ""}${detail.evidence ? ` = ${detail.evidence}` : ""}`
            : `Card model: ${detail.type}; choose a checkpoint base model to compare${detail.source ? `; source: ${detail.source}` : ""}`;
    }

    function applyAllBadges() {
        visibleSupportedCards().forEach(applyBadge);
    }

    async function refreshCardTypes(cards) {
        const missingCards = cards
            .filter(isSupportedCard)
            .map(cardIdentity)
            .filter((item) => item.page && item.name && !state.cardTypes.has(item.key) && !state.loadingKeys.has(item.key));
        const payloadCards = missingCards.slice(0, BATCH_SIZE);
        if (!payloadCards.length) return;

        payloadCards.forEach((item) => state.loadingKeys.add(item.key));
        try {
            const response = await fetch(TYPES_ENDPOINT, {
                method: "POST",
                headers: {"Content-Type": "application/json"},
                body: JSON.stringify({cards: payloadCards}),
            });
            const data = await response.json();
            if (!response.ok || !data.ok) throw new Error(data.error || response.statusText);

            for (const [key, value] of Object.entries(data.types || {})) {
                state.cardTypes.set(key, normalizeDetail(value, "backend"));
            }
        } catch (error) {
            console.warn("[ModelCompatBadges] Card model types are unavailable", error);
        } finally {
            payloadCards.forEach((item) => state.loadingKeys.delete(item.key));
            if (missingCards.length > BATCH_SIZE) setTimeout(scheduleApply, 120);
        }
    }

    function visibleSupportedCards() {
        return Array.from(state.visibleCards).filter((card) => card && card.isConnected && isSupportedCard(card));
    }

    function scheduleApply() {
        if (state.scheduled) return;
        state.scheduled = true;
        const run = async () => {
            state.scheduled = false;
            observeCards();
            const cards = visibleSupportedCards();
            await refreshCardTypes(cards);
            cards.forEach(applyBadge);
        };

        setTimeout(run, 45);
    }

    async function refreshCurrentType() {
        try {
            const response = await fetch(CURRENT_ENDPOINT, {cache: "no-store"});
            const data = await response.json();
            if (!response.ok || !data.ok) throw new Error(data.error || response.statusText);

            state.currentDetail = normalizeDetail(data, "current checkpoint");
            state.currentType = state.currentDetail.type;
            state.hasType = Boolean(data.has_type) && state.currentType !== "Unknown";
            state.checkpoint = data.checkpoint || "";
        } catch (error) {
            console.warn("[ModelCompatBadges] Current checkpoint type is unavailable", error);
            state.currentType = "Unknown";
            state.currentDetail = normalizeDetail("Unknown");
            state.hasType = false;
            state.checkpoint = "";
        }

        visibleSupportedCards().forEach(applyBadge);
    }

    function nodeTouchesCards(node) {
        if (!(node instanceof Element)) return false;
        return Boolean(
            node.matches(".extra-network-cards, .extra-network-cards > .card[data-name]") ||
            node.querySelector(".extra-network-cards, .extra-network-cards > .card[data-name]")
        );
    }

    function setupObserver() {
        if (state.observer) return;
        state.observer = new MutationObserver((mutations) => {
            for (const mutation of mutations) {
                const changed = Array.from(mutation.addedNodes).some(nodeTouchesCards) ||
                    Array.from(mutation.removedNodes).some(nodeTouchesCards);
                if (changed) {
                    scheduleApply();
                    return;
                }
            }
        });
        state.observer.observe(getApp(), {childList: true, subtree: true});
        document.addEventListener("click", closeTypeMenu);
        document.addEventListener("keydown", (event) => {
            if (event.key === "Escape") closeTypeMenu();
        });
        document.addEventListener("click", (event) => {
            const target = event.target instanceof Element ? event.target : null;
            if (target && target.closest(".extra-network-cards[id$='_checkpoints_cards'] > .card[data-name]")) {
                setTimeout(refreshCurrentType, 250);
            }
        }, true);
    }

    function observeCards() {
        const cards = Array.from(getApp().querySelectorAll(".extra-network-cards > .card[data-name]"));
        cards.forEach((card) => {
            if (!isSupportedCard(card)) {
                state.visibleCards.delete(card);
                applyBadge(card);
                return;
            }

            if (!state.cardObserver) {
                state.visibleCards.add(card);
                return;
            }
            if (card.dataset.fmbObserved === "true") return;
            card.dataset.fmbObserved = "true";
            state.cardObserver.observe(card);
        });
    }

    function setupCardObserver() {
        if (state.cardObserver) return;
        if (!("IntersectionObserver" in window)) {
            state.cardObserver = null;
            getApp().querySelectorAll(".extra-network-cards > .card[data-name]").forEach((card) => {
                if (isSupportedCard(card)) state.visibleCards.add(card);
            });
            return;
        }

        state.cardObserver = new IntersectionObserver((entries) => {
            let changed = false;
            entries.forEach((entry) => {
                if (entry.isIntersecting) {
                    state.visibleCards.add(entry.target);
                } else {
                    state.visibleCards.delete(entry.target);
                }
                changed = true;
            });
            if (changed) scheduleApply();
        }, {root: null, rootMargin: "450px 0px"});
    }

    onUiLoaded(() => {
        setupCardObserver();
        setTimeout(refreshCurrentType, 500);
        setupObserver();
    });
})();
