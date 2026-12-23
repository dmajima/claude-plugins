// HTML の報告書の動き（references/scripts/report/report_html.py がページの中に埋め込む。通信も保存もしない）
// - 指摘の絞り込み（文字・重大度・状態・確度）と、一覧・詳細・目次・升目の表示の切り替え
// - 目次の今の位置の強調と、狭い画面での目次の開け閉め
// - 番号や ID へのリンクで、閉じている該当箇所を開く。印刷の前にすべて開き、後で元に戻す
// - 文は textContent だけで扱い、HTML を組み立てない。このスクリプトが動かなくても、目次・本文・開け閉めは使える
(function () {
  "use strict";
  var root = document.documentElement;
  root.classList.add("js");

  function all(selector, base) {
    return Array.prototype.slice.call((base || document).querySelectorAll(selector));
  }
  function byId(id) {
    return document.getElementById(id);
  }

  // ---- 絞り込み ----

  var form = byId("filter");
  var query = byId("q");
  var hits = byId("hits");
  // 指摘（data-f）と該当箇所（data-s）の id → 一覧・目次・升目の要素
  function related(name) {
    var map = Object.create(null);
    all("[" + name + "]").forEach(function (node) {
      var id = node.getAttribute(name);
      (map[id] = map[id] || []).push(node);
    });
    return map;
  }
  var ofFinding = related("data-f");
  var ofSpot = related("data-s");
  var findings = all(".finding").map(function (node) {
    return {
      node: node,
      text: null,
      related: ofFinding[node.id] || [],
      spots: all(".spot", node).map(function (spot) {
        return { node: spot, text: null, related: ofSpot[spot.id] || [] };
      })
    };
  });

  function plain(text) {
    return text.normalize("NFKC").toLowerCase();
  }
  // 親の文（該当箇所を除く）と該当箇所の文を、初めて使うときに作る
  function prepare() {
    findings.forEach(function (finding) {
      if (finding.text !== null) {
        return;
      }
      var text = "";
      Array.prototype.forEach.call(finding.node.children, function (child) {
        if (!child.classList.contains("spots")) {
          text += " " + child.textContent;
        }
      });
      finding.text = plain(text);
      finding.spots.forEach(function (spot) {
        spot.text = plain(spot.node.textContent);
      });
    });
  }
  function chosen(name) {
    return all('input[name="' + name + '"]', form).filter(function (box) {
      return box.checked;
    }).map(function (box) {
      return box.value;
    });
  }
  function show(items, visible, className) {
    items.forEach(function (item) {
      if (item.classList.contains("sq")) {
        item.classList.toggle("dim", !visible);
      } else {
        item.hidden = !visible;
      }
    });
  }
  function apply() {
    prepare();
    var words = plain(query.value).split(/\s+/).filter(Boolean);
    var levels = chosen("level");
    var states = chosen("state");
    var trusts = chosen("trust");
    var shown = 0;
    var places = 0;
    var total = 0;
    findings.forEach(function (finding) {
      var visible = 0;
      finding.spots.forEach(function (spot) {
        var data = spot.node.dataset;
        var match = levels.indexOf(data.level) >= 0 && states.indexOf(data.state) >= 0 && trusts.indexOf(data.trust) >= 0 &&
          words.every(function (word) {
            return finding.text.indexOf(word) >= 0 || spot.text.indexOf(word) >= 0;
          });
        spot.node.hidden = !match;
        show(spot.related, match);
        visible += match ? 1 : 0;
        total += 1;
      });
      finding.node.hidden = visible === 0;
      show(finding.related, visible > 0);
      shown += visible ? 1 : 0;
      places += visible;
    });
    all(".index tbody").forEach(function (body) {
      var rows = all("tr[data-f]", body);
      body.hidden = rows.length > 0 && rows.every(function (row) {
        return row.hidden;
      });
    });
    hits.textContent = "指摘 " + shown + " / " + findings.length + " 件・該当箇所 " + places + " / " + total + " か所を表示しています" +
      (shown ? "" : "。条件に当たる指摘がありません。絞り込みを解除するか、言葉を減らしてください");
  }

  if (form && findings.length) {
    var timer = 0;
    form.hidden = false;
    form.addEventListener("submit", function (event) {
      event.preventDefault();
      apply();
    });
    form.addEventListener("change", apply);
    query.addEventListener("input", function () {
      window.clearTimeout(timer);
      timer = window.setTimeout(apply, 120);
    });
    form.addEventListener("reset", function () {
      window.setTimeout(apply, 0);
    });
    apply();
  }

  // ---- 該当箇所の開け閉め ----

  var toggle = byId("toggle");
  if (toggle) {
    toggle.hidden = false;
    toggle.addEventListener("click", function () {
      var open = toggle.getAttribute("aria-pressed") !== "true";
      all(".spot").forEach(function (spot) {
        spot.open = open;
      });
      toggle.setAttribute("aria-pressed", open ? "true" : "false");
      toggle.textContent = open ? "該当箇所をすべて閉じる" : "該当箇所をすべて開く";
    });
  }
  // リンクの先が閉じた枠の中や、絞り込みで隠れた所なら、見えるようにしてから移る
  function reveal() {
    var target = null;
    try {
      target = byId(decodeURIComponent(window.location.hash.slice(1)));
    } catch (error) {
      return;
    }
    if (!target) {
      return;
    }
    if (form && target.closest("[hidden]")) {
      form.reset();
      apply();
    }
    for (var node = target; node; node = node.parentElement) {
      if (node.tagName === "DETAILS") {
        node.open = true;
      }
    }
    target.scrollIntoView();
  }
  window.addEventListener("hashchange", reveal);
  // 今と同じ場所へのリンクをもう一度選んだとき（hashchange が起きない）
  document.addEventListener("click", function (event) {
    var link = event.target.closest("a[href^='#']");
    if (link && link.getAttribute("href") === window.location.hash) {
      reveal();
    }
  });
  if (window.location.hash) {
    reveal();
  }

  // ---- 印刷 ----

  var closed = [];
  window.addEventListener("beforeprint", function () {
    closed = all("details").filter(function (node) {
      return !node.open;
    });
    closed.forEach(function (node) {
      node.open = true;
    });
  });
  window.addEventListener("afterprint", function () {
    closed.forEach(function (node) {
      node.open = false;
    });
    closed = [];
  });

  // ---- 命令の写し ----

  function copy(text, done) {
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text).then(done, function () {
        fallback(text, done);
      });
    } else {
      fallback(text, done);
    }
  }
  function fallback(text, done) {
    var area = document.createElement("textarea");
    area.value = text;
    area.className = "vh";
    document.body.appendChild(area);
    area.select();
    var copied = false;
    try {
      copied = document.execCommand("copy");
    } catch (error) {
      copied = false;
    }
    document.body.removeChild(area);
    if (copied) {
      done();
    }
  }
  all(".cmd code").forEach(function (code) {
    var button = document.createElement("button");
    button.type = "button";
    button.className = "btn";
    button.textContent = "コピーする";
    button.addEventListener("click", function () {
      copy(code.textContent, function () {
        button.textContent = "コピーしました";
        window.setTimeout(function () {
          button.textContent = "コピーする";
        }, 2000);
      });
    });
    code.parentNode.insertBefore(button, code.nextSibling);
  });

  // ---- 目次 ----

  var toc = byId("toc");
  var opener = byId("toc-open");
  var closer = byId("toc-close");
  function setToc(open) {
    toc.classList.toggle("open", open);
    opener.setAttribute("aria-expanded", open ? "true" : "false");
  }
  opener.addEventListener("click", function () {
    setToc(!toc.classList.contains("open"));
    if (toc.classList.contains("open")) {
      closer.focus();
    }
  });
  closer.addEventListener("click", function () {
    setToc(false);
    opener.focus();
  });
  toc.addEventListener("click", function (event) {
    if (event.target.closest("a")) {
      setToc(false);
    }
  });
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && toc.classList.contains("open")) {
      setToc(false);
      opener.focus();
    }
  });
  document.addEventListener("click", function (event) {
    if (toc.classList.contains("open") && !toc.contains(event.target) && !opener.contains(event.target)) {
      setToc(false);
    }
  });

  // 今の位置: 画面の上から 3 割の線より上に始まる見出しのうち、いちばん下のもの
  var entries = all("a[href^='#']", toc).map(function (link) {
    return { link: link, node: byId(link.getAttribute("href").slice(1)) };
  }).filter(function (entry) {
    return entry.node;
  });
  var current = null;
  var waiting = false;
  function locate() {
    waiting = false;
    var line = window.innerHeight * 0.3;
    var found = entries[0];
    entries.forEach(function (entry) {
      if (entry.node.getClientRects().length && entry.node.getBoundingClientRect().top <= line) {
        found = entry;
      }
    });
    if (window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 2) {
      var last = entries[entries.length - 1];
      found = last.node.getClientRects().length ? last : found;
    }
    if (!found || found === current) {
      return;
    }
    if (current) {
      current.link.removeAttribute("aria-current");
    }
    all("li.now", toc).forEach(function (item) {
      item.classList.remove("now");
    });
    current = found;
    current.link.setAttribute("aria-current", "location");
    for (var item = current.link.closest("li"); item; item = item.parentElement.closest("li")) {
      item.classList.add("now");
    }
    var box = current.link.getBoundingClientRect();
    var pane = toc.getBoundingClientRect();
    if (toc.scrollHeight > toc.clientHeight && (box.top < pane.top + 40 || box.bottom > pane.bottom - 40)) {
      toc.scrollTop += box.top - pane.top - toc.clientHeight / 3;
    }
  }
  function schedule() {
    if (!waiting) {
      waiting = true;
      window.requestAnimationFrame(locate);
    }
  }
  if (entries.length) {
    window.addEventListener("scroll", schedule, { passive: true });
    window.addEventListener("resize", schedule);
    all("details").forEach(function (node) {
      node.addEventListener("toggle", schedule);
    });
    locate();
  }
})();
