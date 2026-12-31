/* AI 写诗实验室 · 交互脚本（无外部依赖） */
(function () {
  "use strict";

  const DATA = window.POETRY_DATA;
  if (!DATA) return;

  document.documentElement.classList.add("js");

  /* ---------------- 滚动出现 ---------------- */
  const revealEls = Array.from(document.querySelectorAll(".reveal"));
  if ("IntersectionObserver" in window) {
    const io = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add("in");
            io.unobserve(entry.target);
          }
        });
      },
      { threshold: 0.12, rootMargin: "0px 0px -6% 0px" }
    );
    revealEls.forEach((el) => io.observe(el));
  } else {
    revealEls.forEach((el) => el.classList.add("in"));
  }

  /* ================= 1. 遮句实验 ================= */
  const demo = DATA.caseDemo;
  const demoLinesEl = document.getElementById("demoLines");
  const demoStepText = document.getElementById("demoStatus");
  const demoScore = document.getElementById("demoScore");
  const demoJudge = document.getElementById("demoJudge");
  const demoRhymeResult = document.getElementById("demoRhymeResult");
  const demoRhymeDetail = document.getElementById("demoRhymeDetail");
  const demoTrace = document.getElementById("demoTrace");
  const btnMask = document.getElementById("btnMask");
  const btnRewrite = document.getElementById("btnRewrite");
  const btnAccept = document.getElementById("btnAccept");
  const btnReset = document.getElementById("btnReset");

  let demoStep = 0;

  function renderDemoLines() {
    demoLinesEl.innerHTML = "";
    demo.direct.forEach((line, i) => {
      const li = document.createElement("li");
      if (demoStep === 1 && i === demo.candidateLine) {
        li.innerHTML = '<span class="mask-box">□□□□□</span>';
      } else if ((demoStep === 2 || demoStep === 3) && i === demo.candidateLine) {
        li.className = "is-changed";
        li.innerHTML =
          escapeHtml(demo.candidate) +
          '<span class="inline-note">' +
          (demoStep === 3 ? "已采纳" : "候选句") +
          "</span>";
      } else {
        li.textContent = line;
      }
      demoLinesEl.appendChild(li);
    });
  }

  function setStatus(text, tone) {
    demoStepText.textContent = text;
    demoStepText.className = "status-pill" + (tone ? " " + tone : "");
  }

  function renderDemo() {
    renderDemoLines();
    if (demoStep === 3) {
      demoScore.textContent = demo.newScore.toFixed(2);
      demoScore.className = "ok";
      demoJudge.textContent = "质检 " + demo.newJudge.toFixed(2) + " · 规则 +0.00";
      demoRhymeResult.textContent = "通过";
      demoRhymeResult.className = "ok";
      demoRhymeDetail.textContent = "「丛」与「红」同属一东";
    } else {
      demoScore.textContent = demo.directScore.toFixed(2);
      demoScore.className = "bad";
      demoJudge.textContent =
        "质检 " +
        demo.directJudge.toFixed(2) +
        " · 规则 " +
        (demo.directPenalty < 0 ? "−" : "+") +
        Math.abs(demo.directPenalty).toFixed(2);
      demoRhymeResult.textContent = "出韵";
      demoRhymeResult.className = "bad";
      demoRhymeDetail.textContent = "「丛」一东 ·「升」十蒸";
    }

    // 状态文案与按钮
    if (demoStep === 0) {
      setStatus("当前：直接生成的原始诗", "");
      demoTrace.textContent =
        "第 4 句「推窗看月升」的「升」属十蒸，和第 2 句「丛」的一东不押韵，综合分被扣到 4.10。点「遮住第 4 句」开始。";
    } else if (demoStep === 1) {
      setStatus("已遮住第 4 句，等待模型补写", "bad");
      demoTrace.textContent =
        "第 4 句变成 □□□□□。分块模型能同时看到前三句和韵脚要求，补出一个押「一东」的五字句。点「让模型补写」。";
    } else if (demoStep === 2) {
      setStatus("模型补出候选句，等待比较", "");
      demoTrace.textContent =
        "候选句「" + demo.candidate + "」末字「红」也属一东。现在把它放回原诗，让评委重新打综合分，再和原句的 4.10 比。";
    } else {
      setStatus("已采纳：新句分数更高", "ok");
      demoTrace.textContent =
        "综合分 4.10 → 7.70，高于原句，替换成功。如果新句分数更低，就保留原句——这就是“遮住一句、重写、分数更高才换”的全部核心。";
    }

    btnMask.disabled = demoStep !== 0;
    btnRewrite.disabled = demoStep !== 1;
    btnAccept.disabled = demoStep !== 2;
  }

  if (btnMask && btnRewrite && btnAccept) {
    btnMask.addEventListener("click", () => {
      demoStep = 1;
      renderDemo();
    });
    btnRewrite.addEventListener("click", () => {
      demoStep = 2;
      renderDemo();
    });
    btnAccept.addEventListener("click", () => {
      demoStep = 3;
      renderDemo();
    });
    btnReset.addEventListener("click", () => {
      demoStep = 0;
      renderDemo();
    });
    renderDemo();
  }

  /* ================= 2. 结果柱状图 ================= */
  let metric = "overall";

  function barWidth(value) {
    // 满分 10 分，留 4% 视觉余量
    return Math.max(2, Math.min(96, (value / 10) * 100));
  }

  function renderBars(containerId, rows) {
    const box = document.getElementById(containerId);
    if (!box) return;
    box.innerHTML = "";
    rows.forEach((row) => {
      const value = row[metric];
      const wrap = document.createElement("div");
      wrap.className =
        "bar-row" + (row.highlight ? " is-hl" : "") + (row.human ? " is-human" : "");
      wrap.innerHTML =
        '<div class="bar-label"><b>' +
        escapeHtml(row.name) +
        "</b><small>" +
        escapeHtml(row.sub || "") +
        '</small></div>' +
        '<div class="bar-track" role="img" aria-label="' +
        escapeHtml(row.name + " " + value.toFixed(2) + " 分") +
        '"><span class="bar-fill"></span></div>' +
        '<span class="bar-value">' +
        value.toFixed(2) +
        "</span>";
      box.appendChild(wrap);
      const fill = wrap.querySelector(".bar-fill");
      requestAnimationFrame(() => {
        requestAnimationFrame(() => {
          fill.style.setProperty("--w", barWidth(value).toFixed(1) + "%");
        });
      });
    });
  }

  function renderCharts() {
    renderBars("openBars", DATA.openBars);
    renderBars("parallelBars", DATA.parallelBars);
  }

  document.querySelectorAll(".seg-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      metric = btn.dataset.metric;
      document.querySelectorAll(".seg-btn").forEach((b) => {
        const active = b === btn;
        b.classList.toggle("active", active);
        b.setAttribute("aria-selected", active ? "true" : "false");
      });
      renderCharts();
    });
  });

  if (document.getElementById("openBars")) renderCharts();

  /* ================= 3. 同题对比 ================= */
  const caseData = DATA.cases;
  let currentCase = caseData[0];
  let blind = false;

  const caseTabsEl = document.getElementById("caseTabs");
  const caseSummaryEl = document.getElementById("caseSummary");
  const caseGridEl = document.getElementById("caseGrid");
  const btnBlind = document.getElementById("btnBlind");

  function splitPoemLines(text) {
    return text
      .split(/[，。！？；、,.!?;：:\n\r]+/)
      .map((s) => s.replace(/[^\u4e00-\u9fff]/g, ""))
      .filter(Boolean);
  }

  function renderCaseTabs() {
    caseTabsEl.innerHTML = "";
    caseData.forEach((item) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "case-tab" + (item.id === currentCase.id ? " active" : "");
      b.textContent = "《" + item.title + "》";
      b.setAttribute("role", "tab");
      b.setAttribute("aria-selected", item.id === currentCase.id ? "true" : "false");
      b.addEventListener("click", () => {
        currentCase = item;
        renderCaseTabs();
        renderCase();
      });
      caseTabsEl.appendChild(b);
    });
  }

  function renderCase() {
    if (blind) {
      caseSummaryEl.textContent = "盲评中：先读四首诗，凭感觉选一首，再点右上角「揭晓名字和分数」。";
    } else {
      caseSummaryEl.textContent =
        "《" + currentCase.title + "》· " + currentCase.format + " · " + currentCase.summary;
    }

    caseGridEl.classList.toggle("blind", blind);
    caseGridEl.innerHTML = "";

    currentCase.poems.forEach((poem) => {
      const card = document.createElement("article");
      let cls = "poem-card";
      if (!blind && poem.key === "bipro") cls += " is-bipro";
      if (!blind && poem.key === "daily") cls += " is-daily";
      card.className = cls;

      const lines = splitPoemLines(poem.text)
        .map((line) => "<span>" + escapeHtml(line) + "</span>")
        .join("");

      card.innerHTML =
        '<div class="blind-mask-note">名字与评分已隐藏</div>' +
        '<div class="card-head blur-target">' +
        '<span class="card-label">' +
        escapeHtml(poem.label) +
        "</span>" +
        '<span class="card-tag">' +
        escapeHtml(poem.tag) +
        "</span>" +
        "</div>" +
        '<div class="card-poem">' +
        lines +
        "</div>" +
        '<div class="card-score-row blur-target">' +
        "<div><small>综合分</small><strong>" +
        poem.overall.toFixed(2) +
        "</strong></div>" +
        "<div><small>AR 分</small><strong>" +
        poem.ar.toFixed(2) +
        "</strong></div>" +
        "</div>" +
        (poem.note
          ? '<p class="card-note blur-target">' + escapeHtml(poem.note) + "</p>"
          : "");
      caseGridEl.appendChild(card);
    });
  }

  if (btnBlind && caseTabsEl) {
    btnBlind.addEventListener("click", () => {
      blind = !blind;
      btnBlind.setAttribute("aria-pressed", blind ? "true" : "false");
      btnBlind.textContent = blind ? "揭晓名字和分数" : "盲评：隐藏名字和分数";
      renderCase();
    });
    renderCaseTabs();
    renderCase();
  }

  /* ================= 4. 格律体检台 ================= */
  const RHYME = {};
  Object.keys(DATA.rhymeGroups).forEach((group) => {
    for (const ch of DATA.rhymeGroups[group]) {
      if (!(ch in RHYME)) RHYME[ch] = group;
    }
  });
  const rhymeCountEl = document.getElementById("rhymeCount");
  if (rhymeCountEl) rhymeCountEl.textContent = String(Object.keys(RHYME).length);

  const poemInput = document.getElementById("poemInput");
  const checkerResult = document.getElementById("checkerResult");
  const btnCheck = document.getElementById("btnCheck");
  const btnSampleBad = document.getElementById("btnSampleBad");
  const btnSampleGood = document.getElementById("btnSampleGood");
  const btnClear = document.getElementById("btnClear");

  const SAMPLE_BAD = "春风吹绿柳，夜雨润花丛。\n静坐闻啼鸟，推窗看月升。";
  const SAMPLE_GOOD = "春庭夜色寒，月出照花栏。\n风起落梅尽，独闻啼鸟残。";

  function parseLines(raw) {
    const pieces = [];
    raw.split(/[\n\r，。！？；、,.!?;：:]+/).forEach((part) => {
      const clean = part.replace(/[^\u4e00-\u9fff]/g, "");
      if (clean) pieces.push(clean);
    });
    // 单行无标点且总字数是 5 的倍数时，尝试按五言切分
    if (pieces.length === 1 && pieces[0].length > 5 && pieces[0].length % 5 === 0) {
      const s = pieces[0];
      const split = [];
      for (let i = 0; i < s.length; i += 5) split.push(s.slice(i, i + 5));
      if (split.length === 4) return split;
    }
    return pieces;
  }

  function checkPoem(raw) {
    const lines = parseLines(raw);
    const issues = [];
    const good = [];

    if (lines.length === 0) {
      return { lines, issues: ["没有读到汉字，请粘贴一首诗。"], good, formatOk: false, repeats: {}, rhyme: null };
    }

    // 句数与字数
    let formatOk = true;
    if (lines.length !== 4) {
      formatOk = false;
      issues.push("句数为 " + lines.length + "，绝句应为 4 句。");
    }
    const lengths = Array.from(new Set(lines.map((l) => l.length)));
    if (lengths.length > 1) {
      formatOk = false;
      issues.push(
        "各句字数不一致：" +
          lines.map((l, i) => "第" + (i + 1) + "句 " + l.length + " 字").join("，") +
          "。"
      );
    } else if (![5, 7].includes(lengths[0])) {
      formatOk = false;
      issues.push("每句应为 5 字（五言）或 7 字（七言），当前为 " + lengths[0] + " 字。");
    } else {
      good.push((lengths[0] === 5 ? "五言" : "七言") + "绝句，4 句 × " + lengths[0] + " 字，句形完整。");
    }

    // 重字
    const counter = {};
    lines.join("").split("").forEach((ch) => {
      counter[ch] = (counter[ch] || 0) + 1;
    });
    const repeats = {};
    Object.keys(counter).forEach((ch) => {
      if (counter[ch] > 1) repeats[ch] = counter[ch];
    });

    // 押韵：只看第 2、4 句末字
    let rhyme = null;
    if (lines.length === 4 && lines[1].length > 0 && lines[3].length > 0) {
      const a = lines[1].slice(-1);
      const b = lines[3].slice(-1);
      const ga = RHYME[a];
      const gb = RHYME[b];
      if (!ga || !gb) {
        rhyme = {
          status: "unknown",
          a, b, ga: ga || null, gb: gb || null,
          detail:
            "韵脚字" +
            (!ga ? "「" + a + "」" : "") +
            (!gb ? "「" + b + "」" : "") +
            "不在内置简表内，无法判定。",
        };
      } else if (ga === gb) {
        rhyme = { status: "ok", a, b, ga, gb, detail: "第 2 句「" + a + "」与第 4 句「" + b + "」同属「" + ga + "」。" };
      } else {
        rhyme = {
          status: "mismatch",
          a, b, ga, gb,
          detail: "第 2 句「" + a + "」属「" + ga + "」，第 4 句「" + b + "」属「" + gb + "」，出韵。",
        };
      }
    }

    return { lines, issues, good, formatOk, repeats, rhyme };
  }

  function verdictOf(res) {
    const repeatCount = Object.keys(res.repeats).length;
    if (!res.formatOk) return { pass: false, label: "不合格式", badge: "bad" };
    if (res.rhyme && res.rhyme.status === "mismatch") return { pass: false, label: "出韵", badge: "bad" };
    if (repeatCount > 0) return { pass: false, label: "有重字", badge: "warn" };
    if (res.rhyme && res.rhyme.status === "unknown") return { pass: true, label: "韵脚待查", badge: "warn" };
    if (!res.rhyme) return { pass: false, label: "无法检查", badge: "warn" };
    return { pass: true, label: "通过", badge: "ok" };
  }

  function renderChecker(raw) {
    const res = checkPoem(raw);
    const verdict = verdictOf(res);
    const repeatKeys = Object.keys(res.repeats);

    // 诗行显示：给第 2、4 句末字加标记
    let poemHtml = "";
    if (res.lines.length) {
      poemHtml =
        '<div class="result-poem">' +
        res.lines
          .map((line, i) => {
            let inner = escapeHtml(line);
            if ((i === 1 || i === 3) && line.length) {
              const head = escapeHtml(line.slice(0, -1));
              const tail = escapeHtml(line.slice(-1));
              inner = head + "<mark>" + tail + "</mark>";
            }
            return '<span class="line-block">' + inner + "</span>";
          })
          .join("") +
        "</div>";
    }

    // 韵脚 chips
    let chips = "";
    if (res.rhyme) {
      if (res.rhyme.ga) chips += '<span class="rhyme-chip">第 2 句 <b>' + escapeHtml(res.rhyme.a) + "</b> " + escapeHtml(res.rhyme.ga) + "</span>";
      if (res.rhyme.gb) chips += '<span class="rhyme-chip">第 4 句 <b>' + escapeHtml(res.rhyme.b) + "</b> " + escapeHtml(res.rhyme.gb) + "</span>";
    }

    // 列表
    const rows = [];
    rows.push(
      '<li><span class="tag">格式</span><span class="' +
        (res.formatOk ? "ok-text" : "bad-text") +
        '">' +
        (res.formatOk
          ? res.good.join(" ")
          : res.issues.join(" ")) +
        "</span></li>"
    );

    if (res.rhyme) {
      const cls =
        res.rhyme.status === "ok" ? "ok-text" : res.rhyme.status === "mismatch" ? "bad-text" : "muted-text";
      rows.push(
        '<li><span class="tag">押韵</span><span class="' + cls + '">' + escapeHtml(res.rhyme.detail) + "</span></li>"
      );
    } else {
      rows.push('<li><span class="tag">押韵</span><span class="muted-text">句子不完整，无法检查偶句押韵。</span></li>');
    }

    if (repeatKeys.length) {
      rows.push(
        '<li><span class="tag">重字</span><span class="bad-text">出现重复用字：' +
          repeatKeys
            .map((ch) => "「" + escapeHtml(ch) + "」×" + res.repeats[ch])
            .join("、") +
          "。绝句篇幅短，通常应避免重字。</span></li>"
      );
    } else {
      rows.push('<li><span class="tag">重字</span><span class="ok-text">没有重复用字。</span></li>');
    }

    // 首句提示
    if (res.lines.length === 4 && res.lines[0].length && res.rhyme && res.rhyme.ga) {
      const first = res.lines[0].slice(-1);
      const gf = RHYME[first];
      if (gf && gf === res.rhyme.ga) {
        rows.push('<li><span class="tag">首句</span><span class="ok-text">首句也入韵，末字「' + escapeHtml(first) + "」同属「" + escapeHtml(gf) + '」。四句可押同一韵部。</span></li>');
      } else if (gf && gf !== res.rhyme.ga) {
        rows.push(
          '<li><span class="tag">首句</span><span class="muted-text">首句末字「' +
            escapeHtml(first) +
            "」属「" +
            escapeHtml(gf) +
            "」，与偶句韵脚不同部。首句可以不押韵，但通常应以仄声收尾；本工具不判平仄，请自行核对。</span></li>"
        );
      } else {
        rows.push('<li><span class="tag">首句</span><span class="muted-text">首句末字「' + escapeHtml(first) + "」不在韵表内，无法判断是否入韵。</span></li>");
      }
    }

    rows.push('<li><span class="tag">平仄</span><span class="muted-text">未检查：本工具只查句形、重字与偶句押韵，不判断平仄与诗味。</span></li>');

    checkerResult.innerHTML =
      '<div class="result-title"><h3>体检报告</h3><span class="result-badge ' +
      verdict.badge +
      '">' +
      verdict.label +
      "</span></div>" +
      (poemHtml || '<p class="result-placeholder">没有可显示的诗句。</p>') +
      (chips ? '<div class="rhyme-pair">' + chips + "</div>" : "") +
      '<ul class="result-list">' +
      rows.join("") +
      "</ul>";
  }

  if (btnCheck && poemInput && checkerResult) {
    btnCheck.addEventListener("click", () => renderChecker(poemInput.value));
    btnSampleBad.addEventListener("click", () => {
      poemInput.value = SAMPLE_BAD;
      renderChecker(poemInput.value);
    });
    btnSampleGood.addEventListener("click", () => {
      poemInput.value = SAMPLE_GOOD;
      renderChecker(poemInput.value);
    });
    btnClear.addEventListener("click", () => {
      poemInput.value = "";
      checkerResult.innerHTML = '<p class="result-placeholder">体检报告会显示在这里。</p>';
      poemInput.focus();
    });
    // 载入时先不自动检查，留白等待输入
  }

  /* ---------------- 工具函数 ---------------- */
  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }
})();
