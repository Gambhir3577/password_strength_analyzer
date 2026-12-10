(() => {
    "use strict";

    const body = document.body;
    const modeTabsContainer = document.querySelector(".mode-tabs");
    const modeTabs = document.querySelectorAll(".mode-tab");
    const loginForm = document.getElementById("login-form");
    const registerForm = document.getElementById("register-form");
    const authCard = document.querySelector(".auth-card");
    const authTitle = document.getElementById("auth-title");
    const authSubtitle = document.getElementById("auth-subtitle");
    const alertBox = document.getElementById("auth-alert");
    const alertText = document.getElementById("auth-alert-text");

    const sentinelStatus = document.getElementById("sentinel-status-text");
    const iconLocked = document.getElementById("icon-locked");
    const iconRevealed = document.getElementById("icon-revealed");

    const loginIdentifier = document.getElementById("login-identifier");
    const loginPassword = document.getElementById("login-password");
    const loginCapsBadge = document.getElementById("login-caps-badge");
    const fillDemoBtn = document.getElementById("fill-demo-btn");

    const regPassword = document.getElementById("reg-password");
    const regConfirm = document.getElementById("reg-confirm");
    const regMeterFill = document.getElementById("reg-meter-fill");
    const regStrengthLabel = document.getElementById("reg-strength-label");
    const regMatchHint = document.getElementById("reg-match-hint");

    /* 1. Constellation Background Canvas */
    const canvas = document.getElementById("constellation-canvas");
    const prefersReducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (canvas && !prefersReducedMotion) {
        const ctx = canvas.getContext("2d");
        let width = (canvas.width = window.innerWidth);
        let height = (canvas.height = window.innerHeight);
        const pointer = { x: -9999, y: -9999 };
        const nodeCount = Math.min(55, Math.max(26, Math.floor((width * height) / 28000)));
        const nodes = Array.from({ length: nodeCount }, () => ({
            x: Math.random() * width,
            y: Math.random() * height,
            vx: (Math.random() - 0.5) * 0.45,
            vy: (Math.random() - 0.5) * 0.45,
            r: Math.random() * 1.6 + 1,
        }));

        window.addEventListener("resize", () => {
            width = canvas.width = window.innerWidth;
            height = canvas.height = window.innerHeight;
        });

        window.addEventListener("mousemove", (e) => {
            pointer.x = e.clientX;
            pointer.y = e.clientY;
        });

        const drawFrame = () => {
            ctx.clearRect(0, 0, width, height);
            for (let i = 0; i < nodes.length; i++) {
                const n = nodes[i];
                n.x += n.vx;
                n.y += n.vy;
                if (n.x < 0 || n.x > width) n.vx *= -1;
                if (n.y < 0 || n.y > height) n.vy *= -1;

                ctx.beginPath();
                ctx.arc(n.x, n.y, n.r, 0, Math.PI * 2);
                ctx.fillStyle = "rgba(56, 189, 248, 0.38)";
                ctx.fill();

                for (let j = i + 1; j < nodes.length; j++) {
                    const m = nodes[j];
                    const dx = n.x - m.x;
                    const dy = n.y - m.y;
                    const dist = Math.hypot(dx, dy);
                    if (dist < 135) {
                        ctx.beginPath();
                        ctx.moveTo(n.x, n.y);
                        ctx.lineTo(m.x, m.y);
                        ctx.strokeStyle = `rgba(129, 140, 248, ${(1 - dist / 135) * 0.16})`;
                        ctx.lineWidth = 1;
                        ctx.stroke();
                    }
                }

                const pdx = n.x - pointer.x;
                const pdy = n.y - pointer.y;
                const pdist = Math.hypot(pdx, pdy);
                if (pdist < 160) {
                    ctx.beginPath();
                    ctx.moveTo(n.x, n.y);
                    ctx.lineTo(pointer.x, pointer.y);
                    ctx.strokeStyle = `rgba(16, 185, 129, ${(1 - pdist / 160) * 0.28})`;
                    ctx.lineWidth = 1;
                    ctx.stroke();
                }
            }
            requestAnimationFrame(drawFrame);
        };
        requestAnimationFrame(drawFrame);
    }

    /* 2. Rotating Security Tips */
    const tips = [
        "A 16-character passphrase with 4 random words beats an 8-character complex password against GPU cracking.",
        "Never reuse passwords across services — a single third-party breach compromises every linked account.",
        "CipherVault hashes every password with 310,000 PBKDF2-SHA256 iterations and never stores plaintext.",
        "Predictable substitutions like P@ssw0rd! are already mapped in modern cracking rulebooks.",
    ];
    let tipIdx = 0;
    const tipText = document.getElementById("tip-text");
    const tipCounter = document.getElementById("tip-counter");
    const tipBar = document.getElementById("tip-progress-bar");
    setInterval(() => {
        tipIdx = (tipIdx + 1) % tips.length;
        if (tipText && tipCounter && tipBar) {
            tipText.style.opacity = "0";
            setTimeout(() => {
                tipText.textContent = tips[tipIdx];
                tipCounter.textContent = `0${tipIdx + 1} / 0${tips.length}`;
                tipBar.style.width = `${((tipIdx + 1) / tips.length) * 100}%`;
                tipText.style.opacity = "1";
            }, 220);
        }
    }, 6500);

    /* 3. Sentinel State Helper */
    function setSentinelState(state, label) {
        body.classList.remove("state-typing", "state-revealed", "state-error", "state-success");
        if (state) body.classList.add(state);
        if (sentinelStatus && label) sentinelStatus.textContent = label;
    }

    function showAlert(message) {
        if (!alertBox || !alertText) return;
        alertText.textContent = message;
        alertBox.classList.remove("hidden");
        if (authCard) {
            authCard.classList.remove("shake");
            void authCard.offsetWidth;
            authCard.classList.add("shake");
        }
        setSentinelState("state-error", "ACCESS DENIED • CHECK INPUT");
    }

    function clearAlert() {
        if (alertBox) alertBox.classList.add("hidden");
    }

    /* 4. Mode Switching (Sign In / Create Account) */
    function switchMode(mode) {
        clearAlert();
        const isRegister = mode === "register";
        modeTabsContainer.classList.toggle("is-register", isRegister);
        modeTabs.forEach((tab) => {
            const active = tab.dataset.mode === mode;
            tab.classList.toggle("active", active);
            tab.setAttribute("aria-selected", active ? "true" : "false");
        });
        loginForm.classList.toggle("hidden", isRegister);
        registerForm.classList.toggle("hidden", !isRegister);
        authTitle.textContent = isRegister ? "Create your vault account" : "Welcome back";
        authSubtitle.textContent = isRegister
            ? "Set up an encrypted workspace for personal password audits."
            : "Sign in to access the password analyzer and audit history.";

        const targetPath = isRegister ? "/register" : "/login";
        if (window.location.pathname !== targetPath) {
            window.history.replaceState({}, "", targetPath);
        }
        setSentinelState("", isRegister ? "NEW VAULT REGISTRATION" : "VAULT STANDBY • READY");
    }

    if (body.dataset.initialMode === "register") {
        modeTabsContainer.classList.add("is-register");
    }

    modeTabs.forEach((tab) => {
        tab.addEventListener("click", () => switchMode(tab.dataset.mode));
    });

    /* 5. Password Visibility Toggle & Sentinel Reactivity */
    document.querySelectorAll(".toggle-vis-btn").forEach((btn) => {
        const target = document.getElementById(btn.dataset.target);
        if (target) target.dataset.hasToggle = "true";
        btn.addEventListener("click", () => {
            if (!target) return;
            const revealing = target.type === "password";
            target.type = revealing ? "text" : "password";
            btn.classList.toggle("active", revealing);
            btn.setAttribute("aria-label", revealing ? "Hide password" : "Show password");

            if (iconLocked && iconRevealed) {
                iconLocked.classList.toggle("hidden", revealing);
                iconRevealed.classList.toggle("hidden", !revealing);
            }
            if (revealing) {
                setSentinelState("state-revealed", "VISIBILITY UNLOCKED");
            } else {
                setSentinelState("state-typing", "CIPHER MASKED");
            }
        });
    });

    /* 6. Caps Lock Detector & Typing Feedback */
    [loginPassword, regPassword].forEach((input) => {
        if (!input) return;
        input.addEventListener("focus", () => {
            if (input.type === "password") {
                setSentinelState("state-typing", "CIPHER MASKED");
            }
        });
        input.addEventListener("blur", () => {
            if (!body.classList.contains("state-error") && !body.classList.contains("state-success")) {
                setSentinelState("", "VAULT STANDBY • READY");
            }
        });
        input.addEventListener("keyup", (e) => {
            if (input === loginPassword && loginCapsBadge && typeof e.getModifierState === "function") {
                loginCapsBadge.classList.toggle("hidden", !e.getModifierState("CapsLock"));
            }
        });
    });

    if (loginIdentifier) {
        loginIdentifier.addEventListener("focus", () => {
            setSentinelState("state-typing", "IDENTITY VERIFICATION");
        });
    }

    /* 7. Signup Mini Password Strength & Match Check */
    function scoreQuickPassword(pw) {
        if (!pw) return { pct: 0, label: "Min 8 characters", color: "#64748b" };
        let pts = 0;
        if (pw.length >= 8) pts += 25;
        if (pw.length >= 12) pts += 20;
        if (/[A-Z]/.test(pw)) pts += 15;
        if (/[a-z]/.test(pw)) pts += 10;
        if (/\d/.test(pw)) pts += 15;
        if (/[^A-Za-z0-9]/.test(pw)) pts += 15;
        if (pts < 40) return { pct: Math.max(15, pts), label: "Weak", color: "#f43f5e" };
        if (pts < 70) return { pct: pts, label: "Fair", color: "#f59e0b" };
        if (pts < 90) return { pct: pts, label: "Strong", color: "#38bdf8" };
        return { pct: 100, label: "Very Strong", color: "#10b981" };
    }

    function updateConfirmMatch() {
        if (!regConfirm || !regPassword || !regMatchHint) return;
        if (!regConfirm.value) {
            regMatchHint.textContent = "";
            regMatchHint.className = "match-hint";
            return;
        }
        const matched = regConfirm.value === regPassword.value;
        regMatchHint.textContent = matched ? "Match" : "Mismatch";
        regMatchHint.className = `match-hint ${matched ? "ok" : "bad"}`;
    }

    if (regPassword) {
        regPassword.addEventListener("input", () => {
            const res = scoreQuickPassword(regPassword.value);
            regMeterFill.style.width = `${res.pct}%`;
            regMeterFill.style.background = res.color;
            regStrengthLabel.textContent = res.label;
            regStrengthLabel.style.color = res.color;
            updateConfirmMatch();
        });
    }

    if (regConfirm) {
        regConfirm.addEventListener("input", updateConfirmMatch);
    }

    /* 8. Demo Credential Quick Fill */
    if (fillDemoBtn) {
        fillDemoBtn.addEventListener("click", () => {
            clearAlert();
            loginIdentifier.value = "demo";
            loginPassword.value = "CipherDemo!2026";
            setSentinelState("state-typing", "DEMO CREDENTIALS READY");
            loginIdentifier.focus();
        });
    }

    /* 9. Async Form Submissions with Loading State & Fallback */
    function setButtonLoading(btn, loading) {
        if (!btn) return;
        const label = btn.querySelector(".btn-label");
        const spinner = btn.querySelector(".btn-spinner");
        btn.disabled = loading;
        if (spinner) spinner.classList.toggle("hidden", !loading);
        if (label) label.style.opacity = loading ? "0.75" : "1";
    }

    if (loginForm) {
        loginForm.addEventListener("submit", async (e) => {
            e.preventDefault();
            clearAlert();
            const submitBtn = document.getElementById("login-submit");
            const csrfToken = loginForm.querySelector(".csrf-input")?.value || "";
            const identifier = loginIdentifier.value.trim();
            const password = loginPassword.value;
            const remember = document.getElementById("login-remember")?.checked || false;

            if (!identifier || !password) {
                showAlert("Please enter your username/email and password.");
                return;
            }

            setButtonLoading(submitBtn, true);
            try {
                const resp = await fetch("/api/auth/login", {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json",
                        "X-CSRF-Token": csrfToken,
                    },
                    body: JSON.stringify({ identifier, password, remember, csrf_token: csrfToken }),
                });
                const data = await resp.json();
                if (!resp.ok || !data.ok) {
                    showAlert(data.error || "Unable to sign in.");
                    setButtonLoading(submitBtn, false);
                    return;
                }
                setSentinelState("state-success", "VAULT UNLOCKED • REDIRECTING");
                setTimeout(() => {
                    window.location.href = data.redirect || "/";
                }, 320);
            } catch {
                showAlert("Network error. Please try again.");
                setButtonLoading(submitBtn, false);
            }
        });
    }

    if (registerForm) {
        registerForm.addEventListener("submit", async (e) => {
            e.preventDefault();
            clearAlert();
            const submitBtn = document.getElementById("register-submit");
            const csrfToken = registerForm.querySelector(".csrf-input")?.value || "";
            const username = document.getElementById("reg-username").value.trim();
            const email = document.getElementById("reg-email").value.trim();
            const password = regPassword.value;
            const confirmPassword = regConfirm.value;
            const remember = document.getElementById("reg-remember")?.checked || false;

            if (password.length < 8) {
                showAlert("Password must be at least 8 characters long.");
                return;
            }
            if (password !== confirmPassword) {
                showAlert("Passwords do not match.");
                return;
            }

            setButtonLoading(submitBtn, true);
            try {
                const resp = await fetch("/api/auth/register", {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json",
                        "X-CSRF-Token": csrfToken,
                    },
                    body: JSON.stringify({
                        username,
                        email,
                        password,
                        confirm_password: confirmPassword,
                        remember,
                        csrf_token: csrfToken,
                    }),
                });
                const data = await resp.json();
                if (!resp.ok || !data.ok) {
                    showAlert(data.error || "Unable to create account.");
                    setButtonLoading(submitBtn, false);
                    return;
                }
                setSentinelState("state-success", "VAULT CREATED • ENTERING");
                setTimeout(() => {
                    window.location.href = data.redirect || "/";
                }, 320);
            } catch {
                showAlert("Network error. Please try again.");
                setButtonLoading(submitBtn, false);
            }
        });
    }
})();
