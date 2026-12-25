async (page) => {
  const errors = [],
    checks = [];
  let requests = 0;
  page.on("pageerror", (err) => errors.push(String(err)));
  page.on("console", (msg) => {
    if (msg.type() === "error") errors.push(msg.text());
  });
  page.on("response", (r) => {
    if (r.status() >= 400) errors.push(r.url());
  });
  page.on("request", (r) => {
    if (r.url().endsWith("/run")) requests++;
  });
  page.on("requestfailed", (r) => errors.push(r.url()));
  const check = (ok, name) => {
    if (!ok) throw Error(name);
    checks.push(name);
  };
  const get = (sel) => page.locator(sel);
  const button = (id) => get('[data-do="' + id + '"]');
  const act = async (id) => button(id).click({ timeout: 3000 });
  const loaded = async (f) => {
    const resp = page.waitForResponse((r) => r.url().endsWith("/run"), {
      timeout: 4000,
    });
    await f();
    const r = await resp,
      d = await r.json();
    if (d.error) throw Error(d.error);
    await page.waitForFunction(
      (key) => document.querySelector("#wave")?.textContent.includes(key),
      d.run.toUpperCase(),
      { timeout: 3500 },
    );
  };
  const visit = async (id) => loaded(() => act("scene-" + id));
  const text = (sel) => get(sel).innerText();
  const screen = async (name) => {
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.screenshot({
      path: "output/playwright/" + name + ".png",
      scale: "css",
    });
  };
  const fits = () =>
    page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    );
  const download = async (id) => {
    const event = page.waitForEvent("download");
    await act(id);
    const stream = await (await event).createReadStream();
    let result = "";
    for await (const chunk of stream) result += chunk.toString();
    return result;
  };
  await page.setViewportSize({ width: 1440, height: 900 });
  await loaded(() => page.reload());
  check((await text(".advice")).includes("库存"), "ten starts with X");
  await screen("gold");
  await act("tab-3");
  await act("monitor");
  await page.getByText(/终端队列/).waitFor({ timeout: 3000 });
  check((await text("#detail")).includes("只读观察"), "read-only CLI monitor");
  await page.keyboard.press("Escape");
  await act("tab-0");
  await act("step");
  check((await text("#clock")).includes("t+01"), "clock");
  await act("tab-1");
  await act("e-E1");
  check((await text("#detail")).includes('"as_of": 0'), "open proof");
  await page.keyboard.press("Escape");
  await act("step");
  await act("step");
  check((await text("#panel")).includes("差距 0"), "whole tree review");
  const rec = JSON.parse(await download("json"));
  check(
    rec.trace.at(-1).state.spent === 12 && rec.reference.value === 2,
    "exported gold cost",
  );
  const before = requests;
  await act("replay");
  await act("play");
  await act("play");
  check(await button("step").isEnabled(), "pause");
  await act("step");
  check(requests === before, "no replay network");
  await loaded(() => get("#deadline").press("ArrowLeft"));
  check((await text(".advice")).includes("人工兜底"), "nine stops");
  await loaded(() => get("#method").selectOption("B3"));
  await act("step");
  await act("step");
  check((await text("#decision")).includes("已失去兜底"), "failure trace");
  await visit("gold");
  await loaded(async () => {
    await get("#fee").fill("5");
    await get("#fee").press("Tab");
  });
  check((await text(".advice")).includes("人工兜底"), "fee change");
  await loaded(() => get("#bits").selectOption("11"));
  await loaded(() => get("#reset").click());
  check((await get("#bits").inputValue()) === "10", "reset");
  await visit("route");
  await screen("route");
  check(await fits(), "desktop");
  await button("aisle-A10").press("Enter");
  check((await text("#canvas")).includes("112 距离单位"), "keyboard route");
  await page.getByRole("button", { name: "查看 A11" }).press("Enter");
  check((await text("#canvas")).includes("无可行路线"), "blocked route");
  await act("step");
  check((await text(".advice")).includes("A09"), "switch on replenishment");
  await act("step");
  check((await text("#canvas")).includes("A09"), "selected route retained");
  await loaded(() => get("#layout").selectOption("2"));
  check((await text("#canvas")).includes("SPRP-SS"), "public layout");
  await page.setViewportSize({ width: 1280, height: 800 });
  await visit("change");
  await act("step");
  for (const [kind, plan] of [
    ["note", "主货位直发"],
    ["reserve", "备用批次"],
    ["revoke", "隔离批次"],
  ]) {
    await loaded(() => act("inject-" + kind));
    check((await text(".advice")).includes(plan), kind);
  }
  await act("tab-1");
  check((await text("#panel")).includes("失效"), "revoked proof");
  await screen("compact");
  check(await fits(), "compact");
  await act("step");
  await loaded(() => act("inject-note"));
  check((await text(".advice")).includes("主货位直发"), "post-commit fork");
  await visit("late");
  await act("step");
  check((await text("#decision")).includes("3 分钟"), "minimum intervention");
  check((await download("md")).includes("Request +3 min"), "handover export");
  await page.click("#english");
  check(
    (await text("#translation")).includes("No approval granted"),
    "bilingual",
  );
  await page.click("#english");
  await page.click("#results");
  await page.waitForFunction(
    () =>
      Array.from(document.images).length === 3 &&
      Array.from(document.images).every((i) => i.naturalWidth > 0),
  );
  await page.keyboard.press("Escape");
  await page.setViewportSize({ width: 390, height: 844 });
  await visit("route");
  check(await fits(), "mobile width");
  await screen("mobile");
  await visit("gold");
  await act("manual");
  await loaded(() => act("go-auto"));
  check(
    (await text("#decision")).includes("已拒绝"),
    "unsupported commit refused",
  );
  await page.goto(new URL("/replay.html",page.url()).href);
  const replayRequests=requests;
  check(await fits(),"mobile standalone");
  await page.setViewportSize({width:1280,height:900});
  await page.click("#next");
  await page.click("#next");
  await page.click("#next");
  check((await text("#cards")).includes("存在不可行分支"),"counterexample");
  await page.screenshot({path:"output/playwright/replay.png",fullPage:true,scale:"css"});
  await page.selectOption("#world","11");
  await page.click("#next");
  await page.click("#next");
  await page.click("#next");
  check((await text("#cards")).includes("已完成 · 自动线"),"both true branch");
  check(requests===replayRequests,"standalone replay has no backend calls");
  check(
    !errors.length,
    errors.length ? JSON.stringify(errors) : "clean console and network",
  );
  return { status: "browser_pass", checks, requests };
}
