async (page) => {
  const offline = page.url().startsWith("file:"),
    errors = [],
    calls = [],
    checks = [];
  const check = (truth, label) => {
    if (!truth) throw Error(label);
    checks.push(label);
  };
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => {
    if (m.type() === "error") errors.push(m.text());
  });
  page.on("request", (r) => {
    if (r.url().startsWith("http")) calls.push(new URL(r.url()).pathname);
  });
  const get = (sel) => page.locator(sel);
  const click = (sel) => get(sel).click({ timeout: 4500 });
  const act = (name) => click((name === "reset" ? ".tools " : "") + '[data-do="' + name + '"]');
  const body = () => get("#app").innerText();
  const has = async (s) => (await body()).includes(s);
  const fits = () => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1);
  const snap = async (name, fullPage = false) => {
    if (offline) return;
    await page.evaluate(() => document.fonts.ready);
    await page.screenshot({ path: "output/playwright/dispatch" + name + ".png", fullPage, scale: "css" });
  };
  const selectCase = (n) => click('[data-choice="' + n + '"]');
  const close = () => act("close");
  const data = async () => {
    await act("receipt");
    const doc = JSON.parse(await get("#detailBody pre").innerText());
    await close();
    return doc;
  };
  if (offline) {
    await page.context().setOffline(true);
    await page.reload();
  }
  await page.setViewportSize({ width: 1440, height: 900 });
  await get(".plant img").waitFor();
  await page.waitForFunction(() => [...document.images].every((i) => i.naturalWidth > 0));
  check(
    (await has("R02")) && (await has("R27")) && !(await has("79.84%")),
    "initial snapshot with outcome hidden",
  );
  check(await fits(), "desktop fits");
  await snap("");
  let record = await data();
  check(
    record.decision === 2 && record.seed === 2000 && !record.keep && !record.batches,
    "pre-decision receipt hides estimates and future",
  );
  await click('.plant [data-mark="blue"]');
  check((await get("#detailBody").innerText()).includes("0.5 米/秒"), "vehicle inspection");
  await close();
  await act("expand");
  check(await get("dialog .plant").isVisible(), "enlarge map");
  await page.keyboard.press("Escape");
  await click('[data-layer="nodes"]');
  check((await get(".nodes").innerText()).includes("N24"), "native grid");
  await snap("-nodes");
  await click('[data-node="2"]');
  check((await get("#detailBody").innerText()).includes("R27"), "inspect recorded node occupants");
  await close();
  await click('[data-layer="scene"]');
  await act("keep");
  check(
    (await has("+18.25")) && (await has("+8.89")) && !(await has("79.84%")),
    "independent samples before reveal",
  );
  await snap("-evidence");
  record = await data();
  check(!record.keep && record.used === 20 && record.batches.length === 3, "estimates only");
  await act("allcars");
  check((await get("#detailBody tbody tr").count()) === 10, "eight screened options and two checks");
  await close();
  await act("reveal");
  check(
    (await has("82.26%")) && (await has("79.84%")) && (await has("R02 表现较好")),
    "keep then reveal both outcomes",
  );
  await snap("-outcome");
  await act("orders");
  check((await get("#detailBody").innerText()).includes("#115"), "affected order IDs");
  await close();
  await act("receipt");
  const download = page.waitForEvent("download");
  await act("download");
  const reader = await (await download).createReadStream();
  let text = "";
  for await (const chunk of reader) text += chunk.toString();
  record = JSON.parse(text);
  check(
    record.keep.on_time === 102 &&
      record.change.on_time === 99 &&
      record.saved.length === 7 &&
      record.hurt.length === 10,
    "export receipts",
  );
  await close();
  await act("back");
  check(await has("候选车初筛"), "revisit evidence");
  await act("reset");
  await act("change");
  await act("reveal");
  check(await has("R27 表现较差"), "override and lose");
  await act("next");
  await act("change");
  await act("reveal");
  check((await has("83.74%")) && (await has("R01 表现较好")), "next case and win");
  await snap("-win");
  await selectCase(2);
  check((await has("4.24")) && (await has("2.12")), "strict trade-off");
  await snap("-tradeoff");
  await click('[data-page="bench"]');
  check((await has("74.96%")) && (await get("[data-seed]").count()) === 30, "all peak pairs");
  await click('[data-seed="1003"]');
  check(await has("−4.09"), "sole loss accessible");
  await act("episode");
  check(JSON.parse(await get("#detailBody pre").innerText()).length === 4, "four methods for a shift");
  await close();
  await snap("-benchmark", true);
  await act("protocol");
  check((await get("#detailBody").innerText()).includes("+22.05"), "fixed-denominator sensitivity");
  await close();
  await click('[data-scene="Tight"]');
  check((await has("90.01%")) && (await has("25 胜")), "Tight paired result");
  await click('[data-page="model"]');
  check((await has("167 次")) && (await has("−48.11")) && (await has("+13.73")), "real model counterexample");
  await snap("-model", true);
  await act("best");
  check(await has("+20.94"), "model strongest point");
  await act("worst");
  await click('[data-mode="history"]');
  check(await has("−48.11"), "matched full-history model");
  await click('[data-group="stress"]');
  await get("#spot").selectOption("3018-stress");
  check((await has("校验未通过")) || (await has("读取超出")), "invalid action retained");
  await act("modelraw");
  check((await get("#detailBody pre").innerText()).includes("gpt-6.3-astra"), "raw model responses");
  await close();
  await click('nav [data-page="play"]');
  await selectCase(0);
  for (const [width, height] of [
    [1280, 720],
    [1024, 768],
    [768, 1024],
    [390, 844],
    [360, 800],
    [320, 680],
  ]) {
    await page.setViewportSize({ width, height });
    await act("reset");
    check(await fits(), "no page overflow " + width);
    if (width === 390) {
      await snap("-mobile");
      await selectCase(2);
      await snap("-mobile-tradeoff");
      await selectCase(0);
    }
    await act("change");
    check(await fits(), "evidence fits " + width);
    await act("reveal");
    check((await fits()) && (await has("79.84%")), "reveal fits " + width);
    if (width === 390) await snap("-mobile-result", true);
  }
  for (const name of ["bench", "model"]) {
    await click('nav [data-page="' + name + '"]');
    check(await fits(), name + " mobile layout");
  }
  check(!calls.length, "no remote requests during dispatch interaction");
  await click("#legacy");
  if (offline) {
    check((await get("dialog details").count()) === 4, "four legacy cases cached");
    check(!calls.length, "offline with networking disabled");
  } else {
    await get("#wave").waitFor();
    check((await get("#nav button").count()) === 4, "four original scenarios");
    check(
      calls.every((c) => ["/index.html", "/style.css", "/ui.js", "/run", "/favicon.ico"].includes(c)),
      "only local legacy routes",
    );
  }
  check(!errors.length, "page errors " + JSON.stringify(errors));
  return { status: "pass", checks, dispatchRequests: 0, offline };
}
