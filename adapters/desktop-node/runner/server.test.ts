import { describe, expect, it } from "vitest";
import {
  applyData,
  budgetExceeded,
  maxTokensFor,
  newStreamState,
  parsePsRss,
  requestFor,
  rssSampler,
  serverVersion,
  sseData,
  THINKING_BUDGET_MESSAGE,
} from "./server";

const chunk = (delta: Record<string, string>, extra: Record<string, unknown> = {}) =>
  JSON.stringify({ choices: [{ index: 0, delta, finish_reason: null }], object: "chat.completion.chunk", ...extra });

describe("request bodies", () => {
  const messages = [{ role: "system", content: "s" }, { role: "user", content: "q" }];
  it("chat: node-path arithmetic and sampler, no prompt cache, thinking off when the engine says so", () => {
    const { path, body } = requestFor({ messages, nPredict: 512, enableThinking: false, thinkingBudget: 256 }, 0, 42);
    expect(path).toBe("/v1/chat/completions");
    expect(body).toMatchObject({ messages, stream: true, max_tokens: 512, temperature: 0, top_k: 40, top_p: 0.95, min_p: 0.05, seed: 42,
                                 cache_prompt: false, chat_template_kwargs: { enable_thinking: false } });
    expect(body).not.toHaveProperty("thinking_budget_tokens");
  });
  it("chat: a thinking budget raises max_tokens and is sent per request with the app's message", () => {
    const { body } = requestFor({ messages, nPredict: 512, thinkingBudget: 256 }, undefined, 7);
    expect(body).toMatchObject({ max_tokens: 768, temperature: 0.7, seed: 7, thinking_budget_tokens: 256, reasoning_budget_message: THINKING_BUDGET_MESSAGE });
    expect(body).not.toHaveProperty("chat_template_kwargs");
  });
  it("request temperature overrides the engine's; engine's overrides the default", () => {
    expect(requestFor({ messages, temperature: 0.2 }, 0, 1).body.temperature).toBe(0);
    expect(requestFor({ messages, temperature: 0.2 }, undefined, 1).body.temperature).toBe(0.2);
  });
  it("completion: prompt + the node path's stop fallback", () => {
    const { path, body } = requestFor({ prompt: "Q: x\nA:" }, 0, 42);
    expect(path).toBe("/completion");
    expect(body).toMatchObject({ prompt: "Q: x\nA:", n_predict: 512, stop: ["\nUser:", "\nQuestion:"], cache_prompt: false });
  });
  it("maxTokensFor", () => {
    expect(maxTokensFor({})).toBe(512);
    expect(maxTokensFor({ nPredict: 200, thinkingBudget: 128 })).toBe(328);
    expect(maxTokensFor({ nPredict: 200, thinkingBudget: 128, enableThinking: false })).toBe(200);
  });
});

describe("SSE parsing", () => {
  it("splits complete data lines and keeps the partial tail", () => {
    const { datas, rest } = sseData(`data: {"a":1}\r\n\ndata: {"b":2}\n: comment\ndata: {"c"`);
    expect(datas).toEqual([`{"a":1}`, `{"b":2}`]);
    expect(rest).toBe(`data: {"c"`);
  });
  it("reassembles a payload split across network chunks", () => {
    let buf = "";
    const got: string[] = [];
    for (const piece of [`data: {"x":`, `"y"}\n\nda`, `ta: [DONE]\n\n`]) {
      const r = sseData(buf + piece);
      buf = r.rest;
      got.push(...r.datas);
    }
    expect(got).toEqual([`{"x":"y"}`, "[DONE]"]);
  });
});

