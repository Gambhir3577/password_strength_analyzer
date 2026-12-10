/**
 * CipherEngine — Pure Client-Side Password Strength, CSPRNG & HIBP k-Anonymity Engine.
 *
 * Security & Privacy:
 * - All password analysis runs 100% locally in the browser; passwords are never logged or stored.
 * - Breach checks compute SHA-1 locally via Web Crypto and send ONLY the 5-character hex prefix.
 */
(() => {
    "use strict";

    const COMMON_PASSWORDS = new Set([
        "password", "password1", "password123", "password!", "123456",
        "1234567", "12345678", "123456789", "1234567890", "12345", "1234",
        "111111", "000000", "654321", "qwerty", "qwerty123", "qwertyuiop",
        "abc123", "admin", "admin123", "administrator", "root", "toor",
        "letmein", "welcome", "welcome1", "monkey", "dragon", "baseball",
        "football", "iloveyou", "trustno1", "sunshine", "princess", "charlie",
        "donald", "shadow", "master", "michael", "jennifer", "superman",
        "batman", "ashley", "bailey", "access", "flower", "starwars",
        "harley", "ginger", "buster", "soccer", "killer", "pepper", "cheese",
        "secret", "zaq12wsx", "1q2w3e4r", "1qaz2wsx", "asdfgh", "asdfghjkl",
        "zxcvbn", "zxcvbnm", "test123", "guest", "changeme", "pass123",
        "login", "ninja", "freedom", "mustang", "summer", "winter", "spring",
        "autumn", "coffee", "computer", "internet", "security", "hacker",
        "matrix", "hunter2", "qazwsx", "lovely", "nicole", "daniel",
    ]);

    const KEYBOARD_ROWS = [
        "qwertyuiop",
        "asdfghjkl",
        "zxcvbnm",
        "1234567890",
        "1qaz2wsx3edc4rfv5tgb6yhn7ujm8ik9ol0p",
        "qazwsxedcrfvtgbyhnujmikolp",
    ];

    const LEET_MAP_A = {
        "@": "a", "4": "a", "8": "b", "3": "e", "1": "i", "!": "i",
        "|": "l", "0": "o", "$": "s", "5": "s", "7": "t", "+": "t", "2": "z",
    };
    const LEET_MAP_B = { ...LEET_MAP_A, "1": "l" };

    const PASSPHRASE_WORDS = [
        "anchor", "apricot", "aurora", "badger", "bamboo", "beacon", "binary",
        "breeze", "canyon", "carbon", "castle", "cedar", "cipher", "citadel",
        "cobalt", "comet", "compass", "copper", "coral", "cosmos", "crimson",
        "crystal", "cypress", "dagger", "delta", "desert", "diamond", "dolphin",
        "dynamo", "eclipse", "emerald", "enigma", "equinox", "falcon", "feather",
        "fjord", "flint", "forest", "fossil", "galaxy", "garnet", "gazelle",
        "glacier", "granite", "harbor", "harvest", "hazard", "helium", "horizon",
        "indigo", "island", "ivory", "jackal", "jasper", "jigsaw", "juniper",
        "kestrel", "kinetic", "kingdom", "lantern", "lattice", "laurel", "legend",
        "leopard", "liberty", "lotus", "lunar", "magnet", "marble", "meadow",
        "mercury", "meteor", "mirage", "monarch", "monolith", "mosaic", "nebula",
        "nectar", "nickel", "nimbus", "nomad", "nordic", "obsidian", "ocean",
        "octave", "odyssey", "onyx", "opal", "oracle", "orbit", "orchid",
        "osprey", "oxford", "oxygen", "panther", "paradox", "pebble", "pelican",
        "pendulum", "phantom", "phoenix", "photon", "pioneer", "planet", "plasma",
        "platinum", "polar", "portal", "prism", "pulsar", "pyramid", "python",
        "quantum", "quartz", "quiver", "radium", "raptor", "raven", "reactor",
        "redwood", "relic", "ripple", "rocket", "rubicon", "saffron", "sapphire",
        "saturn", "scarlet", "scepter", "sentinel", "sequoia", "shadow", "shield",
        "sierra", "signal", "silver", "solstice", "sonar", "spectrum", "sphinx",
        "spiral", "spruce", "starlight", "stealth", "sterling", "summit", "sundial",
        "tangent", "tempest", "terra", "thistle", "thunder", "timber", "titan",
        "topaz", "tornado", "torrent", "trident", "trilogy", "tundra", "turbine",
        "twilight", "typhoon", "umbra", "unicorn", "utopia", "valkyrie", "valley",
        "vanguard", "vector", "velvet", "venture", "verdict", "vertex", "vesper",
        "vortex", "voyager", "walnut", "warden", "whisper", "willow", "winter",
        "wizard", "zenith", "zephyr", "zodiac",
    ];

    const SPECIAL_CHARS = "!@#$%^&*()-_=+[]{};:,.<>?/|~";
    const AMBIGUOUS_SET = new Set("Il1O0oB8S5Z2".split(""));

    const DEFAULT_POLICY = {
        min_length: 12,
        require_upper: true,
        require_lower: true,
        require_digit: true,
        require_special: true,
        disallow_common: true,
        disallow_patterns: true,
    };

    function secureRandomInt(maxExclusive) {
        const array = new Uint32Array(1);
        const limit = Math.floor(0xffffffff / maxExclusive) * maxExclusive;
        let val;
        do {
            window.crypto.getRandomValues(array);
            val = array[0];
        } while (val >= limit);
        return val % maxExclusive;
    }

    function secureShuffle(arr) {
        for (let i = arr.length - 1; i > 0; i--) {
            const j = secureRandomInt(i + 1);
            [arr[i], arr[j]] = [arr[j], arr[i]];
        }
        return arr;
    }

    function hasSequentialChars(pw, minRun = 4) {
        const lower = pw.toLowerCase();
        if (lower.length < minRun) return false;
        let asc = 1;
        let desc = 1;
        for (let i = 1; i < lower.length; i++) {
            const a = lower[i - 1];
            const b = lower[i];
            if (/[a-z0-9]/.test(a) && /[a-z0-9]/.test(b)) {
                const diff = b.charCodeAt(0) - a.charCodeAt(0);
                if (diff === 1) {
                    asc += 1;
                    desc = 1;
                } else if (diff === -1) {
                    desc += 1;
                    asc = 1;
                } else {
                    asc = 1;
                    desc = 1;
                }
            } else {
                asc = 1;
                desc = 1;
            }
            if (asc >= minRun || desc >= minRun) return true;
        }
        return false;
    }

    function hasKeyboardWalk(pw, minRun = 4) {
        const lower = pw.toLowerCase();
        for (const row of KEYBOARD_ROWS) {
            const rev = row.split("").reverse().join("");
            for (const seq of [row, rev]) {
                for (let i = 0; i <= seq.length - minRun; i++) {
                    if (lower.includes(seq.slice(i, i + minRun))) return true;
                }
            }
        }
        return false;
    }

    function hasRepeatedPattern(pw) {
        return /(.)\1{2,}/.test(pw) || /(.{2,6})\1+/.test(pw);
    }

    function hasDateOrYear(pw) {
        return /(?:19[5-9]\d|20[0-3]\d)/.test(pw) || /\b\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}\b/.test(pw);
    }

    function translateMap(str, map) {
        return str.split("").map((ch) => map[ch] || ch).join("");
    }

    function detectLeetspeakCommon(pw) {
        const lower = pw.toLowerCase();
        const trimmed = lower.replace(/^[^a-z0-9]+|[^a-z0-9]+$/g, "");
        const stripped = lower.replace(/[^a-z0-9@!$+|]/g, "");
        const alphaStem = trimmed.replace(/\d+$/, "");
        const rawVariants = [lower, trimmed, stripped, alphaStem].filter(Boolean);

        const expanded = new Set();
        for (const variant of rawVariants) {
            for (const map of [LEET_MAP_A, LEET_MAP_B]) {
                const translated = translateMap(variant, map);
                expanded.add(translated);
                expanded.add(translated.replace(/[^a-z]+$/, ""));
                expanded.add(translated.replace(/^[^a-z]+/, ""));
            }
        }
        for (const word of expanded) {
            if (COMMON_PASSWORDS.has(word) && word !== lower) {
                return word;
            }
        }
        return null;
    }

    function formatDuration(seconds) {
        if (seconds < 1) return "Instant";
        if (seconds < 60) return `${Math.floor(seconds)} seconds`;
        const minutes = seconds / 60;
        if (minutes < 60) return `${Math.floor(minutes)} minutes`;
        const hours = minutes / 60;
        if (hours < 24) return `${Math.floor(hours)} hours`;
        const days = hours / 24;
        if (days < 30) return `${Math.floor(days)} days`;
        const months = days / 30.44;
        if (months < 12) return `${Math.floor(months)} months`;
        const years = days / 365.25;
        if (years < 1000) return `${Math.floor(years).toLocaleString()} years`;
        if (years < 1e6) return `${(years / 1000).toFixed(1)}k years`;
        if (years < 1e9) return `${(years / 1e6).toFixed(1)}M years`;
        if (years < 1e12) return `${(years / 1e9).toFixed(1)}B years`;
        return "Centuries+";
    }

    function estimateCrackTimes(entropyBits) {
        if (entropyBits <= 0) {
            return {
                online_throttled: "Instant",
                offline_fast_hash: "Instant",
                gpu_cluster: "Instant",
            };
        }
        const avgGuesses = Math.pow(2, Math.max(0, entropyBits - 1));
        return {
            online_throttled: formatDuration(avgGuesses / 100),
            offline_fast_hash: formatDuration(avgGuesses / 1e10),
            gpu_cluster: formatDuration(avgGuesses / 1e11),
        };
    }

    function evaluatePolicy(pw, flags, policy) {
        const cfg = { ...DEFAULT_POLICY, ...(policy || {}) };
        const minLen = Math.max(4, Math.min(64, Number(cfg.min_length || 12)));
        const checks = [
            { rule: "min_length", label: `Minimum length (${minLen} characters)`, passed: pw.length >= minLen },
        ];
        if (cfg.require_upper) checks.push({ rule: "require_upper", label: "Uppercase letter required", passed: flags.has_upper });
        if (cfg.require_lower) checks.push({ rule: "require_lower", label: "Lowercase letter required", passed: flags.has_lower });
        if (cfg.require_digit) checks.push({ rule: "require_digit", label: "Number required", passed: flags.has_digit });
        if (cfg.require_special) checks.push({ rule: "require_special", label: "Special symbol required", passed: flags.has_special });
        if (cfg.disallow_common) {
            checks.push({
                rule: "disallow_common",
                label: "No common or leetspeak-common passwords",
                passed: !(flags.is_common || flags.has_leetspeak),
            });
        }
        if (cfg.disallow_patterns) {
            checks.push({
                rule: "disallow_patterns",
                label: "No keyboard walks, sequences, or repeats",
                passed: !(flags.has_sequence || flags.has_keyboard_walk || flags.has_repeats),
            });
        }
        const violations = checks.filter((c) => !c.passed).map((c) => c.label);
        return { compliant: violations.length === 0, checks, violations, policy: cfg };
    }

    function analyzePassword(password, options = {}) {
        const pw = password || "";
        const username = (options.username || "").trim().toLowerCase();
        const email = (options.email || "").trim().toLowerCase();
        const policy = options.policy || DEFAULT_POLICY;

        if (!pw) {
            return {
                length: 0,
                unique_chars: 0,
                charset_size: 0,
                pool_entropy_bits: 0,
                entropy_bits: 0,
                crack_times: estimateCrackTimes(0),
                score_5: 0,
                score_100: 0,
                label: "Enter a password",
                warnings: [],
                feedback: ["Type or paste a password above — all scoring runs locally in your browser."],
                criteria: [
                    { id: "length_8", passed: null },
                    { id: "length_12", passed: null },
                    { id: "uppercase", passed: null },
                    { id: "lowercase", passed: null },
                    { id: "digits", passed: null },
                    { id: "special", passed: null },
                    { id: "no_common", passed: null },
                    { id: "no_patterns", passed: null },
                ],
                policy_result: evaluatePolicy("", {
                    has_upper: false, has_lower: false, has_digit: false, has_special: false,
                    is_common: false, has_leetspeak: false, has_sequence: false,
                    has_keyboard_walk: false, has_repeats: false,
                }, policy),
            };
        }

        const length = pw.length;
        const hasUpper = /[A-Z]/.test(pw);
        const hasLower = /[a-z]/.test(pw);
        const hasDigit = /\d/.test(pw);
        const hasSpecial = /[^A-Za-z0-9]/.test(pw);

        const charsetSize =
            (hasLower ? 26 : 0) +
            (hasUpper ? 26 : 0) +
            (hasDigit ? 10 : 0) +
            (hasSpecial ? 32 : 0);

        const uniqueChars = new Set(pw).size;
        const diversityRatio = uniqueChars / length;
        const poolEntropy = charsetSize > 0 ? length * Math.log2(charsetSize) : 0;
        let effectiveEntropy = poolEntropy * (0.55 + 0.45 * diversityRatio);

        const lower = pw.toLowerCase();
        const isCommon = COMMON_PASSWORDS.has(lower);
        const leetBase = detectLeetspeakCommon(pw);
        const hasLeet = leetBase !== null;
        const hasSeq = hasSequentialChars(pw);
        const hasWalk = hasKeyboardWalk(pw);
        const hasRepeat = hasRepeatedPattern(pw);
        const hasDate = hasDateOrYear(pw);

        const idTokens = [];
        if (username.length >= 3) idTokens.push(username);
        if (email.includes("@")) {
            const local = email.split("@")[0];
            if (local.length >= 3) idTokens.push(local);
        }
        const containsIdentity = idTokens.some((tok) => lower.includes(tok));

        let score100 = 0;
        if (length >= 16) score100 += 35;
        else if (length >= 12) score100 += 28;
        else if (length >= 8) score100 += 16;
        else if (length >= 5) score100 += 6;

        if (hasUpper) score100 += 13;
        if (hasLower) score100 += 12;
        if (hasDigit) score100 += 13;
        if (hasSpecial) score100 += 15;
        if (uniqueChars >= 10) score100 += 12;
        else if (uniqueChars >= 6) score100 += 6;

        const warnings = [];
        const feedback = [];

        if (isCommon) {
            score100 = Math.min(score100, 8);
            effectiveEntropy = Math.min(effectiveEntropy, 6.0);
            warnings.push("Exact match for a top commonly breached password.");
            feedback.push("Replace this immediately — attackers try this in the first second.");
        }
        if (hasLeet) {
            score100 = Math.max(0, Math.min(score100, 28) - 10);
            effectiveEntropy = Math.min(effectiveEntropy, 22.0);
            warnings.push(`Predictable leetspeak substitution of common word '${leetBase}'.`);
            feedback.push("Cracking rules automatically test '@' for 'a', '0' for 'o', and '3' for 'e'.");
        }
        if (containsIdentity) {
            score100 = Math.max(0, score100 - 25);
            warnings.push("Contains part of your username or email address.");
            feedback.push("Remove personal identifiers such as your username or email.");
        }
        if (hasSeq) {
            score100 = Math.max(0, score100 - 15);
            effectiveEntropy *= 0.78;
            warnings.push("Contains sequential characters (e.g., 1234 or abcd).");
            feedback.push("Break up predictable alphabetical or numerical sequences.");
        }
        if (hasWalk) {
            score100 = Math.max(0, score100 - 15);
            effectiveEntropy *= 0.78;
            warnings.push("Contains a keyboard walk pattern (e.g., qwerty or asdf).");
            feedback.push("Avoid adjacent keyboard row or diagonal patterns.");
        }
        if (hasRepeat) {
            score100 = Math.max(0, score100 - 12);
            effectiveEntropy *= 0.75;
            warnings.push("Contains repeated characters or chunks (e.g., aaa or abcabc).");
            feedback.push("Avoid repeating characters or short substrings.");
        }
        if (hasDate) {
            score100 = Math.max(0, score100 - 10);
            warnings.push("Includes a date or year pattern (e.g., 1998 or 2026).");
            feedback.push("Avoid birth years or calendar dates, which are easy to guess.");
        }

        if (length < 8) feedback.push("Use at least 12 characters (8 minimum).");
        else if (length < 12) feedback.push("Extend to 12–16+ characters to resist offline GPU cracking.");
        if (!hasUpper) feedback.push("Add uppercase letters (A–Z).");
        if (!hasLower) feedback.push("Add lowercase letters (a–z).");
        if (!hasDigit) feedback.push("Add numbers (0–9).");
        if (!hasSpecial) feedback.push("Add special symbols (e.g., !@#$%^&*).");

        score100 = Math.max(0, Math.min(100, Math.round(score100)));

        let score5;
        let label;
        if (isCommon || score100 < 22) {
            score5 = isCommon ? 0 : 1;
            label = "Very Weak";
        } else if (score100 < 45) {
            score5 = 2;
            label = "Weak";
        } else if (score100 < 68) {
            score5 = 3;
            label = "Fair";
        } else if (score100 < 86) {
            score5 = 4;
            label = "Strong";
        } else {
            score5 = 5;
            label = "Very Strong";
        }

        if (!feedback.length && !warnings.length) {
            feedback.push("High entropy and character diversity — strong resistance against GPU and dictionary attacks.");
        }

        const flags = {
            has_upper: hasUpper,
            has_lower: hasLower,
            has_digit: hasDigit,
            has_special: hasSpecial,
            is_common: isCommon,
            has_leetspeak: hasLeet,
            has_sequence: hasSeq,
            has_keyboard_walk: hasWalk,
            has_repeats: hasRepeat,
            has_date: hasDate,
            contains_identity: containsIdentity,
        };

        const criteria = [
            { id: "length_8", passed: length >= 8 },
            { id: "length_12", passed: length >= 12 },
            { id: "uppercase", passed: hasUpper },
            { id: "lowercase", passed: hasLower },
            { id: "digits", passed: hasDigit },
            { id: "special", passed: hasSpecial },
            { id: "no_common", passed: !(isCommon || hasLeet) },
            { id: "no_patterns", passed: !(hasSeq || hasWalk || hasRepeat || hasDate) },
        ];

        return {
            length,
            unique_chars: uniqueChars,
            charset_size: charsetSize,
            pool_entropy_bits: Number(poolEntropy.toFixed(1)),
            entropy_bits: Number(effectiveEntropy.toFixed(1)),
            crack_times: estimateCrackTimes(effectiveEntropy),
            score_5: score5,
            score_100: score100,
            label,
            warnings,
            feedback,
            criteria,
            flags,
            policy_result: evaluatePolicy(pw, flags, policy),
        };
    }

    function generateCredential(opts = {}) {
        const mode = opts.mode === "passphrase" ? "passphrase" : "random";
        if (mode === "passphrase") {
            const count = Math.max(3, Math.min(8, Number(opts.word_count || 4)));
            const sep = ["-", ".", "_", " "].includes(opts.separator) ? opts.separator : "-";
            const words = [];
            for (let i = 0; i < count; i++) {
                const w = PASSPHRASE_WORDS[secureRandomInt(PASSPHRASE_WORDS.length)];
                words.push(w.charAt(0).toUpperCase() + w.slice(1));
            }
            const suffix = String(10 + secureRandomInt(90));
            return words.join(sep) + sep + suffix;
        }

        const length = Math.max(8, Math.min(64, Number(opts.length || 16)));
        const excludeAmbiguous = Boolean(opts.exclude_ambiguous);
        const filterStr = (s) =>
            excludeAmbiguous ? s.split("").filter((c) => !AMBIGUOUS_SET.has(c)).join("") || s : s;

        const pools = [];
        if (opts.use_upper !== false) pools.push(filterStr("ABCDEFGHIJKLMNOPQRSTUVWXYZ"));
        if (opts.use_lower !== false) pools.push(filterStr("abcdefghijklmnopqrstuvwxyz"));
        if (opts.use_digits !== false) pools.push(filterStr("0123456789"));
        if (opts.use_special !== false) pools.push(filterStr(SPECIAL_CHARS));
        if (pools.length === 0) {
            pools.push(filterStr("abcdefghijklmnopqrstuvwxyz"), filterStr("0123456789"));
        }

        const combined = pools.join("");
        const chars = pools.map((pool) => pool[secureRandomInt(pool.length)]);
        while (chars.length < length) {
            chars.push(combined[secureRandomInt(combined.length)]);
        }
        secureShuffle(chars);
        return chars.slice(0, length).join("");
    }

    async function sha1Hex(text) {
        const bytes = new TextEncoder().encode(text);
        const hashBuffer = await window.crypto.subtle.digest("SHA-1", bytes);
        return Array.from(new Uint8Array(hashBuffer))
            .map((b) => b.toString(16).padStart(2, "0"))
            .join("")
            .toUpperCase();
    }

    async function checkBreachKAnonymity(password) {
        const digest = await sha1Hex(password);
        const prefix = digest.slice(0, 5);
        const suffix = digest.slice(5);

        // Try direct browser k-anonymity call to HIBP first
        try {
            const resp = await fetch(`https://api.pwnedpasswords.com/range/${prefix}`, {
                headers: { "Add-Padding": "true" },
            });
            if (resp.ok) {
                const body = await resp.text();
                let count = 0;
                for (const line of body.split(/\r?\n/)) {
                    const [lineSuffix, lineCount] = line.split(":");
                    if (lineSuffix && lineSuffix.trim().toUpperCase() === suffix) {
                        count = parseInt(lineCount, 10) || 0;
                        break;
                    }
                }
                return { checked: true, breached: count > 0, count, prefix, via: "direct" };
            }
        } catch {
            // Fall through to server prefix proxy (still sends ONLY the 5-char prefix)
        }

        try {
            const proxyResp = await fetch(`/api/breach-prefix/${prefix}`);
            if (proxyResp.ok) {
                const data = await proxyResp.json();
                if (data.checked) {
                    const count = Number((data.suffixes || {})[suffix] || 0);
                    return { checked: true, breached: count > 0, count, prefix, via: "proxy" };
                }
            }
        } catch {
            // Offline or blocked
        }

        return {
            checked: false,
            breached: false,
            count: 0,
            prefix,
            error: "HIBP API unreachable (offline or blocked). Local analysis remains active.",
        };
    }

    window.CipherEngine = {
        DEFAULT_POLICY,
        analyzePassword,
        generateCredential,
        checkBreachKAnonymity,
    };
})();
