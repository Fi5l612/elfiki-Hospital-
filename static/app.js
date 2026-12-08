// =====================================================
// app.js — Client behavior for Elfiki-hospital (v2)
//   1. Saved display & accessibility preferences
//   2. Header scroll state, responsive popover nav & scroll reveals
//   3. Homepage Quick-Booking Dock & Filterable Specialists Tabs
//   4. AI reader (ElevenLabs / browser speech fallback)
//   5. Settings page sliders
//   6. Form helpers & accessible :user-invalid ARIA sync
//   7. Interactive month calendar
//   8. Book an Appointment (+ live 3-step stepper & Appointment Pass)
//   9. Book a Visit (+ privacy lookup & timeline)
// =====================================================
"use strict";

const TEXT = window.I18N || {};
const tr = (key) => TEXT[key] || key;
const LANG = document.documentElement.lang || "en";

function esc(value) {
    return String(value).replace(/[&<>"']/g, (c) =>
        ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}


// =====================================================
// 1. SAVED SETTINGS (localStorage)
// =====================================================
const DEFAULT_PREFS = { theme: "light", ai: false, textSize: 100, guiSize: 100, volume: 80, brightness: 100 };

function loadPrefs() {
    try {
        return { ...DEFAULT_PREFS, ...JSON.parse(localStorage.getItem("prefs")) };
    } catch (e) {
        return { ...DEFAULT_PREFS };
    }
}

let prefs = loadPrefs();

function savePrefs() {
    try {
        localStorage.setItem("prefs", JSON.stringify(prefs));
    } catch (e) {
        // Storage blocked: keep applying preferences in-memory
    }
}

function applyPrefs() {
    const html = document.documentElement;
    const theme = prefs.theme === "dark" ? "dark" : "light";
    html.dataset.theme = theme;
    const schemeMeta = document.querySelector('meta[name="color-scheme"]');
    if (schemeMeta) schemeMeta.content = theme;
    const fav = document.getElementById("siteFavicon");
    if (fav) fav.href = theme === "dark" ? fav.dataset.darkHref : fav.dataset.lightHref;
    html.style.fontSize = prefs.textSize + "%";
    html.style.zoom = prefs.guiSize === 100 ? "" : String(prefs.guiSize / 100);
    html.style.filter = prefs.brightness < 100 ? `brightness(${prefs.brightness}%)` : "";
}


// =====================================================
// 2. HEADER SCROLL STATE, POPOVER NAV & SCROLL REVEALS
// =====================================================
const siteHeader = document.getElementById("siteHeader");
const siteMenu = document.getElementById("site-menu");

if (siteHeader) {
    let wasScrolled = false;
    const updateScrollState = () => {
        const scrolled = window.scrollY > 18;
        if (scrolled !== wasScrolled) {
            wasScrolled = scrolled;
            siteHeader.classList.toggle("is-scrolled", scrolled);
        }
    };
    window.addEventListener("scroll", updateScrollState, { passive: true });
    updateScrollState();
}

// Responsive navigation: inline bar when all links fit, native popover when narrow
if (siteHeader && siteMenu) {
    // Old browsers without popover support keep the normal inline menu (no outside script is loaded)
    const supportsPopover = Object.hasOwn(HTMLElement.prototype, "popover");

    const headerInner = siteHeader.querySelector(".header-inner");
    let lastHeaderWidth = 0;
    let isSyncingNav = false;

    function syncNavLayout(force = false) {
        if (!headerInner || isSyncingNav) return;
        const currentWidth = siteHeader.clientWidth;
        // Skip redundant forced layout reads when header width has not changed
        if (!force && currentWidth === lastHeaderWidth) return;
        const wasWide = siteHeader.classList.contains("is-wide");
        if (!force && !wasWide && currentWidth <= lastHeaderWidth && lastHeaderWidth > 0) return;

        isSyncingNav = true;
        lastHeaderWidth = currentWidth;

        const wasOpen = siteMenu.hasAttribute("popover") && siteMenu.matches(":popover-open");
        siteHeader.classList.add("is-measuring");
        siteHeader.classList.add("is-wide");
        siteMenu.removeAttribute("popover");

        const fits = headerInner.scrollWidth <= headerInner.clientWidth + 1;
        if (!fits && supportsPopover) {
            siteHeader.classList.remove("is-wide");
            siteMenu.setAttribute("popover", "auto");
            if (wasOpen && typeof siteMenu.showPopover === "function") {
                try { siteMenu.showPopover(); } catch (e) {}
            }
        }
        requestAnimationFrame(() => {
            siteHeader.classList.remove("is-measuring");
            isSyncingNav = false;
        });
    }

    // Observe only the header width (never siteMenu, which syncNavLayout mutates)
    const ro = new ResizeObserver(() => syncNavLayout(false));
    ro.observe(siteHeader);
    if (document.fonts && document.fonts.ready) {
        document.fonts.ready.then(() => syncNavLayout(true));
    }
    syncNavLayout(true);
}

// One-shot IntersectionObserver reveals: animates once on entry, then unobserves completely
// so scrolling back up and down does zero extra compositor work.
if (matchMedia("(prefers-reduced-motion: no-preference)").matches) {
    const revealEls = document.querySelectorAll("[data-reveal]");
    if (revealEls.length && "IntersectionObserver" in window) {
        const io = new IntersectionObserver((entries) => {
            entries.forEach((entry) => {
                if (entry.isIntersecting) {
                    const el = entry.target;
                    el.classList.add("reveal-visible");
                    el.classList.remove("reveal-pending");
                    io.unobserve(el);
                }
            });
        }, { threshold: 0.08, rootMargin: "0px 0px -30px 0px" });

        revealEls.forEach((el) => {
            const rect = el.getBoundingClientRect();
            if (rect.top > window.innerHeight * 0.96) {
                el.classList.add("reveal-pending");
                io.observe(el);
            }
        });
    }
}

const themeButton = document.getElementById("themeToggle");
if (themeButton) {
    themeButton.setAttribute("aria-pressed", String(prefs.theme === "dark"));
    themeButton.addEventListener("click", () => {
        prefs.theme = prefs.theme === "dark" ? "light" : "dark";
        themeButton.setAttribute("aria-pressed", String(prefs.theme === "dark"));
        savePrefs();
        applyPrefs();
    });
}

const aiToggle = document.getElementById("aiToggle");
if (aiToggle) {
    aiToggle.checked = prefs.ai;
    aiToggle.addEventListener("change", () => {
        prefs.ai = aiToggle.checked;
        savePrefs();
        if (prefs.ai) {
            speak(tr("ai_on") + " " + pageSummary());
        } else {
            stopSpeaking();
        }
    });
}


// =====================================================
// 3. HOMEPAGE QUICK-BOOKING DOCK & SPECIALIST FILTER TABS
// =====================================================
const quickBookForm = document.getElementById("quickBookForm");
if (quickBookForm) {
    const qbDept = document.getElementById("qb_dept");
    const qbDoctor = document.getElementById("qb_doctor");

    function filterQuickDoctors() {
        const dept = qbDept.value;
        for (const opt of qbDoctor.options) {
            if (!opt.value) continue;
            const match = !dept || opt.dataset.dept === dept;
            opt.hidden = !match;
            opt.disabled = !match;
        }
        const selected = qbDoctor.selectedOptions[0];
        if (selected && selected.disabled) qbDoctor.value = "";
    }

    qbDept.addEventListener("change", filterQuickDoctors);
    filterQuickDoctors();
}

const doctorTabs = document.getElementById("doctorFilterTabs");
const doctorGrid = document.getElementById("doctorGrid");
if (doctorTabs && doctorGrid) {
    const tabs = [...doctorTabs.querySelectorAll('[role="tab"]')];
    const cards = [...doctorGrid.querySelectorAll(".doctor-card")];
    const galleries = [...document.querySelectorAll(".spec-gallery")];
    const slider = doctorTabs.querySelector(".tab-slider");

    function positionSlider(activeTab) {
        if (!slider || !activeTab) return;
        // Pure layout coordinates (offsetLeft/offsetWidth) stay 100% exact in both LTR and RTL even under zoom
        slider.style.width = `${activeTab.offsetWidth}px`;
        slider.style.transform = `translate3d(${activeTab.offsetLeft}px, 0, 0)`;
        slider.classList.add("is-ready");
        doctorTabs.classList.add("has-slider");
    }

    function activateTab(activeTab) {
        const filter = activeTab.dataset.filter;
        tabs.forEach((tab) => {
            tab.setAttribute("aria-selected", String(tab === activeTab));
        });
        positionSlider(activeTab);

        // Patient photos: only for one specialty, never for "All specialties"
        galleries.forEach((gallery) => {
            gallery.hidden = filter === "all" || gallery.dataset.dept !== filter;
        });

        let shownIdx = 0;
        cards.forEach((card) => {
            const visible = filter === "all" || card.dataset.dept === filter;
            card.hidden = !visible;
            if (visible) {
                card.classList.remove("is-filtered-in");
                card.style.animationDelay = `${Math.min(shownIdx, 6) * 42}ms`;
                void card.offsetWidth;
                card.classList.add("is-filtered-in");
                shownIdx++;
            }
        });
    }

    tabs.forEach((tab, index) => {
        tab.addEventListener("click", () => activateTab(tab));
        tab.addEventListener("keydown", (event) => {
            const isRtl = document.documentElement.dir === "rtl";
            let nextIndex = null;
            if (event.key === "ArrowRight") nextIndex = (index + (isRtl ? -1 : 1) + tabs.length) % tabs.length;
            else if (event.key === "ArrowLeft") nextIndex = (index + (isRtl ? 1 : -1) + tabs.length) % tabs.length;
            else if (event.key === "Home") nextIndex = 0;
            else if (event.key === "End") nextIndex = tabs.length - 1;
            if (nextIndex !== null) {
                event.preventDefault();
                tabs[nextIndex].focus();
                activateTab(tabs[nextIndex]);
            }
        });
    });

    const initialTab = tabs.find((t) => t.getAttribute("aria-selected") === "true") || tabs[0];
    if (initialTab) {
        const syncSlider = () => {
            const current = tabs.find((t) => t.getAttribute("aria-selected") === "true") || initialTab;
            positionSlider(current);
        };
        requestAnimationFrame(syncSlider);
        if (document.fonts && document.fonts.ready) {
            document.fonts.ready.then(syncSlider);
        }
        if ("ResizeObserver" in window) {
            new ResizeObserver(syncSlider).observe(doctorTabs);
        } else {
            window.addEventListener("resize", syncSlider, { passive: true });
        }
    }
}


// =====================================================
// 4. AI READER (ElevenLabs / browser fallback)
// =====================================================
let currentAudio = null;
let speakRequest = 0;

function stopSpeaking() {
    speakRequest++;
    if (currentAudio) {
        currentAudio.pause();
        currentAudio = null;
    }
    if ("speechSynthesis" in window) speechSynthesis.cancel();
}

function browserVoice(text, volume) {
    if (!("speechSynthesis" in window)) return;
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = LANG === "ar" ? "ar-SA" : "en-US";
    utterance.volume = volume;
    speechSynthesis.speak(utterance);
}

async function speak(text) {
    text = (text || "").replace(/\s+/g, " ").trim().slice(0, 600);
    if (!text) return;
    stopSpeaking();
    const myRequest = speakRequest;
    const volume = prefs.volume / 100;
    if (volume === 0) return;

    let audioBlob = null;
    try {
        const csrfMeta = document.querySelector('meta[name="csrf-token"]');
        const response = await fetch("/api/tts", {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "X-CSRF-Token": csrfMeta ? csrfMeta.content : "",
            },
            body: JSON.stringify({ text }),
        });
        if (response.ok) audioBlob = await response.blob();
    } catch (e) {
        // Fallback to browser synthesis
    }
    if (myRequest !== speakRequest) return;

    if (audioBlob) {
        currentAudio = new Audio(URL.createObjectURL(audioBlob));
        currentAudio.volume = volume;
        currentAudio.play().catch(() => {});
    } else {
        browserVoice(text, volume);
    }
}

function pageSummary() {
    const parts = [...document.querySelectorAll(".message")].map((m) => m.innerText);
    const heading = document.querySelector("main h1");
    if (heading) parts.push(heading.innerText);
    return parts.join(". ");
}

const READABLE = "h1, h2, h3, p, label, th, td, li, .dept-card, .doctor-card, .utility-link, .slot, .patient-card, .message, .cal-day";
document.addEventListener("click", (event) => {
    if (!prefs.ai) return;
    if (event.target.closest(".topbar, .site-header, input, select, textarea")) return;
    const element = event.target.closest(READABLE);
    if (element) speak(element.innerText);
});

if (prefs.ai) speak(pageSummary());


// =====================================================
// 5. SETTINGS PAGE
// =====================================================
const settingsForm = document.getElementById("settingsForm");
if (settingsForm) {
    const sliders = settingsForm.querySelectorAll("input[data-pref]");

    function showSliderValues() {
        sliders.forEach((slider) => {
            slider.value = prefs[slider.dataset.pref];
            slider.nextElementSibling.textContent = slider.value + "%";
        });
    }

    sliders.forEach((slider) => {
        slider.addEventListener("input", () => {
            prefs[slider.dataset.pref] = Number(slider.value);
            slider.nextElementSibling.textContent = slider.value + "%";
            savePrefs();
            applyPrefs();
        });
    });

    document.getElementById("testVoice").addEventListener("click", () => speak(tr("test_voice_text")));

    document.getElementById("resetPrefs").addEventListener("click", () => {
        prefs = { ...DEFAULT_PREFS, theme: prefs.theme, ai: prefs.ai };
        savePrefs();
        applyPrefs();
        showSliderValues();
    });

    showSliderValues();
}


// =====================================================
// 6. FORM HELPERS & ACCESSIBLE :user-invalid ARIA SYNC
// =====================================================
document.querySelectorAll("input[data-min-digits]").forEach((input) => {
    const check = () => {
        const digits = input.value.replace(/\D/g, "").length;
        const emptyAllowed = input.hasAttribute("data-optional") && input.value.trim() === "";
        const ok = emptyAllowed || digits >= Number(input.dataset.minDigits);
        input.setCustomValidity(ok ? "" : tr("phone_short"));
    };
    input.addEventListener("input", check);
    check();
});

if (CSS.supports("selector(:user-invalid)")) {
    const syncAria = (el) => {
        if (!el || !el.matches?.("input, select, textarea")) return;
        el.setAttribute("aria-invalid", el.matches(":user-invalid") ? "true" : "false");
    };
    document.querySelectorAll("input, select, textarea").forEach((el) => el.setAttribute("aria-invalid", "false"));
    document.addEventListener("blur", (e) => syncAria(e.target), true);
    document.addEventListener("input", (e) => syncAria(e.target));
    document.addEventListener("change", (e) => syncAria(e.target), true);
    document.addEventListener("invalid", (e) => syncAria(e.target), true);
}

document.querySelectorAll("select[data-room-for]").forEach((select) => {
    const room = document.getElementById(select.dataset.roomFor);
    if (!room) return;
    select.addEventListener("change", () => {
        room.placeholder = select.value === "CRITICAL" ? "ICU-03" : "Ward A-14";
        room.maxLength = select.value === "CRITICAL" ? 20 : 50;
    });
});

document.addEventListener("submit", (event) => {
    const message = event.target.dataset.confirm;
    if (message && !confirm(message)) event.preventDefault();
});

function showFormError(text) {
    const box = document.getElementById("formError");
    if (!box) return;
    box.textContent = text;
    box.hidden = false;
    box.scrollIntoView({ behavior: "smooth", block: "center" });
}

function hideFormError() {
    const box = document.getElementById("formError");
    if (box) box.hidden = true;
}

function renderSlots(box, slots, fieldName) {
    if (!slots.length || !slots.some((s) => s.available)) {
        box.innerHTML = `<p class="hint">${esc(tr("no_slots"))}</p>`;
        return;
    }
    box.innerHTML = slots.map((s, idx) => `
        <label class="slot ${s.available ? "" : "slot-off"}" style="animation-delay:${Math.min(idx, 10) * 28}ms">
            <input type="radio" name="${fieldName}" value="${s.time}" data-label="${esc(s.label)}" ${s.available ? "" : "disabled"} required>
            <span>${esc(s.label)}${s.available ? "" : `<small>${esc(s.reason)}</small>`}</span>
        </label>`).join("");
}


// =====================================================
// 7. CALENDAR
// =====================================================
function isoDate(d) {
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

function createCalendar(container, input, onPick) {
    const today = new Date();
    today.setHours(0, 0, 0, 0);
    let shown = new Date(today.getFullYear(), today.getMonth(), 1);

    const maxDays = Number(container.dataset.maxDays) || 365;
    const lastDay = new Date(today.getFullYear(), today.getMonth(), today.getDate() + maxDays);
    const closedDays = (container.dataset.closedDays || "").split(",").filter(Boolean).map(Number);
    const isOpen = (d) => d >= today && d <= lastDay && !closedDays.includes(d.getDay());

    const locale = LANG === "ar" ? "ar-u-nu-latn-ca-gregory" : "en";
    const monthName = new Intl.DateTimeFormat(locale, { month: "long", year: "numeric" });
    const weekdayName = new Intl.DateTimeFormat(locale, { weekday: "short" });
    const fullDate = new Intl.DateTimeFormat(locale, { weekday: "long", day: "numeric", month: "long", year: "numeric" });

    function render(focusDate) {
        const year = shown.getFullYear();
        const month = shown.getMonth();
        const daysInMonth = new Date(year, month + 1, 0).getDate();
        const isCurrentMonth = year === today.getFullYear() && month === today.getMonth();
        const isLastMonth = new Date(year, month + 1, 1) > lastDay;

        let html = `
            <div class="cal-head">
                <button type="button" class="cal-nav" data-step="-1" aria-label="${esc(tr("prev_month"))}" ${isCurrentMonth ? "disabled" : ""}>&lsaquo;</button>
                <strong>${esc(monthName.format(shown))}</strong>
                <button type="button" class="cal-nav" data-step="1" aria-label="${esc(tr("next_month"))}" ${isLastMonth ? "disabled" : ""}>&rsaquo;</button>
            </div>
            <div class="cal-grid">`;

        for (let i = 0; i < 7; i++) {
            html += `<span class="cal-weekday">${esc(weekdayName.format(new Date(2023, 0, 1 + i)))}</span>`;
        }
        for (let i = 0; i < shown.getDay(); i++) html += "<span></span>";
        for (let day = 1; day <= daysInMonth; day++) {
            const d = new Date(year, month, day);
            const iso = isoDate(d);
            const classes = ["cal-day"];
            if (iso === isoDate(today)) classes.push("cal-today");
            if (iso === input.value) classes.push("cal-selected");
            html += `<button type="button" class="${classes.join(" ")}" data-date="${iso}"
                        aria-pressed="${iso === input.value}" ${isOpen(d) ? "" : "disabled"}>${day}</button>`;
        }
        html += "</div>";
        if (input.value) {
            html += `<p class="cal-picked">${esc(tr("selected_date"))}: <strong>${esc(fullDate.format(new Date(input.value + "T00:00")))}</strong></p>`;
        }
        container.innerHTML = html;

        if (focusDate) {
            const button = container.querySelector(`[data-date="${focusDate}"]`);
            if (button) button.focus();
        }
    }

    container.addEventListener("click", (event) => {
        const nav = event.target.closest(".cal-nav");
        if (nav && !nav.disabled) {
            shown = new Date(shown.getFullYear(), shown.getMonth() + Number(nav.dataset.step), 1);
            render();
            return;
        }
        const day = event.target.closest(".cal-day");
        if (day && !day.disabled) {
            input.value = day.dataset.date;
            render(input.value);
            onPick(input.value);
        }
    });

    render();
}


// =====================================================
// 8. BOOK AN APPOINTMENT (+ STEPPER & APPOINTMENT PASS)
// =====================================================
const apptForm = document.getElementById("apptForm");
if (apptForm) {
    const nameInput = document.getElementById("patient_name");
    const phoneInput = document.getElementById("phone");
    const deptSelect = document.getElementById("dept_id");
    const doctorSelect = document.getElementById("doctor_id");
    const dateInput = document.getElementById("date");
    const slotsBox = document.getElementById("apptSlots");
    const stepper = document.getElementById("apptStepper");

    const sumPatient = document.getElementById("sumPatient");
    const sumDept = document.getElementById("sumDept");
    const sumDoctor = document.getElementById("sumDoctor");
    const sumDate = document.getElementById("sumDate");
    const sumTime = document.getElementById("sumTime");

    function setPassValue(el, val, empty) {
        if (!el) return;
        const next = val || empty;
        const changed = el.textContent !== next;
        const filled = Boolean(val);
        el.textContent = next;
        el.classList.toggle("is-updated", filled);
        if (changed && filled) {
            el.classList.remove("pass-flash");
            void el.offsetWidth;
            el.classList.add("pass-flash");
        }
    }

    function updateStepper() {
        if (!stepper) return;
        const step1Done = Boolean(nameInput.value.trim()) && phoneInput.value.replace(/\D/g, "").length >= 10;
        const step2Done = Boolean(deptSelect.value) && Boolean(doctorSelect.value);
        const step3Done = Boolean(dateInput.value) && Boolean(apptForm.querySelector('input[name="time"]:checked'));
        const done = [step1Done, step2Done, step3Done];
        const activeIdx = done.indexOf(false);

        stepper.querySelectorAll(".stepper-item").forEach((item, idx) => {
            item.classList.toggle("is-done", done[idx]);
            item.classList.toggle("is-active", idx === activeIdx);
            const dot = item.querySelector(".stepper-dot");
            if (dot) dot.textContent = done[idx] ? "✓" : String(idx + 1);
        });
    }

    function updateSummary() {
        const empty = tr("summary_empty");
        setPassValue(sumPatient, nameInput.value.trim(), empty);
        const deptOpt = deptSelect.selectedOptions[0];
        setPassValue(sumDept, deptSelect.value && deptOpt ? deptOpt.textContent.trim() : "", empty);
        const docOpt = doctorSelect.selectedOptions[0];
        setPassValue(sumDoctor, doctorSelect.value && docOpt ? docOpt.textContent.trim() : "", empty);
        setPassValue(sumDate, dateInput.value, empty);
        const picked = apptForm.querySelector('input[name="time"]:checked');
        setPassValue(sumTime, picked ? (picked.dataset.label || picked.value) : "", empty);
        updateStepper();
    }

    function filterDoctors(preferredDoctorId) {
        const visible = [];
        for (const option of doctorSelect.options) {
            if (!option.value) continue;
            const show = option.dataset.dept === deptSelect.value;
            option.hidden = !show;
            option.disabled = !show;
            if (show) visible.push(option);
        }
        if (preferredDoctorId && visible.some((opt) => opt.value === String(preferredDoctorId))) {
            doctorSelect.value = String(preferredDoctorId);
        } else {
            doctorSelect.value = visible.length === 1 ? visible[0].value : "";
        }
        updateSummary();
        loadSlots();
    }

    async function loadSlots() {
        hideFormError();
        updateSummary();
        if (!doctorSelect.value || !dateInput.value) {
            slotsBox.innerHTML = `<p class="hint">${esc(tr("pick_doctor_date"))}</p>`;
            return;
        }
        slotsBox.innerHTML = `<p class="hint">${esc(tr("loading"))}</p>`;
        try {
            const url = `/api/appointment-slots?doctor_id=${encodeURIComponent(doctorSelect.value)}&date=${dateInput.value}`;
            const response = await fetch(url);
            const data = await response.json();
            if (!response.ok) throw new Error(data.error);
            renderSlots(slotsBox, data.slots, "time");
            updateSummary();
        } catch (e) {
            slotsBox.innerHTML = `<p class="hint error-text">${esc(tr("error_loading"))}</p>`;
        }
    }

    nameInput.addEventListener("input", updateSummary);
    phoneInput.addEventListener("input", updateSummary);
    deptSelect.addEventListener("change", () => filterDoctors(""));
    doctorSelect.addEventListener("change", loadSlots);
    slotsBox.addEventListener("change", () => {
        hideFormError();
        updateSummary();
    });
    createCalendar(apptForm.querySelector("[data-calendar-for]"), dateInput, loadSlots);
    filterDoctors(apptForm.dataset.initialDoctor || "");

    apptForm.addEventListener("submit", (event) => {
        if (!dateInput.value) {
            event.preventDefault();
            showFormError(tr("pick_date"));
        } else if (!apptForm.querySelector('input[name="time"]:checked')) {
            event.preventDefault();
            showFormError(tr("pick_time"));
        }
    });
}


// =====================================================
// 9. BOOK A VISIT
// =====================================================
const visitForm = document.getElementById("visitForm");
if (visitForm) {
    const dateInput = document.getElementById("date");
    const patientsBox = document.getElementById("visitPatients");
    const slotsBox = document.getElementById("visitSlots");
    let patients = [];

    function timelinePosition(hm) {
        const [h, m] = hm.split(":").map(Number);
        const minutes = h * 60 + m;
        if (minutes < 13 * 60) return { part: 0, percent: ((minutes - 600) / 180) * 100 };
        return { part: 1, percent: ((minutes - 960) / 240) * 100 };
    }

    function patientCard(p) {
        const dots = [[], []];
        p.visits.forEach((hm, i) => {
            const pos = timelinePosition(hm);
            dots[pos.part].push(`<span class="tl-dot" style="inset-inline-start:${pos.percent}%" title="${esc(p.visit_labels[i])}"></span>`);
        });
        return `
            <label class="patient-card ${p.critical ? "is-critical" : ""}">
                <input type="radio" name="patient_id" value="${p.id}" ${p.critical ? "disabled" : ""} required>
                <span class="pc-top">
                    <strong>${esc(p.name || tr("patient_in_room"))}</strong>
                    <span class="badge ${p.critical ? "badge-red" : "badge-green"}">${esc(tr(p.critical ? "critical" : "stable"))}</span>
                </span>
                <span class="pc-room">${esc(tr("room"))}: <strong class="num">${esc(p.room)}</strong></span>
                <span class="timeline" aria-hidden="true">
                    <span class="tl-part" style="flex:3">${dots[0].join("")}</span>
                    <span class="tl-part" style="flex:4">${dots[1].join("")}</span>
                </span>
                <span class="tl-scale" aria-hidden="true"><span>10</span><span>13</span><span class="tl-gap"></span><span>16</span><span>20</span></span>
                <span class="pc-count">${p.visits.length} ${esc(tr("visits_count"))}${p.visits.length ? ": " + esc(p.visit_labels.join(" · ")) : ""}</span>
                ${p.critical ? `<small class="pc-note">${esc(tr("icu_only"))}</small>` : ""}
            </label>`;
    }

    const queryInput = document.getElementById("patient_query");
    const findButton = document.getElementById("findPatient");

    function showSlotsFor(patientId) {
        const patient = patients.find((p) => String(p.id) === String(patientId));
        if (patient) renderSlots(slotsBox, patient.slots, "visit_time");
    }

    async function findPatient() {
        hideFormError();
        patients = [];
        slotsBox.innerHTML = `<p class="hint">${esc(tr("pick_patient_first"))}</p>`;
        const query = queryInput.value.trim();
        if (!dateInput.value || query.length < 2) {
            patientsBox.innerHTML = `<p class="hint">${esc(tr("pick_date_first"))}</p>`;
            return;
        }
        patientsBox.innerHTML = `<p class="hint">${esc(tr("loading"))}</p>`;
        try {
            const url = `/api/visit-lookup?date=${dateInput.value}&q=${encodeURIComponent(query)}`;
            const response = await fetch(url);
            const data = await response.json();
            if (response.status === 404) {
                patientsBox.innerHTML = `<p class="hint error-text">${esc(tr("patient_not_found"))}</p>`;
                return;
            }
            if (!response.ok) throw new Error(data.error);
            patients = data.patients;
            patientsBox.innerHTML = patients.map(patientCard).join("");
            const open = patients.filter((p) => !p.critical);
            if (patients.length === 1 && open.length === 1) {
                patientsBox.querySelector('input[name="patient_id"]').checked = true;
                showSlotsFor(open[0].id);
            }
        } catch (e) {
            patientsBox.innerHTML = `<p class="hint error-text">${esc(tr("error_loading"))}</p>`;
        }
    }

    findButton.addEventListener("click", findPatient);
    queryInput.addEventListener("keydown", (event) => {
        if (event.key === "Enter") {
            event.preventDefault();
            findPatient();
        }
    });

    patientsBox.addEventListener("change", (event) => {
        if (event.target.name === "patient_id") showSlotsFor(event.target.value);
    });

    createCalendar(visitForm.querySelector("[data-calendar-for]"), dateInput, findPatient);

    visitForm.addEventListener("submit", (event) => {
        if (!dateInput.value) {
            event.preventDefault();
            showFormError(tr("pick_date"));
        } else if (!visitForm.querySelector('input[name="patient_id"]:checked')) {
            event.preventDefault();
            showFormError(tr("pick_patient"));
        } else if (!visitForm.querySelector('input[name="visit_time"]:checked')) {
            event.preventDefault();
            showFormError(tr("pick_time"));
        }
    });
}