describe("reasoning / content split", () => {
  it("reasoning_content stays hidden, content streams, first-text skips whitespace, timings map", () => {
    const st = newStreamState();
    const shown: string[] = [];
    const on = (c: string) => shown.push(c);
    applyData(st, chunk({ role: "assistant", content: "" }), 1, on);
    applyData(st, chunk({ reasoning_content: "Let me" }), 10, on);
    applyData(st, chunk({ reasoning_content: " think." }), 20, on);
    applyData(st, chunk({ content: "\n\n" }), 30, on);
    applyData(st, chunk({ content: "Canberra" }), 40, on);
    applyData(st, chunk({ content: " [1]." }), 50, on);
    applyData(st, JSON.stringify({ choices: [{ delta: {}, finish_reason: "stop" }], timings: { prompt_n: 300, prompt_ms: 600.5, predicted_n: 6, predicted_ms: 100 } }), 60, on);
    applyData(st, "[DONE]", 61, on);
    expect(shown.join("")).toBe("\n\nCanberra [1].");
    expect(st.content).toBe("\n\nCanberra [1].");
    expect(st.reasoning).toBe("Let me think.");
    expect(st).toMatchObject({ reasoningTokens: 2, firstReasoningMs: 10, firstTextMs: 40, finishReason: "stop", done: true,
                               timings: { promptTokens: 300, promptMs: 600.5, predictedTokens: 6, predictedMs: 100 } });
  });
  it("no reasoning: firstReasoningMs stays null", () => {
    const st = newStreamState();
    applyData(st, chunk({ content: "Hi" }), 5);
    expect(st).toMatchObject({ reasoningTokens: 0, firstReasoningMs: null, firstTextMs: 5 });
  });
  it("/completion chunks: content + stop + timings", () => {
    const st = newStreamState();
    applyData(st, JSON.stringify({ content: "Can", stop: false }), 3);
    applyData(st, JSON.stringify({ content: "", stop: true, timings: { prompt_n: 10, prompt_ms: 20, predicted_n: 2, predicted_ms: 30 } }), 9);
    expect(st).toMatchObject({ content: "Can", firstTextMs: 3, done: true, timings: { promptTokens: 10, predictedTokens: 2 } });
  });
  it("a server error payload throws; non-JSON is ignored", () => {
    expect(() => applyData(newStreamState(), JSON.stringify({ error: { code: 500, message: "template error" } }), 1)).toThrow(/template error/);
    expect(applyData(newStreamState(), "not json", 1)).toBe(false);
  });
  it("budget flag: only above the budget, only when thinking is on", () => {
    expect(budgetExceeded(257, 256, undefined)).toBe(true);
    expect(budgetExceeded(256, 256, undefined)).toBe(false);
    expect(budgetExceeded(900, 256, false)).toBe(false);
    expect(budgetExceeded(900, undefined, undefined)).toBe(false);
  });
});

describe("RSS sampling (stubbed ps + timers)", () => {
  it("per-window peak and run peak, in bytes; ignores failed reads", async () => {
    const reads = [1000, 3000, null, 2000, 500, 4000];
    let i = 0;
    let tick: (() => void) | null = null;
    const s = rssSampler(async () => reads[i++] ?? null, 250, { set: (f) => (tick = f), clear: () => (tick = null) });
    s.start(); // 1000
    await s.sample(); // in flight -> same promise
    tick!(); await Promise.resolve(); await new Promise((r) => setTimeout(r, 0)); // 3000
    tick!(); await new Promise((r) => setTimeout(r, 0)); // null
    expect(await s.stop()).toBe(3000 * 1024 * 1); // + final read 2000
    expect(tick).toBeNull();
    s.start(); // 500
    await new Promise((r) => setTimeout(r, 0));
    expect(await s.stop()).toBe(4000 * 1024); // final read 4000
    expect(s.runPeakBytes).toBe(4000 * 1024);
  });
  it("parses ps output", () => {
    expect(parsePsRss("  123456\n")).toBe(123456);
    expect(parsePsRss("")).toBeNull();
  });
});

describe("server version", () => {
  it("formats --version with the checkout's tag", () => {
    const v = "version: 0.4.1-dev (build 1, commit 4bc272f)\nbuilt with AppleClang 17.0.0.17000319 for Darwin arm64\n";
    expect(serverVersion(v, "b11010")).toBe("b11010 (4bc272f; 0.4.1-dev build 1)");
    expect(serverVersion(v)).toBe("(4bc272f; 0.4.1-dev build 1)");
  });
});
