(() => {
    "use strict";

    const engine = window.CipherEngine;
    const csrfToken = document.body.dataset.csrf || "";
    const username = document.body.dataset.username || "";
    const email = document.body.dataset.email || "";

    let activePolicy = { ...engine.DEFAULT_POLICY };
    try {
        const parsed = JSON.parse(document.body.dataset.policy || "{}");
        activePolicy = { ...activePolicy, ...parsed };
    } catch {
        // Use defaults
    }

    const pwInput = document.getElementById("password-input");
    const togglePwVis = document.getElementById("toggle-pw-vis");
    const copyPwBtn = document.getElementById("copy-pw-btn");
    const clearPwBtn = document.getElementById("clear-pw-btn");

    const strengthLabel = document.getElementById("strength-label");
    const scoreFraction = document.getElementById("score-fraction");
    const scoreTier = document.getElementById("score-tier");
    const progressbar = document.getElementById("strength-progressbar");
    const segments = document.querySelectorAll(".segmented-bar .seg");

    const metricEntropy = document.getElementById("metric-entropy");
    const metricPoolEntropy = document.getElementById("metric-pool-entropy");
    const metricLength = document.getElementById("metric-length");
    const metricUnique = document.getElementById("metric-unique");
    const crackOnline = document.getElementById("crack-online");
    const crackOffline = document.getElementById("crack-offline");
    const crackGpu = document.getElementById("crack-gpu");

    const warningsBox = document.getElementById("warnings-box");
    const warningsList = document.getElementById("warnings-list");
    const feedbackList = document.getElementById("feedback-list");

    const breachBtn = document.getElementById("breach-check-btn");
    const breachStatusText = document.getElementById("breach-status-text");
    const breachResultPill = document.getElementById("breach-result-pill");

    const genModeBtns = document.querySelectorAll(".gen-mode-btn");
    const randomControls = document.getElementById("random-controls");
    const passphraseControls = document.getElementById("passphrase-controls");
    const genLength = document.getElementById("gen-length");
    const genLengthVal = document.getElementById("gen-length-val");
    const genWords = document.getElementById("gen-words");
    const genWordsVal = document.getElementById("gen-words-val");
    const genSeparator = document.getElementById("gen-separator");
    const generateBtn = document.getElementById("generate-btn");
    const generatedOutput = document.getElementById("generated-output");
    const copyGenBtn = document.getElementById("copy-gen-btn");
    const useGenBtn = document.getElementById("use-gen-btn");

    const policyMinLen = document.getElementById("policy-min-len");
    const policyMinLenVal = document.getElementById("policy-min-len-val");
    const polUpper = document.getElementById("pol-upper");
    const polLower = document.getElementById("pol-lower");
    const polDigit = document.getElementById("pol-digit");
    const polSpecial = document.getElementById("pol-special");
    const polCommon = document.getElementById("pol-common");
    const polPatterns = document.getElementById("pol-patterns");
    const policyBadge = document.getElementById("policy-status-badge");
    const policyViolationsList = document.getElementById("policy-violations-list");
    const savePolicyBtn = document.getElementById("save-policy-btn");
    const presetBtns = document.querySelectorAll(".preset-btn");

    const toastEl = document.getElementById("toast");
    let genMode = "random";
    let lastGenerated = "";
    let toastTimer = null;

    function showToast(msg) {
        if (!toastEl) return;
        toastEl.textContent = msg;
        toastEl.classList.remove("hidden");
        clearTimeout(toastTimer);
        toastTimer = setTimeout(() => toastEl.classList.add("hidden"), 2600);
    }

    function escapeHtml(text) {
        const div = document.createElement("div");
        div.textContent = text;
        return div.innerHTML;
    }

    function readPolicyFromUI() {
        return {
            min_length: Number(policyMinLen.value || 12),
            require_upper: polUpper.checked,
            require_lower: polLower.checked,
            require_digit: polDigit.checked,
            require_special: polSpecial.checked,
            disallow_common: polCommon.checked,
            disallow_patterns: polPatterns.checked,
        };
    }

    function applyPolicyToUI(policy) {
        activePolicy = { ...engine.DEFAULT_POLICY, ...policy };
        policyMinLen.value = activePolicy.min_length;
        policyMinLenVal.textContent = String(activePolicy.min_length);
        polUpper.checked = Boolean(activePolicy.require_upper);
        polLower.checked = Boolean(activePolicy.require_lower);
        polDigit.checked = Boolean(activePolicy.require_digit);
        polSpecial.checked = Boolean(activePolicy.require_special);
        polCommon.checked = Boolean(activePolicy.disallow_common);
        polPatterns.checked = Boolean(activePolicy.disallow_patterns);
    }

    function renderAnalysis() {
        const pw = pwInput.value;
        const result = engine.analyzePassword(pw, {
            username,
            email,
            policy: activePolicy,
        });

        strengthLabel.textContent = result.label;
        strengthLabel.className = "strength-pill " + (result.length ? `tier-${Math.max(1, result.score_5)}` : "neutral");
        scoreFraction.textContent = `${result.score_100} / 100`;
        scoreTier.textContent = `Level ${result.score_5} / 5`;

        if (progressbar) {
            progressbar.setAttribute("aria-valuenow", String(result.score_100));
        }

        segments.forEach((seg) => {
            const idx = Number(seg.dataset.seg);
            seg.className = "seg";
            if (result.length > 0 && idx <= result.score_5) {
                seg.classList.add(`active-${result.score_5}`);
            }
        });

        metricEntropy.textContent = `${result.entropy_bits.toFixed(1)} bits`;
        metricPoolEntropy.textContent = `${result.pool_entropy_bits.toFixed(1)} bits`;
        metricLength.textContent = `${result.length} chars`;
        metricUnique.textContent = `${result.unique_chars} / ${result.charset_size}`;

        crackOnline.textContent = result.crack_times.online_throttled;
        crackOffline.textContent = result.crack_times.offline_fast_hash;
        crackGpu.textContent = result.crack_times.gpu_cluster;

        if (result.warnings.length > 0) {
            warningsBox.classList.remove("hidden");
            warningsList.innerHTML = result.warnings.map((w) => `<li>${escapeHtml(w)}</li>`).join("");
        } else {
            warningsBox.classList.add("hidden");
            warningsList.innerHTML = "";
        }

        result.criteria.forEach((c) => {
            const el = document.querySelector(`.crit-item[data-crit="${c.id}"]`);
            if (!el) return;
            el.classList.remove("passed", "failed");
            if (c.passed === true) el.classList.add("passed");
            if (c.passed === false) el.classList.add("failed");
        });

        feedbackList.innerHTML = result.feedback.map((tip) => `<li>${escapeHtml(tip)}</li>`).join("");

        // Policy evaluation UI
        if (!pw) {
            policyBadge.textContent = "Waiting";
            policyBadge.className = "policy-badge neutral";
            policyViolationsList.classList.add("hidden");
            policyViolationsList.innerHTML = "";
        } else if (result.policy_result.compliant) {
            policyBadge.textContent = "Policy Compliant";
            policyBadge.className = "policy-badge pass";
            policyViolationsList.classList.add("hidden");
            policyViolationsList.innerHTML = "";
        } else {
            const count = result.policy_result.violations.length;
            policyBadge.textContent = `${count} Violation${count > 1 ? "s" : ""}`;
            policyBadge.className = "policy-badge fail";
            policyViolationsList.classList.remove("hidden");
            policyViolationsList.innerHTML = result.policy_result.violations
                .map((v) => `<li>${escapeHtml(v)}</li>`)
                .join("");
        }
    }

    function resetBreachUI() {
        breachResultPill.classList.add("hidden");
        breachResultPill.textContent = "";
        breachStatusText.textContent = "Uses k-anonymity: computes SHA-1 locally and sends only a 5-character hash prefix.";
    }

    /* Input Controls & Accessibility Shortcuts */
    pwInput.addEventListener("input", () => {
        resetBreachUI();
        renderAnalysis();
    });

    pwInput.addEventListener("keydown", (e) => {
        if (e.key === "Escape") {
            pwInput.value = "";
            resetBreachUI();
            renderAnalysis();
        }
    });

    togglePwVis.addEventListener("click", () => {
        const hidden = pwInput.type === "password";
        pwInput.type = hidden ? "text" : "password";
        togglePwVis.textContent = hidden ? "Hide" : "Show";
        togglePwVis.setAttribute("aria-pressed", hidden ? "true" : "false");
        togglePwVis.setAttribute("aria-label", hidden ? "Hide password" : "Show password");
    });

    copyPwBtn.addEventListener("click", async () => {
        if (!pwInput.value) {
            showToast("Enter a password first.");
            return;
        }
        try {
            await navigator.clipboard.writeText(pwInput.value);
            showToast("Password copied to clipboard.");
        } catch {
            showToast("Clipboard permission unavailable.");
        }
    });

    clearPwBtn.addEventListener("click", () => {
        pwInput.value = "";
        resetBreachUI();
        renderAnalysis();
        pwInput.focus();
    });

    /* HIBP k-Anonymity Breach Check */
    breachBtn.addEventListener("click", async () => {
        const pw = pwInput.value;
        if (!pw) {
            showToast("Enter a password to check against known breaches.");
            pwInput.focus();
            return;
        }
        breachBtn.disabled = true;
        breachBtn.textContent = "Checking...";
        try {
            const res = await engine.checkBreachKAnonymity(pw);
            breachResultPill.classList.remove("hidden", "safe", "pwned", "offline");
            if (!res.checked) {
                breachResultPill.classList.add("offline");
                breachResultPill.textContent = res.error || "Breach lookup unavailable offline.";
            } else if (res.breached) {
                breachResultPill.classList.add("pwned");
                breachResultPill.textContent = `Exposed in known breaches (${res.count.toLocaleString()} occurrences). Prefix queried: ${res.prefix}`;
            } else {
                breachResultPill.classList.add("safe");
                breachResultPill.textContent = `Not found in Have I Been Pwned corpus. Prefix queried: ${res.prefix}`;
            }
            breachStatusText.textContent = `Queried SHA-1 prefix ${res.prefix}***** (${res.via || "local"} k-anonymity).`;
        } finally {
            breachBtn.disabled = false;
            breachBtn.textContent = "Check Breaches";
        }
    });

    /* Generator Controls */
    genModeBtns.forEach((btn) => {
        btn.addEventListener("click", () => {
            genMode = btn.dataset.genMode;
            genModeBtns.forEach((b) => {
                const active = b === btn;
                b.classList.toggle("active", active);
                b.setAttribute("aria-selected", active ? "true" : "false");
            });
            randomControls.classList.toggle("hidden", genMode !== "random");
            passphraseControls.classList.toggle("hidden", genMode !== "passphrase");
        });
    });

    genLength.addEventListener("input", () => {
        genLengthVal.textContent = genLength.value;
    });

    genWords.addEventListener("input", () => {
        genWordsVal.textContent = genWords.value;
    });

    generateBtn.addEventListener("click", () => {
        const generated = engine.generateCredential({
            mode: genMode,
            length: Number(genLength.value),
            word_count: Number(genWords.value),
            separator: genSeparator.value,
            use_upper: document.getElementById("gen-upper").checked,
            use_lower: document.getElementById("gen-lower").checked,
            use_digits: document.getElementById("gen-digits").checked,
            use_special: document.getElementById("gen-special").checked,
            exclude_ambiguous: document.getElementById("gen-ambiguous").checked,
        });
        lastGenerated = generated;
        generatedOutput.textContent = generated;
    });

    copyGenBtn.addEventListener("click", async () => {
        if (!lastGenerated) return;
        try {
            await navigator.clipboard.writeText(lastGenerated);
            showToast("Copied generated credential to clipboard.");
        } catch {
            showToast("Clipboard permission unavailable.");
        }
    });

    useGenBtn.addEventListener("click", () => {
        if (!lastGenerated) return;
        pwInput.value = lastGenerated;
        resetBreachUI();
        renderAnalysis();
        pwInput.focus();
        showToast("Loaded generated credential into analyzer.");
    });

    /* Policy Presets & Persistence */
    const PRESETS = {
        nist: {
            min_length: 8,
            require_upper: false,
            require_lower: false,
            require_digit: false,
            require_special: false,
            disallow_common: true,
            disallow_patterns: true,
        },
        balanced: {
            min_length: 12,
            require_upper: true,
            require_lower: true,
            require_digit: true,
            require_special: true,
            disallow_common: true,
            disallow_patterns: true,
        },
        strict: {
            min_length: 16,
            require_upper: true,
            require_lower: true,
            require_digit: true,
            require_special: true,
            disallow_common: true,
            disallow_patterns: true,
        },
    };

    presetBtns.forEach((btn) => {
        btn.addEventListener("click", () => {
            const preset = PRESETS[btn.dataset.preset];
            if (!preset) return;
            applyPolicyToUI(preset);
            renderAnalysis();
            showToast(`Applied ${btn.textContent} policy preset.`);
        });
    });

    [policyMinLen, polUpper, polLower, polDigit, polSpecial, polCommon, polPatterns].forEach((el) => {
        el.addEventListener("input", () => {
            policyMinLenVal.textContent = policyMinLen.value;
            activePolicy = readPolicyFromUI();
            renderAnalysis();
        });
    });

    savePolicyBtn.addEventListener("click", async () => {
        activePolicy = readPolicyFromUI();
        savePolicyBtn.disabled = true;
        try {
            const resp = await fetch("/api/policy", {
                method: "PUT",
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRF-Token": csrfToken,
                },
                body: JSON.stringify({ ...activePolicy, csrf_token: csrfToken }),
            });
            if (resp.ok) {
                showToast("Custom policy saved to your account.");
            } else {
                showToast("Could not save policy preferences.");
            }
        } catch {
            showToast("Network error saving policy.");
        } finally {
            savePolicyBtn.disabled = false;
        }
    });

    applyPolicyToUI(activePolicy);
    renderAnalysis();
})();
