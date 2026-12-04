// 验证管理页面使用的真实角色映射、规则校验和批量审核请求。
import assert from "node:assert/strict";
import { test } from "node:test";

import { platformRequest } from "./api.js";
import { checkWeights, loadRuleDraft, navigationFor, reviewPayload, rulePayload } from "./platform-forms.js";

test("七维权重仅在每项有效且合计 100% 时可以保存", () => {
  const weights = { D1: "10.1", D2: "14.9", D3: "20", D4: "0", D5: "50", D6: "5", D7: "0" };
  assert.deepEqual(checkWeights(weights), { total: 100, valid: true });
  assert.deepEqual(checkWeights({ ...weights, D1: "10" }), { total: 99.9, valid: false });
  assert.equal(checkWeights({ ...weights, D4: "" }).valid, false);
  assert.equal(checkWeights({ ...weights, D4: -5, D6: 10 }).valid, false);
  assert.equal(checkWeights({ ...weights, D4: Infinity }).valid, false);
});

test("历史缺键与空值使用受控空字符串，保存空值、零分和小数门槛", () => {
  const rule = { weights: { D2: "100" }, thresholds: { D2: "0.15" }, max_refine_k: "50", neutral_score: "50",
    safety: { fit_rms_mm: 0.95 } };
  for (const [stored, input, submitted] of [[{}, "", null], [{ min_reliable_score: null }, "", null],
    [{ min_reliable_score: 0 }, "0", 0], [{ min_reliable_score: 72.5 }, "72.5", 72.5]]) {
    const draft = loadRuleDraft({ ...rule, ...stored });
    assert.equal(draft.min_reliable_score, input);
    assert.deepEqual(rulePayload(draft), { weights: { D2: 100 }, thresholds: { D2: 0.15 }, max_refine_k: 50,
      neutral_score: 50, safety: rule.safety, min_reliable_score: submitted });
    assert.equal(rulePayload({ ...draft, min_reliable_score: "" }).min_reliable_score, null);
  }
});

test("导航、企业台账、管理后台和邀请码入口实施四角色门禁", () => {
  const views = (role) => navigationFor(role).map((item) => item.id);
  assert.deepEqual(views("SYS_ADMIN"), ["workbench", "admin"]);
  assert.deepEqual(views("ENT_ADMIN"), ["workbench", "ledger"]);
  assert.deepEqual(views("ENT_USER"), ["workbench", "ledger"]);
  assert.deepEqual(views("TRIAL_USER"), ["workbench", "bind"]);
  assert.deepEqual(views(undefined), ["workbench"]);
  assert.deepEqual(views("UNKNOWN"), ["workbench"]);
});

test("批量审核仅发送适用字段，完整传输 int64 编号与逐件结果", async (context) => {
  const max = "9223372036854775807";
  const ids = new Set(["2", max]);
  const passed = reviewPayload(ids, "approve", { publicDemo: true, reason: "不发送" });
  assert.deepEqual(passed, { model_ids: ["2", max], action: "approve", public_demo: true });
  const rejected = reviewPayload(ids, "reject", { publicDemo: true, reason: "  请重提  " });
  assert.deepEqual(rejected, { model_ids: ["2", max], action: "reject", reason: "请重提" });
  assert.throws(() => reviewPayload(ids, "reject", { reason: "   " }), /驳回原因/);
  assert.throws(() => reviewPayload([], "approve"), /待审模型/);
  assert.throws(() => reviewPayload(["2", "2"], "approve"), /待审模型/);
  assert.throws(() => reviewPayload(["9223372036854775808"], "approve"), /待审模型/);

  context.mock.method(globalThis, "fetch", async (url, options) => {
    assert.equal(url, "/api/v1/admin/models/batch-review");
    assert.equal(options.method, "POST");
    assert.equal(options.headers.get("Authorization"), "Bearer local-test-token");
    assert.deepEqual(JSON.parse(options.body), rejected);
    return new Response(`{"results":[{"model_id":2,"status_code":200},{"model_id":${max},"status_code":409}]}`);
  });
  assert.deepEqual(await platformRequest("/admin/models/batch-review", "local-test-token", { data: rejected }),
    { results: [{ model_id: "2", status_code: 200 }, { model_id: max, status_code: 409 }] });
});
