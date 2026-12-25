"use strict";
const $ = (id) => document.getElementById(id);
const esc = (x) =>
  String(x ?? "").replace(
    /[&<>"']/g,
    (k) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        k
      ],
  );
const pre = (x) => "<pre>" + esc(JSON.stringify(x, null, 2)) + "</pre>";
const order =
  "下午四点前完成本波订单，A08 到 A12 中需要封闭一条巷道维修，尽量缩短拣货距离，不能中断正在进行的补货任务。";
const scenes = {
  gold: ["查证时机", 10, "Automatic line or manual fallback"],
  route: ["维修封道", 15, "Close one aisle without interrupting replenishment"],
  change: ["证据失效", 10, "Respond to a last-minute change"],
  late: ["异常上报", 4, "Request a minimal extension. Approval is pending"],
};
const methods = {
  B0: "B0 · 完整规划",
  B3: "B3 · 静态两步",
  greedy: "单步前瞻",
  dynamic2: "动态两步",
  fallback: "直接执行",
  all: "先查全部",
};
const statuses = {
  completed: "已提交",
  escalated: "已上报，待批准",
  invalid: "参数不合法",
  rejected: "已拒绝",
  unresolved: "无安全终局",
};
const events = {
  note: "只改备注",
  reserve: "库存被占用",
  revoke: "授权被撤销",
};
const txt = (b) => (b === true ? "是" : b === false ? "否" : "未知");
const tag = (x, cls = "") =>
  '<span class="tag ' + cls + '">' + esc(x) + "</span>";
const btn = (id, x, cls = "", disabled = false) =>
  '<button data-do="' +
  id +
  '" class="' +
  cls +
  '" ' +
  (disabled ? "disabled" : "") +
  ">" +
  x +
  "</button>";
const options = (map, k) =>
  Object.entries(map)
    .map(
      ([v, x]) =>
        '<option value="' +
        esc(v) +
        '" ' +
        (v == k ? "selected" : "") +
        ">" +
        esc(x) +
        "</option>",
    )
    .join("");
const table = (titles, rows) =>
  "<table><thead><tr>" +
  titles.map((x) => "<th>" + x + "</th>").join("") +
  "</tr></thead><tbody>" +
  rows.join("") +
  "</tbody></table>";
const row = (cells, hot = false) =>
  '<tr class="' +
  (hot ? "selected" : "") +
  '">' +
  cells.map((x) => "<td>" + x + "</td>").join("") +
  "</tr>";
const fmt = (x) => String(x).padStart(2, "0");
let data,
  c,
  s,
  d,
  settings,
  step = 0,
  timer,
  busy = false,
  tab = 0,
  selected,
  english = false,
  replaying = false,
  undo = [];
const facts = () =>
  Object.fromEntries(
    s.evidence.filter((e) => e.valid).map((e) => [e.key, e.value]),
  );
const label = (a) =>
  c.plans[a]?.label ??
  c.fields[a]?.label ??
  (a === "escalate" ? "上报主管" : "等待");
function decisionName(x) {
  return x
    ? (c.fields[x.target] ? (x.tool === "ask" ? "询问 · " : "查证 · ") : "") +
        label(x.target)
    : statuses[s.terminal] || "已失去兜底";
}
const at = (t) =>
  settings.scene === "route"
    ? fmt(Math.floor((960 - c.deadline + t) / 60)) +
      ":" +
      fmt((960 - c.deadline + t) % 60)
    : "t+" + fmt(t);
