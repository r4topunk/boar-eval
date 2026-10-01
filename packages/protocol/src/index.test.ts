import { describe, expect, it } from "vitest";
import { EvalRequest, EvalTrace, PROTOCOL_VERSION } from "./index";

const config = { commit: "0cfd4a77", arm: "main", modelId: "qwen2.5-1.5b-instruct-q4km", settings: { quickFirst: true }, kit: [], device: { platform: "ios", ramGb: 4 } };

describe("protocol v1", () => {
  it("parses a request", () => {
    const r = EvalRequest.parse({ protocol: PROTOCOL_VERSION, runId: "r1", item: { id: "q1", question: "What is the capital of Australia?" }, config });
    expect(r.seed).toBe(42);
    expect(r.item.lang).toBe("en");
  });
  it("parses a minimal trace and fills defaults", () => {
    const t = EvalTrace.parse({
      protocol: PROTOCOL_VERSION, runId: "r1", itemId: "q1", question: "What is the capital of Australia?",
      engine: { commit: "0cfd4a77", arm: "main" },
      runtime: { adapter: "desktop-node", host: "Apple M4 cpu x4", model: "qwen2.5-1.5b-instruct-q4km", sampler: { temperature: 0, seed: 42 } },
      config,
      route: { task: "lookup", tier: "fast", outcome: "success", reasonCodes: ["task:lookup"] },
      retrieval: { raw: [{ title: "Canberra" }], kept: [{ title: "Canberra" }], dropped: [] },
      answer: { text: "Canberra [1].", cited: ["Canberra"], shown: ["Canberra"], declined: false, weakSources: false },
      timing: { ttftMs: 900, totalMs: 1500, retrievalMs: 80, prefillMs: 600, decodeTokPerSec: 55, promptTokens: 300, outputTokens: 6 },
      createdAt: "2026-10-01T22:00:00Z",
    });
    expect(t.resources).toBeNull();
    expect(t.retrieval.raw[0].section).toBeNull();
  });
  it("rejects a wrong protocol version", () => {
    expect(() => EvalRequest.parse({ protocol: "0.9", runId: "r", item: { id: "q", question: "x" }, config })).toThrow();
  });
});
