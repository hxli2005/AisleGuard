"use strict";
const $ = (id) => document.getElementById(id);
const data = JSON.parse($("receipts").textContent);
const pick = data.replay;
const num = (v, d = 2) => Number(v).toFixed(d);
const fmt = (v, d = 2) => String(+num(v, d));
const signed = (v, d = 2) => (v > 0 ? "+" : "") + num(v, d).replace("-", "−");
const color = (v) => (v > 0 ? "up" : v < 0 ? "down" : "");
const pct = (x) => num(100 * x) + "%";
const esc = (s) =>
  String(s)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
const pad = (v) => String(v).padStart(2, "0");
const robot = (id) => "R" + pad(id);
const clock = (t) => pad(Math.floor(t / 60)) + ":" + pad(Math.floor(t % 60));
const tone = ["#225ddb", "#c2630b"];
const sectionNames = ["派单选择", "模拟复核", "班末结果"];
let page = "play",
  which = 0,
  phase = 0,
  answer = null,
  scene = "Peak",
  group = "pooled_by_seed",
  mode = "summary",
  spot = "3006-first",
  raw = null;
const active = () => pick.examples[which];
const selected = () => {
  let e = active();
  return [e.before.candidates[e.default], e.before.candidates[e.choice]];
};
const cells = (values) => values.map((v) => `<td>${v}</td>`).join("");
const table = (headers, rows) =>
  `<div class="tablewrap" tabindex="0"><table><thead><tr>${headers.map((v) => `<th>${v}</th>`).join("")}</tr></thead><tbody>${rows.map((row) => `<tr>${cells(row)}</tr>`).join("")}</tbody></table></div>`;
const segment = (key, items, current) =>
  `<div class="pillbox">${items.map(([k, label]) => `<button data-${key}="${k}" aria-pressed="${current === k}">${label}</button>`).join("")}</div>`;

const icon = (name) => `<svg class="ic" aria-hidden="true"><use href="#icon-${name}"/></svg>`;
const pointer = icon("arrow-right");
const id3 = (v) => String(v).padStart(3, "0");
const taskTitle = (c) => `拣货任务 #${id3(c.task_id)}`;
const station = (c) => c.station;
let layer = "scene";
const art = () => data.art[which];

function plant() {
  const c = active().before,
    marks = art().anchors,
    cars = selected();
  // Projected endpoints come directly from the rendering camera.
  const labels = [
    {
      at: marks.pickup,
      offset: which === 2 ? [12, 0] : [3, -20],
      label: `取货点 N${pad(c.pickup_node)}`,
      type: "cargo",
      icon: "package",
    },
    {
      at: marks.station,
      offset: which === 2 ? [2, 15] : [4, 20],
      label: `工作站 ${station(c)}`,
      type: "station",
      icon: "warehouse",
    },
    ...cars.map((car, i) => ({
      at: [marks[car.robot_id][0] - 0.9, marks[car.robot_id][1] + 3.2],
      offset: which === 2 ? (i ? [1, -17] : [5, -17]) : i ? [14, -7] : [-11, 14],
      label: robot(car.robot_id),
      type: i ? "orange" : "blue",
      role: i ? "候选" : "默认",
      car: i,
    })),
  ];
  const overlay = labels
    .map((l) => {
      let [x, y] = l.at;
      let tx = Math.max(12, Math.min(88, x + l.offset[0])),
        ty = Math.max(7, Math.min(93, y + l.offset[1]));
      const lineColor = l.type === "orange" ? "#cf6c10" : l.type === "blue" ? "#2358cc" : "#243040";
      let line = `<line x1="${x}" y1="${y}" x2="${tx}" y2="${ty}" stroke="${lineColor}" stroke-width="1.6" vector-effect="non-scaling-stroke"/>`;
      return `<div class="flag ${l.type}"><svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">${line}</svg>
     <i style="left:${x}%;top:${y}%"></i>
     <button data-mark="${l.type}" style="left:${tx}%;top:${ty}%" aria-label="查看${l.label}详情">${l.icon ? icon(l.icon) : ""}${l.label}${l.role ? `<span>${l.role}</span>` : ""}</button></div>`;
    })
    .join("");
  return `<div class="plant">
    <img src="${art().image}" alt="依据班次 ${active().source.seed} 的真实位置生成的局部三维示意。两台车在节点 ${cars[0].node} 和 ${cars[1].node}。">
    ${overlay}
  </div>`;
}