function initial(scene) {
  return {
    scene,
    deadline: scenes[scene][1],
    bits: "10",
    fee: 1,
    method: "B0",
    objective: "regret",
    order,
    layout: 0,
    free: false,
    actions: [],
  };
}
function pause() {
  clearInterval(timer);
  timer = null;
}
function dialog(title, html) {
  if (timer) {
    pause();
    render();
  }
  $("detail").innerHTML = "<h2>" + esc(title) + "</h2>" + html;
  $("drawer").showModal();
}
async function start(config, index = 0, save = true) {
  if (busy) return;
  busy = true;
  pause();
  $("notice").hidden = true;
  try {
    const res = await fetch("/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(config),
    });
    if (!res.ok) throw Error("参数或本地服务异常");
    const next = await res.json();
    if (next.error) throw Error(next.error);
    if (save && data) undo = [...undo.slice(-9), { data, step }];
    data = next;
    settings = data.settings;
    step = Math.min(index, data.trace.length - 1);
    selected = null;
    replaying = false;
    tab = 0;
    render();
  } catch (err) {
    $("notice").textContent = err.message;
    $("notice").hidden = false;
    if (data) render();
  } finally {
    busy = false;
  }
}
function info(p) {
  if (s.t + p.duration > c.deadline) return ["超时", "bad"];
  let missing = false;
  for (let [k, v] of Object.entries(p.needs)) {
    if (facts()[k] === undefined) missing = true;
    else if (facts()[k] !== v) return ["条件不符", "bad"];
  }
  return missing ? ["待核验", "warn"] : ["可执行", ""];
}
function controls() {
  const scene = settings.scene;
  return (
    '<label title="修改配置将新建运行">时限 <input id="deadline" type="range" min="' +
    (scene === "gold" ? 8 : 1) +
    '" max="' +
    (scene === "route" ? 25 : 14) +
    '" value="' +
    c.deadline +
    '"><b id="out">' +
    c.deadline +
    " 分</b></label>" +
    '<label>查询费 <input type="number" id="fee" min="0" max="10" value="' +
    settings.fee +
    '"></label>' +
    (scene === "gold"
      ? '<label>观察者 XY <select id="bits">' +
        options({ "00": "00", "01": "01", 10: "10", 11: "11" }, settings.bits) +
        "</select></label>"
      : scene === "route"
        ? '<label>仓库 <select id="layout">' +
          options(
            ["合成 W-042", "SPRP-SS / 0", "SPRP-SS / 1"],
            settings.layout,
          ) +
          "</select></label>" +
          btn("order", "编辑指令", "link")
        : "") +
    '<div class="spacer"></div><select id="method" aria-label="规则策略">' +
    options(methods, settings.method) +
    "</select>"
  );
}
function timePlot() {
  const width = 700,
    origin = 110,
    scale = 555 / Math.max(c.deadline, 10);
  const x = (t) => origin + scale * t;
  const moment = s.terminal ? (data.trace[step - 1]?.state.t ?? s.t) : s.t;
  const plans = Object.entries(c.plans);
  let svg =
    '<svg class="plot" viewBox="0 0 700 ' +
    (plans.length * 51 + 86) +
    '" role="img" aria-label="各方案最晚启动时间，竖线为截止时间">';
  for (let i = 0; i <= Math.max(c.deadline, 10); i++)
    svg +=
      '<line class="grid" x1="' +
      x(i) +
      '" x2="' +
      x(i) +
      '" y1="30" y2="' +
      (plans.length * 51 + 41) +
      '"/><text x="' +
      x(i) +
      '" y="20" font-size="12" fill="#526879" text-anchor="middle">' +
      i +
      "</text>";
  plans.forEach(([k, p], i) => {
    const y = 43 + 51 * i,
      limit = c.deadline - p.duration,
      over = moment > limit,
      begin = Math.min(moment, c.deadline);
    const color = over ? "#975900" : i === 0 ? "#087a7c" : "#35596b";
    svg +=
      '<text x="0" y="' +
      (y + 21) +
      '" font-size="13" font-weight="600" fill="#18374a">' +
      esc(p.label) +
      "</text>";
    if (limit > 0)
      svg +=
        '<rect x="' +
        origin +
        '" y="' +
        y +
        '" width="' +
        limit * scale +
        '" height="30" rx="4" fill="#dff0ed"/>';
    const start = over ? begin : limit;
    svg +=
      '<rect x="' +
      x(start) +
      '" y="' +
      y +
      '" width="' +
      scale * Math.min(p.duration, Math.max(c.deadline, 10) - start) +
      '" height="30" rx="5" fill="' +
      color +
      '"/>';
    svg +=
      '<text x="' +
      (x(start) + 10) +
      '" y="' +
      (y + 20) +
      '" fill="white" font-size="13">' +
      p.duration +
      " 分 · " +
      (over ? "超时 " + (moment - limit) + " 分" : "最晚 t=" + limit) +
      "</text>";
  });
  svg +=
    '<path d="M' +
    x(c.deadline) +
    " 27 v" +
    (plans.length * 51 + 8) +
    '" stroke="#b87717" stroke-width="2"/><text x="' +
    x(c.deadline) +
    '" y="' +
    (plans.length * 51 + 57) +
    '" fill="#935709" text-anchor="middle" font-size="12">截止</text>';
  if (moment < c.deadline)
    svg +=
      '<path d="M' +
      x(moment) +
      " 27 v" +
      (plans.length * 51 + 10) +
      '" stroke="#173545" stroke-width="2"/><text x="' +
      x(moment) +
      '" y="' +
      (plans.length * 51 + 57) +
      '" fill="#173545" text-anchor="middle" font-size="12">t=' +
      moment +
      "</text>";
  return '<div class="mapScroll">' + svg + "</svg></div>";
}
function plot() {
  if (settings.scene === "route") return map();
  let html =
    '<div class="row"><h2>执行窗口 <small> / 分钟</small></h2>' +
    tag(s.terminal ? "提交前快照" : "浅色区域可用于调查") +
    "</div>" +
    timePlot();
  if (settings.scene === "gold") {
    html +=
      '<div class="compare">' +
      [10, 9]
        .map((t) => {
          const ref = data.comparison[t],
            last = t - c.plans.manual.duration;
          return (
            '<div class="' +
            (c.deadline == t ? "active" : "") +
            '"><div class="row"><b>' +
            t +
            " 分钟</b>" +
            tag("余 " + (t - 2) + " 分", last < 2 ? "warn" : "") +
            "</div><p>二查后" +
            (last >= 2 ? "仍可兜底" : "失去兜底") +
            "</p><small>" +
            (s.terminal
              ? "独立参考 · " +
                ref.actions.map((a) => esc(a)).join(" / ") +
                " · " +
                ref.value
              : "人工最晚 t=" + last + " 启动") +
            "</small></div>"
          );
        })
        .join("") +
      "</div>";
  } else if (settings.scene === "change") {
    html +=
      '<h3>在提交前注入事件 · 自动保留原分支</h3><div class="meter">' +
      Object.entries(events)
        .map(([k, v]) =>
          btn("inject-" + k, v, settings.event === k ? "on" : ""),
        )
        .join("") +
      "</div>";
    if (settings.event)
      html +=
        '<p class="callout">t=' +
        settings.at +
        " · " +
        events[settings.event] +
        "　" +
        (settings.event === "note"
          ? "原证据仍有效"
          : "已更新相关证据，重新核对方案") +
        "</p>";
  } else
    html +=
      '<div class="callout warn">改期只允许 +1、+3 或 +5 分钟。上报不会放宽质检条件，也不会自动批准。</div>';
  return html;
}
function map() {
  const l = data.layout,
    k = selected || d?.target || data.trace[step - 1]?.decision?.target || "",
    a = data.routes[k]
      ? k
      : Object.keys(data.routes).find((v) => data.routes[v]);
  const r = data.routes[selected || a],
    closed = Number((selected || a).slice(1)) - 7;
  const X = (i) => 54 + (i * 605) / (l.n - 1),
    Y = (i) => 65 + (i * 223) / (l.h + 1),
    code = (i) => "A" + fmt(i + 7);
  let svg =
    '<svg class="map" viewBox="0 0 716 340" aria-label="散存仓库与闭合拣货路径" role="group"><defs><marker id="arrow" markerWidth="5" markerHeight="5" refX="3" refY="2" orient="auto"><path d="M0 0L4 2L0 4Z" fill="#007a79"/></marker></defs>';
  svg +=
    '<path d="M30 65 H684 M30 288 H684" stroke="#e5ecef" stroke-width="22" stroke-linecap="round"/>';
  for (let i = 0; i < l.n; i++) {
    const x = X(i),
      active = i === closed,
      clickable = code(i) in data.routes;
    svg +=
      "<g " +
      (clickable
        ? 'data-do="aisle-' +
          code(i) +
          '" tabindex="0" role="button" aria-label="查看 ' +
          code(i) +
          '"'
        : "") +
      '><rect x="' +
      (x - 28) +
      '" y="7" width="56" height="30" rx="5" fill="' +
      (active ? "#ffebc2" : clickable ? "#e5f5f2" : "#f4f6f7") +
      '"/><text x="' +
      x +
      '" y="27" text-anchor="middle" font-size="14" font-weight="600" fill="' +
      (active ? "#8e5300" : "#26495a") +
      '">' +
      code(i) +
      "</text>";
    svg +=
      '<rect x="' +
      (x - 27) +
      '" y="43" width="54" height="238" fill="transparent"/><path d="M' +
      x +
      ' 65 V288" stroke="' +
      (active ? "#fff0d4" : "#f0f4f6") +
      '" stroke-width="18"/>';
    for (let dir of [-1, 1])
      for (let j = 1; j <= l.h; j++) {
        const b = l.bins.findIndex(
          (b) =>
            b.x === i && b.y === j && (b.side === "right" ? 1 : -1) === dir,
        );
        const pick = r?.picks.some((p) => p.bin === b);
        const h = 223 / (l.h + 1) - 1,
          w = l.n > 8 ? 15 : 25;
        svg +=
          '<rect x="' +
          (x + (dir > 0 ? 11 : -11 - w)) +
          '" y="' +
          (Y(j) - h / 2) +
          '" width="' +
          w +
          '" height="' +
          h +
          '" rx="2" fill="' +
          (b < 0 ? "#dfe7ec" : pick ? "#006e70" : "#9cbbc7") +
          '"/>';
        if (b >= 0 && l.h < 12)
          svg +=
            '<text x="' +
            (x + dir * (11 + w / 2)) +
            '" y="' +
            (Y(j) + 4) +
            '" text-anchor="middle" fill="' +
            (pick ? "white" : "#142f40") +
            '" font-size="11">' +
            l.bins[b].sku +
            "</text>";
      }
    if (active)
      svg +=
        '<path d="M' +
        (x - 7) +
        " 83l14 14m-14 0l14 -14M" +
        (x - 7) +
        ' 255l14 14m-14 0l14 -14" stroke="#ae6300" stroke-width="4"/>';
    svg += "</g>";
  }
  if (r) {
    const points = r.path.map(([i, j]) => [X(i), Y(j)]);
    svg +=
      '<polyline fill="none" stroke="#007a79" stroke-width="4.5" stroke-linejoin="round" points="' +
      points.join(" ") +
      '"/>';
    points.forEach(([x, y], i) => {
      if (i % 4 === 1) {
        const [px, py] = points[i - 1];
        svg +=
          '<path d="M' +
          px +
          " " +
          py +
          " L" +
          x +
          " " +
          y +
          '" stroke="#007a79" stroke-width="2.6" marker-end="url(#arrow)"/>';
      }
    });
    r.picks.forEach((p) => {
      let b = l.bins[p.bin];
      svg +=
        '<circle cx="' +
        X(b.x) +
        '" cy="' +
        Y(b.y) +
        '" r="5" fill="white" stroke="#007a79" stroke-width="3"/>';
    });
  }
  const dx = X(l.depot[0]);
  svg +=
    '<circle cx="' +
    dx +
    '" cy="288" r="8" stroke="white" stroke-width="2" fill="#193747"/><text x="' +
    dx +
    '" y="321" text-anchor="middle" font-weight="600" font-size="14" fill="#193747">出发 / 返回</text></svg>';
  return (
    '<div class="row"><h2>' +
    esc(selected || a) +
    " 封道预览</h2>" +
    btn(
      "routeInfo",
      r
        ? r.distance +
            " 距离单位 · " +
            c.plans[selected || a].duration +
            " 分钟 ↗"
        : "无可行路线 ↗",
      "link",
    ) +
    '</div><div class="mapScroll">' +
    svg +
    '</div><div class="legend"><b>━━ 行走方向　○ 拣取</b><em>× 封闭</em><span>■ 货位</span><span>点击巷道比较</span><span>' +
    (settings.layout ? "SPRP-SS · " : "") +
    esc(l.name) +
    "</span></div>"
  );
}
function advice() {
  const known = facts(),
    end = !d;
  const state = end ? data.trace[Math.max(0, step - 1)].state : s;
  const safe = Object.entries(c.plans)
    .filter(
      ([k, p]) =>
        Object.entries(p.needs).every(([f, v]) => known[f] === v) &&
        state.t + p.duration <= c.deadline,
    )
    .sort((a, b) => a[1].cost - b[1].cost);
  const p = safe[0]?.[1],
    last = p ? c.deadline - p.duration : null;
  const risky = last === null || last - state.t < 2;
  const previous = data.trace[step - 1]?.decision;
  const latest =
    s.terminal === "unresolved"
      ? "已失去兜底"
      : previous
        ? label(previous.target)
        : "";
  const pending = Object.keys(c.fields).filter((k) => known[k] === undefined);
  return (
    '<div class="row"><h2>' +
    (end ? "运行结果" : "当前建议") +
    "</h2>" +
    tag(
      end ? statuses[s.terminal] || "无安全终局" : d.tool,
      end && !["completed", "escalated"].includes(s.terminal) ? "bad" : "",
    ) +
    "</div>" +
    '<div><div class="advice">' +
    esc(end ? latest || "回放结束" : decisionName(d)) +
    "</div><p>" +
    esc((d || previous)?.reason) +
    "</p></div>" +
    '<div class="callout ' +
    (risky ? "warn" : "") +
    '"><div class="row"><b>' +
    (end ? "提交前兜底" : "已证实的可行方案") +
    "</b><b>" +
    (p ? esc(p.label) : "暂无") +
    "</b></div>" +
    (p
      ? "最晚 t=" + last + " 启动，可再调查 " + (last - state.t) + " 分钟。"
      : "不能承诺完成，需要核实或上报。") +
    "</div>" +
    '<div class="block"><div class="row"><h3>证据状态</h3><small>' +
    pending.length +
    " 项未知</small></div>" +
    Object.keys(c.fields)
      .map(
        (k) =>
          '<div class="row"><span>' +
          esc(c.fields[k].label) +
          "</span>" +
          tag(txt(known[k]), known[k] === true ? "" : "warn") +
          "</div>",
      )
      .join("") +
    "</div>" +
    (d && c.fields[d.target]
      ? '<div class="block"><h3>返回时刻 t=' +
        (s.t + c.fields[d.target].delay) +
        "</h3>" +
        [true, false]
          .map((v) => {
            const possible = Object.values(c.plans).filter(
              (p) =>
                Object.entries(p.needs).every(([k, b]) =>
                  k === d.target
                    ? b === v
                    : known[k] === undefined || known[k] === b,
                ) && s.t + c.fields[d.target].delay + p.duration <= c.deadline,
            );
            return (
              '<div class="row"><small>若' +
              txt(v) +
              " · 仍可能</small><small>" +
              esc(possible.map((p) => p.label).join(" / ") || "无可执行项") +
              "</small></div>"
            );
          })
          .join("") +
        "</div>"
      : "") +
    '<div class="spacer"></div><div class="row">' +
    btn("input", "查看 Agent 输入 ↗", "link") +
    (end
      ? btn("report", "交班报告 ↗", "link")
      : btn("manual", "手动选择动作 ↗", "link")) +
    "</div>"
  );
}
function panel() {
  if (tab === 0) {
    const compare = step && !d ? data.trace[step - 1].state : s;
    let rows = Object.entries(c.plans).map(([k, p]) => {
      const st = infoAt(compare, p);
      return row(
        [
          btn("plan-" + k, esc(p.label), "link"),
          p.distance ?? p.cost,
          p.duration + " 分",
          at(compare.t + p.duration),
          tag(...st),
          esc(
            Object.keys(p.needs)
              .map((a) => c.fields[a].label)
              .join("、") || "无",
          ),
        ],
        k === (selected || d?.target),
      );
    });
    if (data.routes)
      for (let [k, r] of Object.entries(data.routes))
        if (!r)
          rows.push(
            row([
              btn("aisle-" + k, k, "link"),
              "—",
              "—",
              "—",
              tag("货位不可达", "bad"),
              "禁行",
            ]),
          );
    return table(
      [
        "方案",
        data.routes ? "距离" : "执行费",
        "工时",
        "预计完成",
        "状态",
        "前提",
      ],
      rows,
    );
  }
  if (tab === 1)
    return s.evidence.length
      ? table(
          ["回执", "字段", "值", "来源", "采样 → 收到", "状态"],
          s.evidence.map((e) =>
            row([
              btn("e-" + e.id, e.id, "link"),
              esc(c.fields[e.key].label),
              txt(e.value),
              esc(e.source),
              e.as_of + " → " + e.received_at,
              tag(e.valid ? "有效" : "失效", e.valid ? "" : "bad"),
            ]),
          ),
        )
      : '<p class="pad muted">还没有查证回执。单步执行后可查看来源、版本和支持的方案。</p>';
  if (tab === 2) {
    if (d)
      return '<div class="pad">提交后解锁独立复盘。运行中的决策端只接收公开合约和当前证据。</div>';
    if (data.cases) {
      const losses = data.cases.map((x) => x.loss),
        v = data.reference.value;
      return (
        '<div class="pad">全世界规则重测 · ' +
        (losses.includes(null)
          ? "存在不可行分支，差距不定义"
          : "最坏值 " +
            Math.max(...losses) +
            " · 独立参考 " +
            v +
            " · 差距 " +
            (Math.max(...losses) - v)) +
        (settings.actions.length ? "（不含手动分支）" : "") +
        "</div>" +
        table(
          ["XY", "规则路径", "结束", "目标值"],
          data.cases.map((x) =>
            row(
              [x.bits, x.path.join(" → "), x.t, x.loss ?? "失败"],
              settings.bits === x.bits,
            ),
          ),
        )
      );
    }
    const r = data.review;
    return (
      '<div class="pad">' +
      (r
        ? "规则重测 · " +
          r.worlds +
          " 个世界 · 参考 " +
          r.value +
          " · 实际 " +
          r.regret +
          " · 额外后悔 " +
          r.excess +
          "（不含手动操作）"
        : "手工事件分叉，未分配未来事件支持，不报告根策略差距。") +
      pre(summary()) +
      "</div>"
    );
  }
  return (
    '<div class="pad"><p>操作会开始新运行，旧记录可从右下方切回。</p><div class="group">' +
    (settings.scene === "gold"
      ? '<label>优化目标 <select id="objective">' +
        options(
          { regret: "最坏后悔", cost: "最坏总成本" },
          settings.objective,
        ) +
        "</select></label>"
      : settings.scene === "route"
        ? '<label>观察者 · 补货通道<select id="free">' +
          options({ 1: "已释放", 0: "占用中" }, Number(settings.free)) +
          "</select></label>"
        : "") +
    btn("undo", "返回上次运行", "", !undo.length) +
    btn("import", "载入 JSON") +
    '</div><p class="muted">实时模型仅限独立命令行队列，网页不会发起模型请求。</p>' +
    btn("monitor", "查看模型实况与已录制轨迹 ↗", "link") +
    "</div>"
  );
}
function infoAt(state, p) {
  const cur = s;
  s = state;
  const result = info(p);
  s = cur;
  return result;
}
function summary() {
  const known = facts(),
    unknown = Object.keys(c.fields).filter((k) => !(k in known));
  const a = d || data.trace[step - 1]?.decision;
  const executed = a?.target;
  const recheck = Object.keys(c.plans[executed]?.needs || {}).map(
    (k) => c.fields[k].label,
  );
  return (
    "波次 " +
    data.run +
    " · " +
    c.title +
    " / " +
    scenes[settings.scene][2] +
    "\n" +
    "建议 / Decision — " +
    decisionName(a) +
    " · " +
    (statuses[s.terminal] || "未提交") +
    " / " +
    (s.terminal || "open") +
    "\n" +
    "模拟时钟 / Clock — " +
    s.t +
    " min · 截止 / Due " +
    c.deadline +
    " min · 费用 / Cost " +
    s.spent +
    "\n" +
    "已知 / Known — " +
    Object.entries(known)
      .map(([k, v]) => k + "=" + v)
      .join(", ") +
    "\n" +
    "仍未知 / Unknown — " +
    (unknown.join(", ") || "无 / none") +
    "\n" +
    "依据 — " +
    (a?.reason || "无可证明的安全终局") +
    "\n" +
    (s.terminal === "escalated"
      ? "Request " +
        (s.proposed > 0 ? "+" + s.proposed + " min" : "a resource review") +
        ". No approval granted."
      : "Proposed action " +
        (executed || "none") +
        ". " +
        (s.terminal === "completed"
          ? "Required facts and time checked at commitment."
          : "No confirmed completion.")) +
    "\n" +
    "重评条件 / Recheck — " +
    (recheck.join("、") || "截止时间") +
    "、授权或时间窗改变 / changes to evidence, authority or cutoff."
  );
}
function render() {
  c = data.config;
  ({ state: s, decision: d } = data.trace[step]);
  $("mode").textContent =
    (replaying ? "录制回放" : "离线规则") + " / " + methods[settings.method];
  $("nav").innerHTML = Object.entries(scenes)
    .map(([k, v], i) =>
      btn(
        "scene-" + k,
        "<small>0" + (i + 1) + "</small>" + v[0],
        settings.scene === k ? "on" : "",
      ),
    )
    .join("");
  $("wave").textContent =
    "WAVE  /  " +
    data.run.toUpperCase() +
    "   ·   " +
    (settings.objective === "cost" ? "WORST COST" : "MINIMAX REGRET");
  $("title").textContent = c.title;
  $("translation").hidden = !english;
  $("translation").textContent = summary();
  $("clock").innerHTML = [
    ["模拟时刻", at(s.t)],
    ["截止", at(c.deadline)],
    ["剩余分钟", c.deadline - s.t],
    ["查询余额", s.budget],
    ["累计费用", s.spent],
  ]
    .map(
      ([k, v]) => "<div><span>" + k + "</span><strong>" + v + "</strong></div>",
    )
    .join("");
  $("controls").innerHTML = controls();
  $("canvas").innerHTML = plot();
  $("decision").innerHTML = advice();
  $("transport").innerHTML =
    btn("step", "单步 →", "primary", !d || !!timer) +
    btn("play", timer ? "Ⅱ 暂停" : "▶ 连续执行", "", !d) +
    btn("replay", "↺ 回放") +
    '<div class="spacer"></div>' +
    btn("json", "轨迹 JSON") +
    btn("md", "交班 MD");
  $("tabs").innerHTML = [
    "方案比较",
    "证据 " + s.evidence.length,
    "独立复盘",
    "运行设置",
  ]
    .map((v, i) => btn("tab-" + i, v, tab === i ? "on" : ""))
    .join("");
  $("panel").innerHTML = panel();
  $("position").textContent = "已执行 " + step + " 步";
  $("timeline").innerHTML = data.trace
    .slice(0, step + 1)
    .map((r, i) => {
      const x = r.decision;
      return (
        '<button class="event" data-do="receipt-' +
        i +
        '"><span class="mono">' +
        at(r.state.t) +
        "</span><span>" +
        esc(x ? decisionName(x) : statuses[s.terminal] || "无可行方案") +
        (i < step
          ? "<small>" +
            esc(x.tool) +
            " · +" +
            (data.trace[i + 1].state.t - r.state.t) +
            " 分 · 费用 +" +
            (data.trace[i + 1].state.spent - r.state.spent) +
            "</small>"
          : "") +
        "</span>" +
        tag(i === step ? (x ? "待执行" : "结束") : "回执") +
        "</button>"
      );
    })
    .join("");
  if (busy) return;
}
function advance() {
  if (step < data.trace.length - 1) step++;
  selected = null;
  if (step === data.trace.length - 1) {
    pause();
    if (data.cases) tab = 2;
  }
  render();
}
function toggle() {
  if (timer) pause();
  else timer = setInterval(advance, 1050);
  render();
}
function download(type) {
  const record = {
    ...data,
    trace: data.trace.slice(0, step + 1),
    position: step,
    identity: "offline rule / " + settings.method,
  };
  if (d) {
    delete record.reference;
    delete record.comparison;
    delete record.cases;
  }
  const text =
    type === "json"
      ? JSON.stringify(record, null, 2)
      : "# AisleGuard · 交班 / Handover\n\n" +
        summary().replaceAll("\n", "  \n") +
        "\n\n## 回执 / Receipts\n" +
        record.trace
          .map(
            (r) =>
              "\n- t=" +
              r.state.t +
              " · " +
              (r.decision?.target || r.state.terminal) +
              " · cost " +
              r.state.spent,
          )
          .join("");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob([text], { type: "text/plain;charset=utf-8" }),
  );
  a.download = "aisle-" + data.run + "." + type;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 500);
}
function act(id) {
  if (busy) return;
  let [op, k] = id.split("-");
  if (op === "scene") return start(initial(k));
  if (op === "step") return advance();
  if (op === "play") return toggle();
  if (op === "replay") {
    pause();
    step = 0;
    replaying = true;
    tab = 0;
    selected = null;
    return render();
  }
  if (op === "json" || op === "md") return download(op);
  if (op === "tab") {
    tab = Number(k);
    return render();
  }
  if (op === "aisle") {
    selected = k;
    tab = 0;
    return render();
  }
  if (op === "inject") {
    const index = d ? step : Math.max(0, step - 1);
    return start(
      {
        ...settings,
        actions: data.trace.slice(0, index).map((x) => x.decision.target),
        event: k,
        at: index,
      },
      index,
    );
  }
  if (op === "undo") {
    pause();
    const a = undo.pop();
    data = a.data;
    settings = data.settings;
    selected = null;
    step = a.step;
    replaying = true;
    tab = 0;
    return render();
  }
  if (op === "monitor") return monitor();
  if (op === "input")
    return dialog(
      "决策端与观察者",
      '<div class="callout">观察者专用 · ' +
        esc(
          settings.scene === "gold"
            ? "XY = " + settings.bits
            : settings.scene === "route"
              ? "补货通道释放 = " + txt(settings.free)
              : "授权变化 = " + (events[settings.event] || "无"),
        ) +
        "</div><h3>Agent 实际输入</h3>" +
        pre(data.trace[step].input),
    );
  if (op === "e")
    return dialog("证据 " + k, pre(s.evidence.find((e) => e.id === k)));
  if (op === "receipt")
    return dialog(
      "行动 #" + (Number(k) + 1),
      pre({
        proposal: data.trace[k].decision,
        receipt: Number(k) < step ? data.trace[Number(k) + 1].state : null,
      }),
    );
  if (op === "plan")
    return dialog(
      label(k),
      pre({
        plan: c.plans[k],
        evidence: s.evidence.filter((e) => e.supports.includes(k)),
        route: data.routes?.[k],
      }),
    );
  if (op === "routeInfo")
    return dialog(
      "路线计算",
      "<p>按每分钟 12 距离单位、每件 0.5 分钟、排队 1 分钟，合计向上取整。封道与工时均为合成扩展。</p>" +
        pre({
          order: data.layout.demand,
          routes: data.routes,
          bins: data.layout.bins,
        }),
    );
  if (op === "report")
    return dialog(
      "交班报告 · Handover",
      "<pre>" +
        esc(summary()) +
        "</pre>" +
        data.trace
          .slice(0, step + 1)
          .map((r, i) =>
            btn(
              "receipt-" + i,
              "t=" + r.state.t + " / " + r.state.spent + " ↗",
            ),
          )
          .join(" "),
    );
  if (op === "order")
    return dialog(
      "主管指令 · 仅支持该句式，区间可改",
      '<textarea id="order">' +
        esc(settings.order) +
        "</textarea>" +
        btn("apply", "新建运行", "primary"),
    );
  if (op === "apply") {
    $("drawer").close();
    return start({ ...settings, order: $("order").value, actions: [] });
  }
  if (op === "manual")
    return dialog(
      "选择下一步 · 提交前将校验硬约束",
      '<div class="group">' +
        [
          ...Object.keys(c.fields),
          ...Object.keys(c.plans),
          ...(c.escalation ? ["escalate"] : []),
        ]
          .map((a) => btn("go-" + a, esc(label(a))))
          .join("") +
        "</div>",
    );
  if (op === "go") {
    $("drawer").close();
    return start(
      {
        ...settings,
        actions: [
          ...data.trace.slice(0, step).map((x) => x.decision.target),
          k,
        ],
      },
      step + 1,
    );
  }
  if (op === "import")
    return dialog(
      "导入本地规则轨迹",
      '<input id="load" type="file" accept=".json"><p>只从本工作台导出的配置重建，核对轨迹后进入回放。</p>',
    );
}
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-do]");
  if (b) act(b.dataset.do);
});
document.addEventListener("keydown", (e) => {
  if (
    e.target.getAttribute("role") === "button" &&
    ["Enter", " "].includes(e.key)
  ) {
    e.preventDefault();
    act(e.target.dataset.do);
  }
});
document.addEventListener("input", (e) => {
  if (e.target.id === "deadline") $("out").textContent = e.target.value + " 分";
});
document.addEventListener("change", async (e) => {
  const { id, value } = e.target;
  if (id === "load") {
    $("drawer").close();
    try {
      const file = e.target.files[0];
      if (file.size > 2000000) throw Error();
      const rec = JSON.parse(await file.text());
      const res = await (
        await fetch("/run", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(rec.settings),
        })
      ).json();
      if (
        !Number.isInteger(rec.position) ||
        rec.position < 0 ||
        rec.position >= res.trace.length ||
        JSON.stringify(res.trace.slice(0, rec.position + 1)) !==
          JSON.stringify(rec.trace)
      )
        throw Error();
      pause();
      undo.push({ data, step });
      data = res;
      settings = res.settings;
      step = rec.position;
      replaying = true;
      tab = 0;
      selected = null;
      render();
    } catch {
      dialog("导入失败", "轨迹不完整或与本地重建不一致。");
    }
  } else if (
    [
      "deadline",
      "fee",
      "bits",
      "layout",
      "method",
      "objective",
      "free",
    ].includes(id)
  ) {
    const v =
      id === "free"
        ? value === "1"
        : ["deadline", "fee", "layout"].includes(id)
          ? Number(value)
          : value;
    const config = { ...settings, [id]: v, event: "", actions: [] };
    await start(config);
    $(id)?.focus();
  }
});
$("results").onclick = () =>
  dialog(
    "研究复盘 · 离线规则",
    "<p>AG-1 本地冻结结果。图中没有模型成绩。</p>" +
      ["frontier", "deadline", "recheck"]
        .map(
          (name) =>
            '<a href="/' +
            name +
            '.svg" target="_blank" rel="noopener"><img class="figure" alt="' +
            name +
            '" src="/' +
            name +
            '.svg"></a>',
        )
        .join(""),
  );
