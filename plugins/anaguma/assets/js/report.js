// HTML の報告書の動き（references/scripts/report/report_html.py がページの中に埋め込む。通信も保存もしない）
// - 指摘の絞り込み（文字・重大度・状態・確度）と、一覧・詳細・目次・升目の表示の切り替え。印刷では CSS が隠した物も出す
// - 目次の今の位置の強調と、狭い画面での目次の開け閉め（上の帯に、今の場所の名前を出す）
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
  // 親の文（どの箇所にも当たる題名・説明・修正方針など。箇所ごとの値を集めた data-skip の所と、該当箇所を除く）と、該当箇所の文を、
  // 初めて使うときに作る
  function prepare() {
    findings.forEach(function (finding) {
      if (finding.text !== null) {
        return;
      }
      var text = "";
      Array.prototype.forEach.call(finding.node.children, function (child) {
        if (!child.classList.contains("spots") && !child.hasAttribute("data-skip")) {
          var copy = child.cloneNode(true);
          all("[data-skip]", copy).forEach(function (node) {
            node.parentNode.removeChild(node);
          });
          text += " " + copy.textContent;
        }
      });
      finding.text = plain(text);
      finding.spots.forEach(function (spot) {
        spot.text = plain(spot.node.textContent);
      });
    });
  }
  // 欄で選んだ値。何も選ばない欄は絞り込まない（null）
  function chosen(name) {
    var values = all('input[name="' + name + '"]', form).filter(function (box) {
      return box.checked;
    }).map(function (box) {
      return box.value;
    });
    return values.length ? values : null;
  }
  function allows(values, value) {
    return !values || values.indexOf(value) >= 0;
  }
  function show(items, visible) {
    items.forEach(function (item) {
      item.hidden = !visible;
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
        var match = allows(levels, data.level) && allows(states, data.state) && allows(trusts, data.trust) &&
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
    var count = "指摘 " + shown + " / " + findings.length + " 件・該当箇所 " + places + " / " + total + " か所を表示しています";
    hits.textContent = count + (shown ? "" : "。条件に当たる指摘がありません。絞り込みを解除するか、言葉を減らしてください");
    byId("filtered").hidden = places === total;
    byId("filtered-text").textContent = "絞り込み中です: " + count;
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
    var opened = false;
    toggle.addEventListener("click", function () {
      opened = !opened;
      all(".spot").forEach(function (spot) {
        spot.open = opened;
      });
      toggle.textContent = opened ? "該当箇所をすべて閉じる" : "該当箇所をすべて開く";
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

  // ---- 横に送る表 ----

  // 幅が足りずに横に送る表だけ、キーボードでも送れるようにする
  function reachable() {
    all(".scroll").forEach(function (box) {
      if (box.scrollWidth > box.clientWidth + 1) {
        box.setAttribute("tabindex", "0");
        box.setAttribute("role", "region");
        box.setAttribute("aria-label", "表（横に送れます）");
      } else {
        box.removeAttribute("tabindex");
        box.removeAttribute("role");
        box.removeAttribute("aria-label");
      }
    });
  }
  window.addEventListener("resize", reachable);
  all("details").forEach(function (node) {
    node.addEventListener("toggle", reachable);
  });
  reachable();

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

  // done には、写せたかを渡す
  function copy(text, done) {
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text).then(function () {
        done(true);
      }, function () {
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
    done(copied);
  }
  all(".cmd code").forEach(function (code) {
    var button = document.createElement("button");
    var status = document.createElement("span");
    var finding = code.closest(".finding");
    button.type = "button";
    button.className = "btn";
    button.textContent = "コピーする";
    if (finding) {
      button.setAttribute("aria-label", "コピーする（指摘 " + finding.id.slice(1) + " の再確認の命令）");
    }
    status.className = "copied";
    status.setAttribute("role", "status");
    button.addEventListener("click", function () {
      copy(code.textContent, function (copied) {
        button.focus();
        status.textContent = copied ? "コピーしました" : "コピーできませんでした。命令の文を選んで写してください";
        window.setTimeout(function () {
          status.textContent = "";
        }, 4000);
      });
    });
    code.parentNode.insertBefore(button, code.nextSibling);
    code.parentNode.insertBefore(status, button.nextSibling);
  });

  // ---- 目次 ----

  var toc = byId("toc");
  var opener = byId("toc-open");
  var closer = byId("toc-close");
  // 引き出しを開いている間は、後ろの本文へ焦点が移らないようにする（inert）
  function setToc(open) {
    toc.classList.toggle("open", open);
    opener.setAttribute("aria-expanded", open ? "true" : "false");
    all("main, .skip, .toc-open").forEach(function (node) {
      node.inert = open;
    });
  }
  window.matchMedia("(min-width: 72rem)").addEventListener("change", function () {
    setToc(false);
  });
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
  // 章 → 節か指摘 → 該当箇所の順に、今の章の中だけを見る（件数が多くても、位置を読む要素を増やさない）
  function entriesOf(list) {
    return !list ? [] : Array.prototype.map.call(list.children, function (item) {
      var link = item.querySelector("a");
      return { link: link, node: byId(link.getAttribute("href").slice(1)), items: entriesOf(item.querySelector("ol")) };
    });
  }
  var entries = entriesOf(toc.querySelector("ol"));
  var current = null;
  var waiting = false;
  // 目次の項目の名前（マスの頭文字と読み上げの文を除いた、番号と題名。指摘は「指摘 1 …」になる）
  function nameOf(link) {
    var parts = all(":scope > span:not(.sq):not(.vh)", link).map(function (node) {
      return node.textContent;
    });
    return parts.length ? parts.join(" ") : link.textContent;
  }
  function lastAbove(items, line) {
    var found = null;
    items.forEach(function (entry) {
      if (entry.node.getClientRects().length && entry.node.getBoundingClientRect().top <= line) {
        found = entry;
      }
    });
    return found && (lastAbove(found.items, line) || found);
  }
  function locate() {
    waiting = false;
    var found = lastAbove(entries, window.innerHeight * 0.3) || entries[0];
    if (window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 2) {
      found = entries[entries.length - 1];
      found = found.items[found.items.length - 1] || found;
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
    byId("toc-now").textContent = nameOf(current.link);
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
