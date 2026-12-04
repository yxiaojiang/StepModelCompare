// 渲染真实结果组件，验证历史任务以及启用最低分后的提示。
import assert from "node:assert/strict";
import { test } from "node:test";

import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

test("结果只在低分计数为正时显示提示，并可同时显示截断提示与待复核", async () => {
  const vite = await createServer({ configFile: false, server: { middlewareMode: true, watch: null, ws: false } });
  try {
    const { Results } = await vite.ssrLoadModule("/src/results.jsx");
    const render = (result) => renderToStaticMarkup(React.createElement(Results, { result, selected: {} }));
    for (const result of [undefined, {}, { below_min_score_count: null }, { below_min_score_count: 0 }]) {
      assert.doesNotMatch(render(result), /低于最低分未列出/);
    }
    const html = render({ below_min_score_count: 2, termination: "truncated_by_k", needs_review_items: [
      { model_id: "1", model_name: "镜像件", needs_review: true, review_reason: "HANDEDNESS_MISMATCH" },
    ] });
    assert.match(html, /另有 2 件低于最低分未列出/);
    assert.match(html, /已达到精排上限/);
    assert.match(html, /存在镜像风险/);
  } finally {
    await vite.close();
  }
});
