/* NEE 2.0 Offline Guide JS — works over file:// with zero network calls */
(function () {
  const THEME_KEY = "nee_guide_theme";
  const CHECKLIST_KEY = "nee_guide_manual_tests_v1";

  function applyTheme(t) {
    document.documentElement.setAttribute("data-theme", t);
    const btn = document.getElementById("themeToggle");
    if (btn) btn.textContent = t === "dark" ? "Light Mode" : "Dark Mode";
  }

  const savedTheme = localStorage.getItem(THEME_KEY) || "light";
  applyTheme(savedTheme);

  window.addEventListener("DOMContentLoaded", function () {
    const themeBtn = document.getElementById("themeToggle");
    if (themeBtn) {
      themeBtn.addEventListener("click", function () {
        const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
        localStorage.setItem(THEME_KEY, next);
        applyTheme(next);
      });
    }

    const menuBtn = document.getElementById("menuToggle");
    const sidebar = document.getElementById("sidebar");
    if (menuBtn && sidebar) {
      menuBtn.addEventListener("click", function () {
        sidebar.classList.toggle("open");
      });
      document.addEventListener("keydown", function (e) {
        if (e.key === "Escape") sidebar.classList.remove("open");
      });
    }

    // Copy buttons for every <pre> block
    document.querySelectorAll(".code-block pre").forEach(function (pre) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "copy-btn";
      btn.textContent = "Copy";
      btn.addEventListener("click", function () {
        const text = pre.innerText;
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(text).then(done, fallback);
        } else {
          fallback();
        }
        function done() {
          btn.textContent = "Copied!";
          setTimeout(function () { btn.textContent = "Copy"; }, 1400);
        }
        function fallback() {
          const ta = document.createElement("textarea");
          ta.value = text;
          document.body.appendChild(ta);
          ta.select();
          try { document.execCommand("copy"); } catch (_) {}
          document.body.removeChild(ta);
          done();
        }
      });
      pre.parentNode.appendChild(btn);
    });

    // Offline client-side search (reads window.NEE_SEARCH_INDEX from search-index.js)
    const searchInput = document.getElementById("docSearch");
    const resultsBox = document.getElementById("searchResults");
    if (searchInput && resultsBox && Array.isArray(window.NEE_SEARCH_INDEX)) {
      function renderResults(q) {
        const term = (q || "").trim().toLowerCase();
        if (!term) {
          resultsBox.classList.remove("open");
          resultsBox.innerHTML = "";
          return;
        }
        const hits = window.NEE_SEARCH_INDEX.filter(function (entry) {
          return (
            entry.title.toLowerCase().includes(term) ||
            entry.summary.toLowerCase().includes(term) ||
            entry.keywords.toLowerCase().includes(term)
          );
        }).slice(0, 10);
        if (!hits.length) {
          resultsBox.innerHTML = '<div class="search-item"><span>No matching documentation sections found.</span></div>';
        } else {
          resultsBox.innerHTML = hits.map(function (h) {
            return (
              '<a class="search-item" href="' + h.href + '">' +
              "<strong>" + h.title + "</strong>" +
              "<span>" + h.summary + "</span></a>"
            );
          }).join("");
        }
        resultsBox.classList.add("open");
      }
      searchInput.addEventListener("input", function () { renderResults(searchInput.value); });
      searchInput.addEventListener("keydown", function (e) {
        if (e.key === "Escape") { resultsBox.classList.remove("open"); searchInput.blur(); }
      });
      document.addEventListener("click", function (e) {
        if (!resultsBox.contains(e.target) && e.target !== searchInput) {
          resultsBox.classList.remove("open");
        }
      });
    }

    // Interactive Manual Testing Checklist (localStorage + JSON export)
    const tcSelects = document.querySelectorAll(".tc-select[data-tc-id]");
    if (tcSelects.length) {
      let state = {};
      try { state = JSON.parse(localStorage.getItem(CHECKLIST_KEY) || "{}"); } catch (_) {}

      function updateSummary() {
        let pass = 0, fail = 0, skip = 0, pend = 0;
        tcSelects.forEach(function (sel) {
          const v = sel.value;
          if (v === "PASS") pass++;
          else if (v === "FAIL") fail++;
          else if (v === "SKIP") skip++;
          else pend++;
        });
        const out = document.getElementById("checklistSummary");
        if (out) {
          out.textContent = "Pass: " + pass + " | Fail: " + fail + " | Skip: " + skip + " | Pending: " + pend;
        }
      }

      tcSelects.forEach(function (sel) {
        const id = sel.getAttribute("data-tc-id");
        if (state[id]) sel.value = state[id];
        sel.addEventListener("change", function () {
          state[id] = sel.value;
          try { localStorage.setItem(CHECKLIST_KEY, JSON.stringify(state)); } catch (_) {}
          updateSummary();
        });
      });
      updateSummary();

      const exportBtn = document.getElementById("exportChecklist");
      if (exportBtn) {
        exportBtn.addEventListener("click", function () {
          const rows = Array.from(tcSelects).map(function (sel) {
            return { test_id: sel.getAttribute("data-tc-id"), status: sel.value };
          });
          const blob = new Blob(
            [JSON.stringify({ exported_at: new Date().toISOString(), results: rows }, null, 2)],
            { type: "application/json" }
          );
          const url = URL.createObjectURL(blob);
          const a = document.createElement("a");
          a.href = url;
          a.download = "nee_manual_test_results.json";
          a.click();
          setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
        });
      }

      const resetBtn = document.getElementById("resetChecklist");
      if (resetBtn) {
        resetBtn.addEventListener("click", function () {
          state = {};
          try { localStorage.removeItem(CHECKLIST_KEY); } catch (_) {}
          tcSelects.forEach(function (sel) { sel.value = "PENDING"; });
          updateSummary();
        });
      }
    }
  });
})();