function nodes() {
  const e = active(),
    c = e.before,
    cs = selected(),
    stationId = Number(c.station.slice(1));
  const pos = ([id, x, y]) => [97 + x * 47, 54 + y * 31.5];
  const lines = [],
    nodes = [];
  for (const node of e.nodes) {
    const [id] = node,
      [x, y] = pos(node);
    const present = c.candidates.filter((car) => car.node === id);
    const flags = cs.map((car, i) => (car.node === id ? i : null)).filter((i) => i !== null);
    if (id % 5 !== 4) lines.push(`M${x} ${y}h141`);
    if (id < 20) lines.push(`M${x} ${y}v94.5`);
    const tag = [
      id === stationId ? c.station + " 工作站" : null,
      id === c.pickup_node ? "取货点" : null,
      ...flags.map((i) => robot(cs[i].robot_id)),
    ]
      .filter(Boolean)
      .join(" · ");
    nodes.push(`<g class="location" role="button" tabindex="0" data-node="${id}" aria-label="N${pad(id)} 节点，${present.length} 台候选车" transform="translate(${x} ${y})">
   <rect x="-38" y="-19" width="76" height="38" rx="5" fill="${tag ? "#e4edff" : "white"}" stroke="${tag ? "#235cde" : "#a6b8ca"}" stroke-width="1.5"/>
   <text x="-11" y="5" font-size="16" text-anchor="middle" fill="#243e56">N${pad(id)}</text>
   <text x="24" y="5" font-weight="700" font-size="15" text-anchor="middle" fill="#2b5db6">${present.length}</text>
   ${tag ? `<text y="-27" text-anchor="middle" font-size="14" font-weight="650" fill="#124caa" stroke="#eef3f9" stroke-width="5" paint-order="stroke">${tag}</text>` : ""}
   </g>`);
  }
  return `<div class="nodes"><svg viewBox="0 0 760 489" role="img" aria-label="按真实坐标绘制的 25 个节点和当前可选车数">
   <path d="${lines.join(" ")}" stroke="#bccbd8" stroke-width="7" fill="none"/>
   ${nodes.join("")}
   <text x="380" y="478" text-anchor="middle" font-size="15" fill="#4c667c">格距 3 米　·　蓝色数字为候选车数　·　点击节点查看车辆</text></svg></div>`;
}
function inspectNode(id) {
  const e = active(),
    c = e.before,
    at = c.candidates.filter((v) => v.node === id);
  const [, x, y] = e.nodes.find((n) => n[0] === id);
  const occupants = at.map((v) => [
    robot(v.robot_id),
    v.slot,
    fmt(v.speed_mps) + " 米/秒",
    fmt(v.est_travel_s) + " 秒",
    e.reserved.includes(v.robot_id)
      ? "本轮已经指定"
      : v.slot === e.default
        ? "默认建议"
        : v.slot === e.choice
          ? "改派候选"
          : "可选",
  ]);
  $("detail").classList.remove("wide");
  modal(
    "节点 N" + pad(id),
    `<p>坐标（${x}，${y}）米。当前候选表在这个节点有 ${at.length} 台车。</p>
 ${at.length ? table(["车号", "槽位", "车速", "取货下界", "本轮状态"], occupants) : ""}
 <p>同轮多次指派同一台车，只有第一次生效。候选表不一定立刻更新。</p>`,
  );
}
function showMark(key) {
  const e = active(),
    c = e.before,
    cs = selected();
  if (key === "station")
    return modal(
      "拣货工作站 " + station(c),
      `<p>工作人员在这里从机器人送来的货物里取出商品。派单时有 <b>${c.station_queue} 台车</b>排队。工作站由 WareMax 指定，本次只改变机器人。</p>`,
    );
  if (key === "cargo")
    return modal(
      "取货点 N" + pad(c.pickup_node),
      `<p>任务 #${c.task_id} 要从这个节点取 ${c.quantity} 件货。节点实际平面坐标为（${e.nodes[c.pickup_node][1]}，${e.nodes[c.pickup_node][2]}）米。货架外观为示意。</p>`,
    );
  const car = cs[Number(key === "orange")];
  modal(
    "机器人 " + robot(car.robot_id),
    table(
      ["现场字段", "数值"],
      [
        ["机器人编号", car.robot_id],
        ["当前动作槽位", car.slot],
        ["位置", "N" + pad(car.node)],
        ["与取货点直线距离", fmt(car.distance_m) + " 米"],
        ["最高车速", car.speed_mps + " 米/秒"],
        ["预计最短取货时间", fmt(car.est_travel_s) + " 秒"],
        ["已完成任务", car.tasks_completed],
        ["电量", pct(car.battery_soc)],
      ],
    ),
  );
}
function floorView() {
  const c = active().before;
  return `<section class="panel viewer">
    <div class="viewhead"><div class="flex">${icon("warehouse")}<h2>仓内现场</h2><span class="simtime">${icon("clock")} ${clock(c.sim_time_s)} <span>/ 12:00</span></span></div>
    <div class="flex views">${segment(
      "layer",
      [
        ["scene", icon("box") + "三维"],
        ["nodes", icon("grid-3x3") + "节点"],
      ],
      layer,
    )}<button class="plain square" data-do="expand" aria-label="放大现场">${icon("maximize-2")}</button></div></div>
    <div class="scene" id="scene">${layer === "scene" ? plant() : nodes()}</div>
    <div class="fleet">${[
      ["boxes", "可选机器人", c.candidates.length, "/ 40"],
      ["clipboard-list", "待分配任务", c.pending_tasks, "项"],
      ["package", "未完成订单", c.open_orders_total, "单"],
      ["layers", c.station + " 排队", c.station_queue, "台"],
    ]
      .map(
        ([ic, label, v, unit]) =>
          `<div>${icon(ic)}<div><small>${label}</small><b>${v} <em>${unit}</em></b></div></div>`,
      )
      .join("")}</div>
   </section>`;
}
function steps() {
  return `<div class="stepbar" aria-label="复盘进度">${sectionNames.map((s, i) => `<button data-step="${i}" ${i > phase ? "disabled" : ""} class="${i === phase ? "active" : i < phase ? "done" : ""}"><span>${i < phase ? icon("check") : i + 1}</span>${s}</button>`).join("")}</div>`;
}
function choose() {
  const e = active(),
    c = e.before,
    cars = selected(),
    secs = fmt(c.due_s - c.sim_time_s, 1);
  const focus = c.open_orders.find((o) => o.order_id === c.order_id);
  const props = [
    ["当前节点", "node", ""],
    ["距取货点", "distance_m", "米"],
    ["最高车速", "speed_mps", "米/秒"],
    ["最短到达时间", "est_travel_s", "秒"],
  ];
  const stat = ([label, key, u]) =>
    `<tr><th>${label}</th>${cars
      .map((v, i) => {
        const better =
          key === "node"
            ? false
            : key === "speed_mps"
              ? v[key] > cars[1 - i][key]
              : v[key] < cars[1 - i][key];
        return `<td class="${better ? "better" : ""}">${key === "node" ? "N" + pad(v[key]) : fmt(v[key])} <small>${u}</small></td>`;
      })
      .join("")}</tr>`;
  return `<div class="workspace">${floorView()}
 <section class="panel inspector">${steps()}
    <div class="taskInfo"><div><h2>${taskTitle(c)}</h2>
    <p>订单 #${id3(c.order_id)} · 共 ${focus?.tasks_total ?? "多"} 项任务</p></div>
    <div class="deadline"><small>${icon("timer")}距订单截止</small><b>${secs} <em>秒</em></b></div></div>
    <div class="route"><span>${icon("package")}N${pad(c.pickup_node)} 取 ${c.quantity} 件</span>${icon("arrow-right")}<span>${icon("warehouse")}工作站 ${c.station}</span></div>
    <div class="matrix"><table><thead><tr><th>候选对比</th>${cars
      .map(
        (car, i) => `<td class="vehicle ${i ? "orange" : "blue"}">
    <button data-mark="${i ? "orange" : "blue"}" aria-label="查看 ${robot(car.robot_id)} 参数"><img src="${art().vehicles[i]}" alt=""><span><b>${robot(car.robot_id)}</b><em>${i ? "备选" : "默认"}</em></span></button></td>`,
      )
      .join("")}</tr></thead>
    <tbody>${props.map(stat).join("")}</tbody></table></div>
    <div class="decide"><p>每项任务都要完成，订单才算完成。哪台车能让<b>整班更多订单按时完成</b>？</p>
    <div class="actions"><button data-do="keep">保持默认 · ${robot(cars[0].robot_id)}</button><button data-do="change">改派 · ${robot(cars[1].robot_id)}</button></div></div>
 </section></div>`;
}
function play() {
  const e = active(),
    r = e.source;
  const title = ["高峰派单复盘", "改派依据", "班末结果"][phase];
  return `<div class="toolbar"><div class="titleline"><h1>${title}</h1><span class="context">班次 ${r.seed} <i>/</i> 第 ${r.decision + 1} 次决策</span></div>
 <div class="tools">
 ${segment(
   "choice",
   pick.examples.map((_, i) => [
     i,
     `<span>${pad(i + 1)}</span> ${["同点双车", "相邻货位", "距离与速度"][i]}`,
   ]),
   which,
 )}
 <button data-do="reset" class="plain square" aria-label="重置" title="重置当前案例">${icon("rotate-ccw")}</button>
 <button data-do="receipt" class="plain receipt" aria-label="原始回执">${icon("file-json")}<span>原始回执</span></button></div></div>
 ${phase ? `<div class="phase-info">${steps()}<div>${taskTitle(e.before)}<i>/</i>你的选择 <b>${robot(selected()[answer].robot_id)}</b><i>/</i>系统改派 <b>${robot(r.robot)}</b></div></div>` : ""}
 ${[choose, estimates, result][phase]()}
 <div class="briefing">
  <div>${icon("info")}<p>${phase === 0 ? "拣货站是工作人员从机器人送来的货物里取出商品的地方。最短到达时间按直线距离估算。" : phase === 1 ? "模拟采用重新抽取的订单。复核只比较默认车和初筛选定的挑战车。" : "重放从同一快照开始，后续均委托 auction。只改变本次决策，不能把结果当作整班策略收益。"}</p></div>
  <button class="link" data-do="selection">样例选择说明 ${icon("chevron-right")}</button>
 </div>
 <div class="footnote"><span>算法实跑 · Peak-v1 · ${pick.method} · 决策序号 ${r.decision}</span><span>${phase ? "回执保留了可见证据和模拟样本" : "节点位置来自回执，设备外观为示意。同点车辆分开展示。"} </span></div>`;
}