$("reset").onclick = () => start(initial(settings.scene));
$("english").onclick = () => {
  english = !english;
  render();
};
start(initial("gold"));

async function monitor() {
  dialog("Codex CLI · 只读观察", '<div id="feed">检查本机回执…</div>');
  const feed = $("feed");
  async function refresh() {
    if (!$("drawer").open || !feed.isConnected) return;
    try {
      const result = await (await fetch("/pilot")).json();
      feed.innerHTML =
        "<p>" +
        (result.active ? "终端队列运行中 · 自动刷新" : "终端队列未运行") +
        "</p>" +
        (result.records.length
          ? result.records
              .map(
                (rec) =>
                  "<details open><summary>" +
                  esc(rec.method) +
                  " · " +
                  esc(rec.deadline) +
                  " 分钟 · XY=10 · 录制回执</summary>" +
                  rec.frames
                    .map(
                      (f) =>
                        '<div class="callout">t=' +
                        esc(f.t) +
                        " · " +
                        esc(f.tool) +
                        " " +
                        esc(f.target) +
                        " · 成本 " +
                        esc(f.cost) +
                        "<br>" +
                        esc(f.reason) +
                        "</div>",
                    )
                    .join("") +
                  "</details>",
              )
              .join("")
          : "<p>没有真实模型轨迹。规则运行不会出现在这里。</p>");
      if (result.active) setTimeout(refresh, 2500);
    } catch {
      feed.textContent = "无法读取本地队列。";
    }
  }
  await refresh();
}
