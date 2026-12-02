// 验证客户端保留 int64 路由编号，且令牌只发送在请求头中。
import assert from "node:assert/strict";
import { test } from "node:test";

import { clearTabSession, fetchPreview, loadTabSession, platformRequest, pollJob, saveTabSession, selectModel } from "./api.js";

test("轮询、选中和授权预览完整传输 int64 编号", async (context) => {
  const large = "9223372036854775807";
  const mock = context.mock.method(globalThis, "fetch", async (url, options) => {
    assert.equal(options.headers.get("Authorization"), "Bearer local-test-token");
    assert.equal(options.redirect, "error");
    assert.ok(url.startsWith("/api/v1/compare/jobs/" + large));
    assert.ok(!url.includes("token"));
    if (url.endsWith("/select")) {
      assert.deepEqual(JSON.parse(options.body), { model_id: large });
      return new Response('{"selected":true}');
    }
    if (url.endsWith("/glb")) {
      assert.ok(url.endsWith("/models/" + large + "/glb"));
      return new Response("glTF");
    }
    return new Response('{"job_id":' + large + ',"status":"DONE","candidates":[{"model_id":' + large + '}]}');
  });
  const result = await pollJob("local-test-token", large);
  assert.equal(result.job_id, large);
  assert.equal(result.candidates[0].model_id, large);
  assert.deepEqual(await selectModel("local-test-token", large, large), { selected: true });
  assert.equal(new TextDecoder().decode(await fetchPreview("local-test-token", large, large)), "glTF");
  assert.equal(mock.mock.callCount(), 3);
});

test("注册请求不在 URL 或认证头传递凭证，注册开关使用管理员 PATCH", async (context) => {
  const form = { username: "试用账号", password: "example-password", captcha_token: "local-challenge",
    captcha_answer: "ABCDE" };
  context.mock.method(globalThis, "fetch", async (url, options) => {
    if (url === "/api/v1/auth/register") {
      assert.equal(options.method, "POST");
      assert.equal(options.headers.has("Authorization"), false);
      assert.deepEqual(JSON.parse(options.body), form);
      return new Response('{"error_code":"CAPTCHA_INVALID"}', { status: 422 });
    }
    assert.equal(url, "/api/v1/admin/settings/registration");
    assert.equal(options.method, "PATCH");
    assert.equal(options.headers.get("Authorization"), "Bearer local-admin-token");
    assert.deepEqual(JSON.parse(options.body), { public_registration_enabled: true });
    return new Response('{"public_registration_enabled":true}');
  });
  await assert.rejects(platformRequest("/auth/register", null, { data: form }), /验证码错误或已过期/);
  assert.deepEqual(await platformRequest("/admin/settings/registration", "local-admin-token", {
    method: "PATCH", data: { public_registration_enabled: true },
  }), { public_registration_enabled: true });
});

test("单标签页会话至少保存 24 小时且不同标签页账号互相独立", () => {
  const createStorage = () => {
    const map = new Map();
    return {
      getItem: (key) => (map.has(key) ? map.get(key) : null),
      setItem: (key, value) => map.set(key, String(value)),
      removeItem: (key) => map.delete(key),
    };
  };
  const tabA = createStorage();
  const tabB = createStorage();
  const base = 1_700_000_000_000;

  saveTabSession({ access_token: "tok-admin", username: "admin", role: "SYS_ADMIN", expires_in: 86400 }, tabA, base);
  saveTabSession({ access_token: "tok-cs2", username: "cs2", role: "ENT_USER", expires_in: 86400 }, tabB, base);

  // 23 小时后两标签页均仍有效且各自保持独立身份。
  const after23h = base + 23 * 3600 * 1000;
  assert.equal(loadTabSession(tabA, after23h).username, "admin");
  assert.equal(loadTabSession(tabB, after23h).username, "cs2");

  // 退出标签页 A 不影响标签页 B。
  clearTabSession(tabA);
  assert.equal(loadTabSession(tabA, after23h), null);
  assert.equal(loadTabSession(tabB, after23h).username, "cs2");

  // 超过 24 小时后自动失效并清理。
  assert.equal(loadTabSession(tabB, base + 86400 * 1000 + 1), null);
});