const track = (a, b) => `<div class="dual">
 ${[a, b].map((v, i) => `<div class="scoreline"><span>${robot(selected()[i].robot_id)}</span><div><i class="${i ? "alt" : ""}" style="width:${100 * v}%"></i></div><b>${pct(v)}</b></div>`).join("")}</div>`;
function estimates() {
  const e = active(),
    r = e.source,
    [base, other] = selected(),
    [screen, ...confirm] = e.batches;
  const j = screen.slots.indexOf(e.choice),
    gap = 100 * (screen.scores[j] - screen.default);
  const ds = confirm.map((row) => (row.scores[0] - row.default) * 100);
  const avg = ds.reduce((s, v) => s + v, 0) / ds.length;
  const wins = ds.filter((d) => d > 0).length,
    early = r.reason === "early_win";
  const used = (screen.slots.length + 1) * screen.samples,
    max = Math.max(...ds.map(Math.abs), 1);
  return `<div class="split evidence"><section class="panel">
    <div class="metricline"><h2>候选车初筛</h2><span class="tag">事前估计</span></div>
    <p class="subtle">${screen.slots.length + 1} 个选择共用 ${screen.samples} 组模拟订单。下图比较模拟时段末的服务水平。</p>
    ${track(screen.default, screen.scores[j])}
    <p class="explain">${robot(other.robot_id)} 比默认车高 <b>${num(gap)} 个百分点</b>。锁定它，另抽新订单来复核。初筛分数不计入复核。</p>
    <h3>独立复核 · 相对默认车的提升</h3>
    <div class="checks">${ds.map((delta, i) => `<div class="check"><span>第 ${i + 1} 组</span><div><i style="width:${(100 * Math.abs(delta)) / max}%" class="${color(delta)}"></i></div><b class="${color(delta)}">${signed(delta)}</b></div>`).join("")}</div>
    <div class="subtle">单位为百分点。每组都按同一批订单分别模拟两台车。</div>
    <div class="links"><button data-do="allcars">初筛与复核明细 ${icon("chevron-right")}</button></div>
 </section>
 <section class="panel verdict">
    <div class="kicker"><strong>数值策略 · 模拟结束</strong></div>
    <h2>改派至  ${robot(other.robot_id)}</h2>
    <p>${early ? `两组新订单中，改派的服务水平都比默认高出超过 0.5 个百分点，因此提前停止。` : `前两组未能一致过线。用完 ${ds.length} 组复核，${wins} 组更好，平均高出 ${num(avg)} 个百分点，达到改派条件。`}</p>
    <div class="balance"><div class="metricline"><b>实际模拟分支</b><strong>${r.branches} <small>/ ${e.budget}</small></strong></div>
      <div class="meter" aria-label="初筛 ${used}，复核 ${r.branches - used}，未用 ${e.budget - r.branches}"><span style="width:${(100 * used) / e.budget}%"></span><span style="width:${(100 * (r.branches - used)) / e.budget}%"></span></div>
      <div class="parts"><span>初筛 ${used}</span><span>复核 ${r.branches - used}</span><span>未用 ${e.budget - r.branches}</span></div></div>
    <p class="subtle">本次计算耗时 ${num(r.elapsed_us / 1000, 1)} 毫秒。每个分支最多模拟 300 秒，仿真不推进原班次时钟。少量样本仍可能看错。</p>
    <div class="bottom"><button class="cta" data-do="reveal">查看同点回放结果 ${pointer}</button>
    <button class="link" data-do="reset">重新选车</button></div>
 </section></div>`;
}

function orderEnd(o) {
  return o.end === null ? "未完成" : "在第 " + fmt(o.end, 1) + " 秒完成";
}
const orderStatus = { on_time: "按时", late: "晚完", overdue: "逾期未完", open: "未到期未完" };
function result() {
  const e = active(),
    r = e.source,
    a = e.keep,
    b = e.change,
    f = e.focus;
  const net = e.saved.length - e.hurt.length;
  const shift = r.delta_pp > 0 ? "更高" : r.delta_pp < 0 ? "更低" : "一样";
  const lines = [
    ["按时完成", a.on_time, b.on_time],
    ["晚完成", a.orders_late, b.orders_late],
    ["逾期未完成", a.orders_open_overdue, b.orders_open_overdue],
    ["未到期未完成", a.not_due, b.not_due],
    ["计分分母", a.denominator, b.denominator],
    ["服务水平", pct(a.service_level), pct(b.service_level)],
  ];
  const picked = answer === 1 ? b : a;
  const timelineA = a.timeline,
    timelineB = b.timeline;
  const diff = timelineA.find(
    (item, i) =>
      item.task !== r.task &&
      item.start !== timelineB[i].start &&
      item.start !== null &&
      timelineB[i].start !== null,
  );
  const neighbor = diff ? timelineB.find((t) => t.task === diff.task) : null;
  return `<div class="split results">
   <section class="panel outcome"><div class="metricline"><h2>班末订单对照</h2><span class="tag">事后回放</span></div>
     <p class="subtle">只改变任务 #${r.task} 的派单。之后都交给默认规则，外部订单相同。</p>
     ${table(["官方计分", `保持 ${robot(a.robot)}`, `换 ${robot(b.robot)}`], lines)}
     <div class="explain">改派相对默认 <b class="${color(r.delta_pp)}">${signed(r.delta_pp)} 个百分点</b>。你选择的 ${robot(picked.robot)} ${picked.service_level === Math.max(a.service_level, b.service_level) ? "表现较好" : "表现较差"}。</div>
     <button class="link" data-do="back">返回模拟复核</button>
   </section>
   <section class="panel verdict consequence">
     <div class="kicker"><strong>改派后，整班按时完成的计数${r.delta_on > 0 ? "增加" : "减少"} ${Math.abs(r.delta_on)} 单</strong></div>
     <h2>${f.before.end !== null && f.after.end !== null && f.after.end < f.before.end ? `眼前这单早了 ${fmt(f.before.end - f.after.end)} 秒` : `换车后，服务水平${shift}`}</h2>
     ${diff ? `<p>${diff.robot === a.robot && neighbor.robot === a.robot && neighbor.start === r.clock ? `${robot(b.robot)} 接走了任务 #${r.task}，${robot(a.robot)} 就能立即接同单的 <b>#${diff.task}</b>。保持默认时，这项任务还要等 ${fmt(diff.start - neighbor.start)} 秒。` : `同一订单的任务 <b>#${diff.task}</b>，原本在第 ${fmt(diff.start)} 秒接单，换车后在第 ${fmt(neighbor.start)} 秒接单。`}</p>` : ""}
     <p>订单 #${f.id} 截止于第 ${fmt(f.before.due)} 秒。保持默认时${orderEnd(f.before)}，改派后${orderEnd(f.after)}，两边${f.before.status === f.after.status ? "都" + orderStatus[f.before.status] : "状态不同"}。</p>
     <div class="impact"><div><small>转为按时</small><strong class="up">+${e.saved.length}</strong></div><div><small>失去按时</small><strong class="down">−${e.hurt.length}</strong></div><div><small>按订单净变化</small><strong>${signed(net, 0)}</strong></div></div>
     <p class="subtle">上游有重复完成事件。这里按不同任务逐一核对，每单只计一次${net === r.delta_on ? "。" : `，所以与官方计数相差 ${Math.abs(net - r.delta_on)} 单。`}</p>
     <button class="link" data-do="orders">查看订单编号与任务时间 ↗</button>
     <div class="bottom"><button class="cta" data-do="next">下一个案例 ${pointer}</button></div>
   </section>
 </div>`;
}
let selectedSeed = "1000";
const officialName = {
  merge: "AisleGuard",
  adaptive: "按需复核",
  fixed4: "固定四次",
  auction: "默认派单",
  nearest_robot: "最近车",
  history: "模型 · 完整历史",
  summary: "模型 · 证据摘要",
};
const label = (m) => officialName[m] || m;
function competition() {
  if (!data.summary) return "<h1>整班成绩待归档</h1>";
  const all = data.summary.filter((r) => r.scene === scene);
  const our = all.find((r) => r.method === pick.method),
    fixed = all.find((r) => r.method === "fixed4");
  const effect = data.effects.find((r) => r.scene === scene && r.reference === "fixed4");
  const pairs = data.pairs.filter((r) => r.scene === scene);
  const p = pairs.find((x) => x.seed === selectedSeed);
  const ticks = scene === "Peak" ? [60, 40, 20, 0, -10] : [20, 15, 10, 5, 0, -5];
  const range = ticks[0] - ticks.at(-1),
    zero = (100 * ticks[0]) / range;
  const over = pairs.filter((x) => {
    const obs = data.episodes.filter((r) => r.seed === x.seed && r.scene === scene);
    return (
      +obs.find((r) => r.method === pick.method).branches > +obs.find((r) => r.method === "fixed4").branches
    );
  });
  const direction =
    +effect.lower > 0
      ? "配对差的区间全部高于零。"
      : +effect.diff > 0
        ? "样本均值更高，优势尚不确定。"
        : "均值未超过固定四次。";
  const diff = (100 * our.total_branches) / fixed.total_branches - 100;
  const stamp = scene === "Peak" ? "主测 · 平均每分钟 12 单" : "回归 · 平均每分钟 9 单";
  return `<div class="sectionhead"><div><div class="kicker"><strong>整班算法实跑</strong> · 公开班次 1000–1029</div>
 <h1>整班策略评测</h1><p class="intro">${stamp}。每班 12 分钟，按时完成更多整单才是目标。</p></div>
 ${segment(
   "scene",
   [
     ["Peak", "高峰 Peak"],
     ["Tight", "较低负荷 Tight"],
   ],
   scene,
 )}</div>
 <div class="stats">
 <article class="stat lead"><small>AisleGuard · 服务水平</small><strong>${num(our.level_pct)}%</strong><span>固定四次为 ${num(fixed.level_pct)}%</span></article>
 <article class="stat"><small>比固定四次 · 百分点</small><strong class="${color(+effect.diff)}">${signed(+effect.diff)}</strong><span>配对 95% 区间 [${num(effect.lower)}, ${num(effect.upper)}]</span></article>
 <article class="stat"><small>模拟分支总数变化</small><strong>${signed(diff, 2)}%</strong><span>${(+our.total_branches).toLocaleString()} 对 ${(+fixed.total_branches).toLocaleString()} 个分支</span></article>
 </div>
 <section class="panel comparison">
 <div class="metricline"><h2>30 个班次的配对差</h2><span class="subtle">${effect.wins} 胜 · ${effect.ties} 平 · ${effect.losses} 负</span></div>
 <p class="subtle">竖条是 AisleGuard 减固定四次的百分点差。点选任意一条，核对该班结果。</p>
 <div class="effect-chart">
  <div class="bars">
  ${ticks.map((y) => `<div class="gridline ${!y ? "zero" : ""}" style="top:${((ticks[0] - y) / range) * 100}%"><span>${y > 0 ? "+" : ""}${y}</span></div>`).join("")}
  ${pairs.map((x) => `<button aria-pressed="${x.seed === selectedSeed}" data-seed="${x.seed}" title="班次 ${x.seed}　${signed(x.diff_fixed4_pp)} 个百分点" aria-label="班次 ${x.seed}，差 ${signed(x.diff_fixed4_pp)} 个百分点"><i class="${color(+x.diff_fixed4_pp)}" style="top:${zero - (Math.max(0, x.diff_fixed4_pp) * 100) / range}%;height:${(Math.abs(x.diff_fixed4_pp) * 100) / range}%"></i></button>`).join("")}</div>
  <div class="axis">${[0, 5, 10, 15, 20, 25, 29].map((i) => `<span style="left:${(100 * (i + 0.5)) / 30}%">${pairs[i].seed}</span>`).join("")}</div>
 </div>
 <div class="explain metricline"><span><b>班次 ${p.seed}</b>　AisleGuard ${pct(p.service)}　固定四次 ${pct(p.fixed4)}　<b class="${color(+p.diff_fixed4_pp)}">${signed(p.diff_fixed4_pp)} 个百分点</b></span><button class="link" data-do="episode">原始回执 ↗</button></div>
 </section>
 <section class="panel comparison">
 <h2>每班平均表现与计算开销</h2>
 ${table(
   ["策略", "服务水平", "按时 / 计分", "晚完", "逾期未完", "分支 / 班", "计算秒 / 班"],
   [...all]
     .reverse()
     .map((r) => [
       label(r.method),
       num(r.level_pct) + "%",
       num(r.on_time, 1) + " / " + num(r.denominator, 1),
       num(r.orders_late, 1),
       num(r.orders_open_overdue, 1),
       Math.round(r.branches).toLocaleString(),
       num(r.wall_s),
     ]),
 )}
 <p class="subtle">每个班次先计算服务水平，再取平均。分母含已完成和逾期仍未完成的订单。AisleGuard 和固定四次的单次上限相同，按整班计有 ${over.length} 班 AisleGuard 用了更多分支。${direction}</p>
 <p class="note">用原生事件按不同任务重新计数，AisleGuard 为 <b>${num(our.unique_level_pct)}%</b>，固定四次为 <b>${num(fixed.unique_level_pct)}%</b>。这是对重复完成事件的补充检查，主表使用 WareMax 原始计分。</p>
 <div class="links"><button data-do="protocol">评测协议与计分</button><button data-do="allpairs">查看 30 对原始数值</button></div></section>`;
}

const verdict = {
  correct_keep: "正确保留",
  missed_gain: "有更好选择",
  gain: "改派有益",
  harm: "改派有害",
  tie: "改派持平",
  invalid: "无效 · 兜底",
  unresolved: "未决 · 兜底",
  timeout: "超时 · 兜底",
};

function band(rows) {
  const extent = Math.ceil(Math.max(...rows.flatMap((r) => [Math.abs(r.lower), Math.abs(r.upper)])));
  const toX = (x) => 50 + (50 * x) / extent;
  return `<div class="bands">
 <div class="brow axisrow"><span>相对默认</span><div><span>−${extent}</span><span>0</span><span>+${extent}</span></div><span>百分点</span></div>
 ${rows
   .map(
     (r) => `<div class="brow" title="95% 区间 [${num(r.lower)}, ${num(r.upper)}]">
 <span>${label(r.method)}</span><div class="plot"><i style="left:${toX(r.lower)}%;width:${toX(r.upper) - toX(r.lower)}%"></i>
 <b style="left:${toX(r.diff)}%"></b></div><strong class="${color(+r.diff)}">${signed(r.diff)}</strong></div>`,
   )
   .join("")}
 </div>`;
}
function model() {
  const records = data.pointSummary.filter((r) => r.group === group && r.method !== "adaptive");
  const pool = group === "pooled_by_seed";
  const index = data.points.filter((r) => r.method === mode && (pool || r.group === group));
  const id = (r) => r.seed + "-" + r.group;
  const cell = index.find((r) => id(r) === spot) || index[0];
  spot = id(cell);
  const evidence = data.models.find((m) => m.key === spot);
  const transcript = evidence.modes[mode],
    ctx = evidence.context;
  const chosen = transcript.status === "submitted",
    numeric = data.points.find((r) => id(r) === spot && r.method === pick.method);
  const comparison = transcript.batches.filter((b) => b.slots.includes(transcript.slot)).at(-1);
  const expected = comparison
    ? 100 * (comparison.scores[comparison.slots.indexOf(transcript.slot)] - comparison.default)
    : null;
  const cards = transcript.history
    .map((h, i) => {
      const a = h.action;
      if (!a) return `<div class="note">没有合法输出</div>`;
      const cars = a.slots
        .map((x) => (ctx.candidates[x] ? robot(ctx.candidates[x].robot_id) : "无效槽位"))
        .join("、");
      const act = {
        keep: "保持默认",
        override: "改派 " + cars,
        read: "查看 " + cars,
        compare: "比较 " + cars + " · " + a.samples + " 组未来",
      }[a.action];
      return `<div class="agentstep"><div class="num">${i + 1}</div><div><b>${esc(act)}</b><p>${esc(a.reason)}</p><small>引用 ${esc(a.evidence.join("、"))}${h.error ? " · 读取超出 8 台上限，回退默认" : ""}</small></div></div>`;
    })
    .join("");
  const total = records.reduce((n, r) => n + +r.calls, 0);
  return `<div class="sectionhead"><div><div class="kicker"><strong>模型实跑 · 存档</strong> · gpt-6.3-astra / medium</div>
 <h1>模型独立决策评测</h1>
 <p class="intro">模型自行查询、追加模拟并选车。只改变这次决定，之后都交给默认规则。整班竞赛未用模型。</p></div>
 <button class="plain" data-do="modelmethod">${icon("info")} 取样与限制</button></div>
 <div class="controls">${segment(
   "group",
   [
     ["pooled_by_seed", "全部 · 38 点"],
     ["first", "首次分歧 · 20 班"],
     ["stress", "严格分歧 · 18 班"],
   ],
   group,
 )}<span class="subtle">${total} 次真实 CLI 调用</span></div>
 <div class="modelgrid">
 <section class="panel comparison"><h2>未检出稳定的模型增益</h2>
 <p class="subtle">班末服务水平差，圆点为均值，横线为配对 95% 区间。</p>
 ${band(records)}
 <p class="subtle">${pool ? "同一班的多个点先取平均，20 个班次再等权平均。" : group === "first" ? "20 班的首次分歧都在同距离的 R00 与 R25 之间。" : "开班四分钟后，近车确实更近却更慢。3008、3016 没有符合点。"}</p></section>
 <section class="panel comparison"><h2>独立判断与失效</h2>
 ${table(
   ["决策者", "正确保留", "改好", "改坏", "未提交", "调用"],
   records.map((r) => [label(r.method), r.correct_keep, r.gain, r.harm, r.not_submitted, r.calls]),
 )}
 <p class="subtle">只有所有其他候选都不优于默认时，才算正确保留。校验拒绝按默认回退，不算答对。</p></section>
 </div>
 <section class="panel comparison case-audit">
 <div class="metricline"><h2>模型决策记录</h2><div class="flex"><button class="link" data-do="worst">最大失分</button><button class="link" data-do="best">最大收益</button><label><select id="spot" aria-label="班次和分歧点">${index.map((r) => `<option value="${id(r)}" ${id(r) === spot ? "selected" : ""}>${r.seed} · ${r.group === "first" ? "首次" : "严格"} · ${verdict[r.type]}</option>`).join("")}</select></label></div></div>
 <div class="subaudit"><div>
 ${segment(
   "mode",
   [
     ["history", "完整历史"],
     ["summary", "证据摘要"],
   ],
   mode,
 )}
 <p class="note">第 ${Number(cell.decision) + 1} 次决策　·　任务 #${ctx.task_id}　·　默认 ${robot(+cell.default_robot)}　·　${transcript.calls.length} 次调用　·　${num(cell.seconds, 1)} 秒</p>
 ${cards}
 </div><aside class="case-summary">
 <div class="metricline"><b>${chosen ? "提交" : "兜底"} ${robot(+cell.robot)} · ${verdict[cell.type]}</b><span class="subtle">${cell.branches} 个分支</span></div>
 <div class="shift"><span>最后一次模拟估计<b>${expected === null ? "无" : signed(expected)}</b></span>${icon("arrow-right")}<span>实际班末差值<b class="${color(+cell.delta_pp)}">${signed(cell.delta_pp)}</b></span></div>
 <p class="subtle">单位为百分点。模拟最多看 300 秒，实际分支重放至班末。</p>
 <div class="sidepair"><span>保持默认 <b>${pct(cell.default_level)}</b></span><span>模型方案 <b>${pct(cell.level)}</b></span><span>数值策略 <b>${pct(numeric.level)}</b></span></div>
 <button class="link" data-do="modelraw">${icon("file-json")} 模型原始回执</button>
 </aside></div>
 </section>`;
}

function modal(title, html) {
  $("dialogTitle").textContent = title;
  $("detailBody").innerHTML = html;
  if (!$("detail").open) $("detail").showModal();
  $("detail").scrollTop = 0;
}
function receipt(title, record) {
  raw = JSON.stringify(record, null, 2);
  modal(
    title,
    `<p>本地存档，仅供查验。展开或保存不消耗模型额度。</p><pre tabindex="0">${esc(raw)}</pre><button data-do="download" class="cta">保存 JSON 回执</button>`,
  );
}
function orders() {
  const e = active(),
    a = e.keep,
    b = e.change;
  const task = (t) =>
    !t || t.start == null
      ? "未接单"
      : `${robot(t.robot)} · ${fmt(t.start)} → ${t.finish === null ? "未完成" : fmt(t.finish)}`;
  modal(
    "这一单和后来的订单",
    `<h3>订单 #${e.focus.id} 的全部任务</h3><p>时刻从开班起算。箭头左边是接单秒数，右边是首次完成秒数。</p>
 ${table(
   ["任务", "保持默认", "只改一次"],
   a.timeline.map((t, i) => [
     `#${t.task}${t.task === e.source.task ? " · 本次" : ""}`,
     task(t),
     task(b.timeline[i]),
   ]),
 )}
 <h3>按不同任务核对</h3><p>同一任务的重复完成事件只算第一次。所有不同任务都完成，整单才算完成。两条分支核对了相同的 ${a.audit.orders} 笔外部订单。</p>
 ${table(
   ["订单计数", "保持默认", "只改一次"],
   [
     [
       "按时 / 计分",
       a.audit.unique_on + " / " + a.audit.unique_denominator,
       b.audit.unique_on + " / " + b.audit.unique_denominator,
     ],
     ["重复任务完成", a.audit.repeat_task_events, b.audit.repeat_task_events],
     ["重复订单完成", a.audit.repeat_completion_events, b.audit.repeat_completion_events],
   ],
 )}
 <h3>逐笔状态变化</h3>
 <p class="up">转为按时　${e.saved.map((n) => "#" + n).join("、") || "无"}</p><p class="down">失去按时　${e.hurt.map((n) => "#" + n).join("、") || "无"}</p>
 ${table(
   ["订单", "保持默认", "只改一次"],
   e.changes.map(({ id, before, after }) => [
     `#${id}`,
     orderStatus[before.status],
     orderStatus[after.status],
   ]),
 )}`,
  );
}
function showReceipt() {
  const e = active(),
    r = e.source;
  const id = {
    engine: "WareMax 0.3.0",
    upstream: data.sha,
    scene: "Waremax/MixedFleetTightPeak-v1",
    method: pick.method,
    freeze: data.freeze,
    seed: r.seed,
    decision: r.decision,
  };
  const state = {
    ...id,
    before: e.before,
    round: e.round,
    reserved: e.reserved,
    default_slot: e.default,
    challenger_slot: e.choice,
    budget: e.budget,
  };
  if (phase === 1) Object.assign(state, { reason: r.reason, used: r.branches, batches: e.batches });
  receipt(["当时可见的现场", "派单前的模拟", "完整双分支回执"][phase], phase === 2 ? { ...id, ...e } : state);
}
function about() {
  modal(
    "怎么看这些数字？",
    `<h3>一个订单，可能要多台车</h3><p>货物在货架上。机器人接下拣货任务，把货送到工作站。一笔订单可以拆成多项任务，每项都要完成。截止时间是订单到达后的 60 秒。</p>
 <h3>派车和估算</h3><p>默认规则 auction 比较取货代价，有时会等忙车。AisleGuard 先试算，再用新样本单独复核一台挑战车。重采样保留已经安排的事件，例如下一单到达的时刻。模拟不会推进原班次时钟。</p>
 <h3>一个点和一整班</h3><p>回放只改一次，其余都交给默认规则。整班对比会在每次派单时重新决策。服务水平是按时完成订单数除以已完和逾期未完之和。模型用独立样本做单点实验，不参与整班比赛。</p>
 <h3>地图为什么很小？</h3><p>预设写 15×15，当前引擎按 6 个站点的编号实际构建 5×5 网格。图中使用原生节点坐标，只显示任务附近区域。没有马士基生产数据或系统接入。</p>
 <p class="mono">WareMax ${data.sha.slice(0, 12)} · ${pick.method} ${data.freeze.slice(0, 12)}</p>`,
  );
}
function library() {
  modal(
    "原理实验 · 离线存档",
    `<p>以下四个案例使用原项目的独立规则和计分。点击标题查看单步回放。运行 <code>make demo</code> 后可在本机工作台修改参数。</p>
 ${data.legacy.map((x) => `<details><summary>${x.label} · ${x.title}</summary>${x.steps.map((t) => `<p><b>第 ${t[0]} 分钟</b>　${esc(t[1])}</p>`).join("")}</details>`).join("")}
 <p><a class="link" href="../replay.html">打开原三策略对照回放 ↗</a></p>`,
  );
}
function draw(scroll = true) {
  document.querySelectorAll("nav [data-page]").forEach((b) => {
    if (b.dataset.page === page) b.setAttribute("aria-current", "page");
    else b.removeAttribute("aria-current");
  });
  $("app").innerHTML = { play, bench: competition, model }[page]();
  if (scroll) {
    $("app").focus({ preventScroll: true });
    window.scrollTo({ top: 0, behavior: "instant" });
  }
}
function restart() {
  phase = 0;
  answer = null;
  layer = "scene";
  draw();
}
function handle(op) {
  switch (op) {
    case "close":
      $("detail").close();
      break;
    case "expand":
      $("detail").classList.add("wide");
      modal("仓内现场 · " + taskTitle(active().before), layer === "scene" ? plant() : nodes());
      break;
    case "keep":
    case "change":
      answer = op === "keep" ? 0 : 1;
      phase = 1;
      draw();
      break;
    case "reveal":
      phase = 2;
      draw();
      break;
    case "back":
      phase = 1;
      draw();
      break;
    case "next":
      which = (which + 1) % pick.examples.length;
      restart();
      break;
    case "reset":
      restart();
      break;
    case "receipt":
      showReceipt();
      break;
    case "allcars": {
      const e = active(),
        cs = e.before.candidates,
        [screen, ...checks] = e.batches;
      const scores = [
        [e.default, screen.default],
        ...screen.slots.map((slot, i) => [slot, screen.scores[i]]),
      ];
      modal(
        "派单前的模拟明细",
        `<h3>初筛 · 每个选择 ${screen.samples} 组未来</h3><p>默认车通过委托模拟一次，不重复计入相同动作。初筛按平均服务水平排序。</p>
   ${table(
     ["机器人", "槽位", "平均值", "相对默认"],
     scores
       .sort((a, b) => b[1] - a[1])
       .map(([slot, v]) => [
         robot(cs[slot].robot_id) + (slot === e.default ? " · 默认" : slot === e.choice ? " · 入围" : ""),
         slot,
         pct(v),
         signed((v - screen.default) * 100),
       ]),
   )}
   <h3>复核 · 每次一组新未来</h3><p>最后一列为百分点差。两台车共享每一组内的模拟订单。</p>
   ${table(
     ["组次", robot(cs[e.default].robot_id), robot(cs[e.choice].robot_id), "差值"],
     checks.map((r, i) => [i + 1, pct(r.default), pct(r.scores[0]), signed(100 * (r.scores[0] - r.default))]),
   )}`,
      );
      break;
    }
    case "orders":
      orders();
      break;
    case "selection":
      modal(
        "为什么是这几次改派？",
        `<p>按高峰开发班次 2000–2009、决策序号依次检查。首页取两车均能接单且班末按时数改变的首例；若为负，再看首个正例。第三例取近车与最快车不同、按时数改变的首例。</p><p>每个点从原快照分两支，后续都交回 auction。共复盘 ${pick.n} 次改派，按官方服务水平看，${pick.wins} 次上升、${pick.ties} 次持平、${pick.losses} 次下降。来自同一班的改派相互关联，不能把这些差值累加。</p><p>其中 ${pick.kinds.two_cars} 次两台车都能接单。另有 ${pick.kinds.default_collision} 次默认建议同轮失效，${pick.kinds.override_collision} 次改派同轮失效。整班结论见独立的 30 班公开评测。</p>`,
      );
      break;
    case "about":
      about();
      break;
    case "protocol": {
      const current = data.effects.filter((r) => r.scene === scene);
      modal(
        "评测协议与计分",
        `<h3>WareMax v0.3.0 · ${scene === "Peak" ? "MixedFleetTightPeak-v1" : "MixedFleetTight-v1"}</h3>
   <p>先在 2000–2009 选参数并锁定一个策略，再运行 1000–1029。测试编号公开，不是第三方盲测。</p>
   <p>每个班次分别计算按时完成数 ÷（已完成数 + 逾期未完数）。下表是数值策略减去三个对照的班次均值差和双侧配对 t 区间。</p>
   ${table(
     ["对照", "百分点差", "95% 区间", "胜 / 平 / 负"],
     current.map((r) => [
       label(r.reference),
       signed(r.diff),
       `[${num(r.lower)}, ${num(r.upper)}]`,
       [r.wins, r.ties, r.losses].join(" / "),
     ]),
   )}
   <p>每次决策上限是 4 ×（最多 8 台候选车 + 1 路委托）。只剩一台车时直接委托。单个分支最多看 300 秒，保留引擎已排定的事件。只有高峰对固定四次是主比较。</p>
   <h3>固定分母的事后复核</h3>
   <p>只计班末前已到期的同一批订单，按任务去重，本场景的差为 ${signed(data.due.find((r) => r.scene === scene && r.reference === "fixed4").diff)} 个百分点。该检查不参与选策略。</p>`,
      );
      break;
    }
    case "episode":
      receipt(
        "班次 " + selectedSeed + " · 四种策略",
        data.episodes.filter((r) => r.seed === selectedSeed && r.scene === scene),
      );
      break;
    case "allpairs":
      receipt(scene + " · 全部配对", {
        effect: data.effects.filter((r) => r.scene === scene),
        pairs: data.pairs.filter((r) => r.scene === scene),
      });
      break;
    case "modelraw":
      receipt(spot + " · 模型决策与调用", {
        ...data.models.find((m) => m.key === spot),
        outcomes: data.points.filter((r) => r.seed + "-" + r.group === spot),
      });
      break;
    case "worst":
    case "best": {
      const rows = data.points
        .filter((x) => x.method === mode && (group === "pooled_by_seed" || x.group === group))
        .sort((a, b) => a.delta_pp - b.delta_pp);
      const r = op === "worst" ? rows[0] : rows.at(-1);
      spot = r.seed + "-" + r.group;
      draw(false);
      break;
    }
    case "modelmethod":
      modal(
        "同一模型，两种证据呈现",
        `<p>补充班次 3000–3019。每个点都来自默认规则的轨迹，取样时不看结局。模型最多提交五个动作，可读取、比较、保持或改派。两种呈现共享相同的分支预算和重采样规则。</p><p>完整历史版收到所有可见回执，摘要版收到候选、差值、剩余预算和上一次待解问题。所有策略提交后，评测器才对每台合法车分别回放。没有任何备选能提高分数时，保持默认算正确。</p><p>读取工具也限制每次最多 8 台，但提示仅在比较时明确。超出上限的记录保留为校验拒绝。按班汇总时先平均同班的点。表中为各组自己的配对区间。每次推理由独立 Codex CLI 进程完成，网页仅展示存档。</p>`,
      );
      break;
    case "download": {
      const url = URL.createObjectURL(new Blob([raw], { type: "application/json" }));
      const a = document.createElement("a");
      a.href = url;
      a.download = "AisleGuard-" + page + "-receipt.json";
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 500);
      break;
    }
  }
}
document.addEventListener("click", (ev) => {
  const b = ev.target.closest("button,a,[data-node]");
  if (!b) return;
  const d = b.dataset;
  if (b.id === "legacy" && location.protocol === "file:") {
    ev.preventDefault();
    library();
    return;
  }
  if (d.node != null) {
    inspectNode(Number(d.node));
    return;
  }
  if (d.mark) {
    $("detail").classList.remove("wide");
    showMark(d.mark);
    return;
  }
  if (d.step != null && !b.disabled) {
    phase = Number(d.step);
    if (!phase) answer = null;
    draw();
    return;
  }
  if (d.layer) {
    layer = d.layer;
    draw(false);
    return;
  }
  if (d.page) {
    ev.preventDefault();
    page = d.page;
    draw();
    return;
  }
  if (d.choice != null) {
    which = Number(d.choice);
    restart();
    return;
  }
  if (d.scene) {
    scene = d.scene;
    draw(false);
    return;
  }
  if (d.seed) {
    selectedSeed = d.seed;
    draw(false);
    document.querySelector('[data-seed="' + selectedSeed + '"]').focus({ preventScroll: true });
    return;
  }
  if (d.mode || d.group) {
    mode = d.mode || mode;
    group = d.group || group;
    draw(false);
    return;
  }
  if (d.do) handle(d.do);
});
document.addEventListener("keydown", (ev) => {
  if (ev.target.dataset?.node != null && ["Enter", " "].includes(ev.key)) {
    ev.preventDefault();
    inspectNode(Number(ev.target.dataset.node));
  }
});
$("app").addEventListener("change", (ev) => {
  if (ev.target.id === "spot") {
    spot = ev.target.value;
    draw(false);
    $("spot").focus({ preventScroll: true });
  }
});
$("detail").addEventListener("close", () => {
  raw = null;
  $("detail").classList.remove("wide");
  $("detailBody").replaceChildren();
});
draw(false);
