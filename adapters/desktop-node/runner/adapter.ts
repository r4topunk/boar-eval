/**
 * boar-eval desktop-node adapter: EvalRequest jsonl in, one EvalTrace per request out, from BOAR's REAL answer engine
 * (`createAnswerer`, src/routing/answer.ts) running in Node. Derived from rnd/kiln/exp-06-desktop-answerer/runner/answerer.ts
 * (same wiring, same node-llama-cpp engine and sampler, same shims), so exp-06 runs are reproducible here.
 *
 * Layout on the Mac mini (setup.sh): <tree> = ~/boar/kiln/be-<sha8>[-<arm>] holds the engine's src/ at a commit
 * (`git archive`, optionally + an arm patch) plus COMMIT / ARM / PATCH_SHA256; this runner lives in <tree>/be/.
 * Zero edits to engine source: only native modules are swapped (app-shims/: expo-sqlite, expo-file-system, llama.rn
 * embeddings, ram-monitor = SIMULATED RAM, react-native Platform = simulated platform), and generation goes to
 * node-llama-cpp through the AnswerEngine dependency.
 *
 * retrieval.raw = what deps.retrieve returned (the engine's single retrieve dependency, wrapped here) BEFORE the
 * engine's gates (onTopic, compressContext, source gates); kept = the AnswerResult's final sources; dropped = raw − kept.
 *
 *   be/node_modules/.bin/tsx be/adapter.ts --requests be/runs/<runId>/requests.jsonl --out be/runs/<runId>/traces.jsonl
 *     [--ids a,b] [--threads 4] [--gpu] [--timeout-ms 120000] [--corpus essential|bundled] [--places a.sqlite,b.sqlite]
 *     [--token-events-max 64] [--event-source-text] [--backend node|server --server-bin <llama-server>]
 * --backend server: generation through a pinned llama-server over HTTP/SSE (makeServerEngine) instead of in-process
 * node-llama-cpp; the default ("node") is unchanged. Spec: rnd/research/anvil/specs/adapter-llama-server-backend.md.
 * Every request in a file must share one config (commit, arm, model, settings, kit, device, seed, temperature).
 */
import { execFile, execFileSync, spawn, spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { appendFileSync, createReadStream, existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { createServer } from "node:net";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import os from "node:os";
import { EvalRequest, EvalTrace, PROTOCOL_VERSION } from "./protocol";
import {
  capTokenEvents,
  citedTitles,
  droppedOf,
  mapEvent,
  round1,
  shownTitles,
  sourceRef,
  taskOf,
  warningCodes,
  type ChunkLike,
  type SourceRef,
  type TraceEvent,
} from "./trace";
import { applyData, budgetExceeded, newHiddenState, newStreamState, nodeChatOptions, nodeHidden, parsePsRss, requestFor, rssSampler, serverVersion, sseData } from "./server";

const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = join(HERE, "..");
const HOME = os.homedir();
const SHARED_MODELS = process.env.BOAR_SHARED_MODELS ?? join(HOME, "boar/shared-models");
const PACK_DIRS = (process.env.BOAR_EVAL_PACK_DIRS ?? `${HOME}/boar/shared-data/packs:${HOME}/boar/shared-data/crypto`).split(":");

// ---------------------------------------------------------------- args + requests (before any app import: shims read env)
const argv = process.argv.slice(2);
const get = (k: string, d?: string) => (argv.includes(k) ? argv[argv.indexOf(k) + 1] : d);
const cli = {
  requests: get("--requests"),
  out: get("--out"),
  ids: get("--ids")?.split(",").filter(Boolean),
  threads: Number(get("--threads", "4")),
  gpu: argv.includes("--gpu"),
  timeoutMs: Number(get("--timeout-ms", "120000")),
  corpus: get("--corpus", "essential") as "bundled" | "essential",
  places: get("--places")?.split(",").filter(Boolean) ?? [],
  tokenEventsMax: Number(get("--token-events-max", process.env.BOAR_EVAL_TOKEN_EVENTS_MAX ?? "64")),
  /** Keep each source's passage text (as placed in the prompt) in `sources` events: exact key-in-context. Off by default. */
  eventSourceText: argv.includes("--event-source-text"),
  backend: get("--backend", "node") as "node" | "server",
  serverBin: get("--server-bin"),
};
if (!cli.requests || !cli.out) throw new Error("--requests and --out are required");
if (cli.backend !== "node" && cli.backend !== "server") throw new Error(`--backend must be node or server, got ${cli.backend}`);
if (cli.backend === "server" && !cli.serverBin) throw new Error("--backend server needs --server-bin <llama-server>");

function fail(msg: string): never {
  console.error(`[desktop-node] FATAL: ${msg}`);
  process.exit(1);
}

let requests: EvalRequest[] = readFileSync(cli.requests, "utf8")
  .split("\n")
  .map((l, i) => [l, i] as const)
  .filter(([l]) => l.trim())
  .map(([l, i]) => {
    const r = EvalRequest.safeParse(JSON.parse(l));
    if (!r.success) fail(`requests line ${i + 1}: ${r.error.issues.map((x) => `${x.path.join(".")}: ${x.message}`).join("; ")}`);
    return r.data;
  });
if (cli.ids) {
  const missing = cli.ids.filter((id) => !requests.some((r) => r.item.id === id));
  if (missing.length) fail(`--ids not in the requests: ${missing.join(",")}`);
  requests = requests.filter((r) => cli.ids!.includes(r.item.id));
}
if (!requests.length) fail("no requests");
const sig = (r: EvalRequest) => JSON.stringify({ runId: r.runId, config: r.config, seed: r.seed, temperature: r.temperature ?? null });
if (requests.some((r) => sig(r) !== sig(requests[0]))) fail("all requests in one file must share runId, config, seed and temperature");
const R0 = requests[0];
const config = R0.config;

// The tree this runner sits in must be the engine the requests ask for.
const treeCommit = readFileSync(join(ROOT, "COMMIT"), "utf8").trim();
const treeArm = existsSync(join(ROOT, "ARM")) ? readFileSync(join(ROOT, "ARM"), "utf8").trim() : "main";
const patchSha = existsSync(join(ROOT, "PATCH_SHA256")) ? readFileSync(join(ROOT, "PATCH_SHA256"), "utf8").trim() : null;
if (!treeCommit.startsWith(config.commit)) fail(`requests ask for commit ${config.commit}, this tree is ${treeCommit}`);
// A config-only variant of an unpatched tree ("main~persona-p2": same engine, other settings) runs on that tree.
const armOk = treeArm === config.arm || (!patchSha && config.arm.startsWith(`${treeArm}~`));
if (!armOk) fail(`requests ask for arm "${config.arm}", this tree is arm "${treeArm}"`);

process.env.BOAR_EVAL_RAM_BYTES = String(Math.round(config.device.ramGb * 1024 ** 3));
process.env.BOAR_EVAL_PLATFORM = config.device.platform;
process.env.BOAR_APP_GPU = cli.gpu ? "1" : process.env.BOAR_APP_GPU ?? "1"; // embeddings: Metal is fine (not timed)

// ---------------------------------------------------------------- models (sha256 = HF LFS oid)
const MODELS: Record<string, { file: string; sha256: string }> = {
  "qwen2.5-1.5b-instruct-q4km": { file: "Qwen2.5-1.5B-Instruct-Q4_K_M.gguf", sha256: "1adf0b11065d8ad2e8123ea110d1ec956dab4ab038eab665614adba04b6c3370" },
  "qwen3-4b-instruct-2507-q4km": { file: "Qwen3-4B-Instruct-2507-Q4_K_M.gguf", sha256: "3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597" },
  // Anvil card gemma4-e4b-reader-android; sha256 = the app catalog's (manifest.ts gemma-4-e4b-it-q4_0).
  "gemma-4-e4b-it-q4_0": { file: "gemma-4-E4B-it-qat-Q4_0.gguf", sha256: "676c35070db6dbe52f93e9c864ee0fba4eddea94b9c875d9cb10daff453fbaee" },
};
const EMBED_FILE = "bge-small-en-v1.5-q8_0.gguf";
const EMBED_SHA256 = "ec38e8da142596baa913124ae50550de284b6916bf59577ef2f0cb9660c2f514";

async function sha256File(path: string) {
  const h = createHash("sha256");
  for await (const c of createReadStream(path)) h.update(c as Buffer);
  return h.digest("hex");
}

/** A kit PackRef -> the pack file on this host (<id>.sqlite in BOAR_EVAL_PACK_DIRS), sha256-checked. */
async function resolveKit() {
  const files: string[] = [];
  for (const ref of config.kit) {
    const path = PACK_DIRS.map((d) => join(d, `${ref.id}.sqlite`)).find((p) => existsSync(p));
    if (!path) fail(`kit pack ${ref.id}: no ${ref.id}.sqlite in ${PACK_DIRS.join(", ")}`);
    const got = await sha256File(path);
    if (got !== ref.sha256) fail(`kit pack ${ref.id}: ${path} has sha256 ${got}, the request pins ${ref.sha256}`);
    files.push(path);
  }
  return files;
}

// ---------------------------------------------------------------- shims + app retrieval (exp-06 setupAppRetrieval)
async function setupAppRetrieval(packFiles: string[]) {
  const { registerHooks } = await import("node:module");
  const shim = (f: string) => new URL(`./app-shims/${f}`, import.meta.url).href;
  const SHIMS: Record<string, string> = {
    "expo-sqlite": shim("expo-sqlite.mjs"), "expo-file-system": shim("expo-file-system.mjs"),
    "expo-file-system/legacy": shim("expo-file-system.mjs"), "llama.rn": shim("llama-rn.mjs"),
    "react-native": shim("react-native.mjs"), "ram-monitor": shim("ram-monitor.mjs"),
  };
  (registerHooks as any)({
    resolve: (spec: string, ctx: any, next: any) => {
      if (SHIMS[spec]) return { url: SHIMS[spec], shortCircuit: true };
      try {
        return next(spec, ctx);
      } catch (e) {
        if (/^[./]/.test(spec)) throw e;
        return next(spec, { ...ctx, parentURL: import.meta.url });
      }
    },
  });
  const { symlinkSync, rmSync } = await import("node:fs");
  const code = ["src/rag/seedCorpus.ts", "src/rag/db.ts", "src/rag/retrieve.ts", "src/rag/packs.ts", "src/models/manifest.ts"]
    .map((f) => (existsSync(join(ROOT, f)) ? readFileSync(join(ROOT, f), "utf8") : "")).join("\n");
  const key = createHash("sha256").update(code).update(cli.corpus).update(packFiles.join(",")).update(cli.places.join(",")).digest("hex").slice(0, 16);
  const appDir = join(HERE, ".cache", "appdir", key);
  process.env.BOAR_APP_DIR = appDir;
  mkdirSync(join(appDir, "corpus"), { recursive: true });
  const manifest: any = await import(join(ROOT, "src/models/manifest.ts"));
  const catalog: any[] = [...(manifest.MODEL_CATALOG ?? []), ...(manifest.CORPUS_CATALOG ?? [])];
  const link = (src: string, rel: string) => {
    const dst = join(appDir, rel);
    mkdirSync(dirname(dst), { recursive: true });
    rmSync(dst, { force: true });
    symlinkSync(src, dst);
  };
  const emb = catalog.find((m) => m.kind === "embedding" && m.required);
  link(join(SHARED_MODELS, EMBED_FILE), emb.filename);
  if (cli.corpus === "essential") for (const id of ["corpus-standard", "corpus-full"]) {
    const entry = catalog.find((m) => m.id === id);
    if (!entry) fail(`catalog has no ${id}`);
    link(join(ROOT, "assets/corpus", `${id}.json`), entry.filename);
  }
  for (const m of ["src/rag/cryptoPack.ts", "src/rag/preparedness.ts"]) if (existsSync(join(ROOT, m))) await import(join(ROOT, m));
  for (const p of packFiles) {
    const id = p.split("/").pop()!.replace(/\.sqlite$/, "");
    const filename = catalog.find((m) => m.id === id)?.filename ?? `corpus/${id}.sqlite`;
    link(p, filename);
  }
  for (const p of cli.places) link(p, join("poi", p.split("/").pop()!));
  const { embeddingEngine } = await import(join(ROOT, "src/rag/embed.ts"));
  await embeddingEngine.load(emb.filename);
  const { seedKnowledgeBaseIfEmpty } = await import(join(ROOT, "src/rag/seedCorpus.ts"));
  await seedKnowledgeBaseIfEmpty();
  const lex: any = await import(join(ROOT, "src/rag/ptLexiconAsset.ts"));
  if (!Object.keys(lex.ptLexicon() ?? {}).length) fail("LEXICON-NOT-LOADED: the app's PT lexicon did not load");
  let geo: any = null;
  const point: { current: { lat: number; lon: number; accuracyM: number } | null } = { current: null };
  if (existsSync(join(ROOT, "src/routing/geoWiring.ts")) && existsSync(join(ROOT, "src/rag/pois.ts"))) {
    const { geoProvidersFrom } = await import(join(ROOT, "src/routing/geoWiring.ts"));
    const pois = await import(join(ROOT, "src/rag/pois.ts"));
    const regions = existsSync(join(ROOT, "src/rag/poiRegions.ts")) ? await import(join(ROOT, "src/rag/poiRegions.ts")) : { POI_REGIONS: [] };
    const fix = async () => point.current ?? { error: "unavailable" as const };
    geo = geoProvidersFrom({
      installedPoiPacks: pois.installedPoiPacks, getCurrentPoint: fix, getLocationFix: fix,
      resolvePlace: pois.resolvePlace, searchPois: pois.searchPois,
      cities: () => (regions.POI_REGIONS ?? []).flatMap((r: any) => r.cities ?? []),
    });
  }
  return { geo, point, catalog };
}

// ---------------------------------------------------------------- AnswerEngine on node-llama-cpp (exp-06, unchanged sampler)
interface Generation {
  promptTokens: number; promptMs: number; predictedTokens: number; predictedMs: number; firstTextMs: number; timedOut: boolean; temperature: number;
  /** Hidden reasoning: always on the server backend (reasoning_content chunks + peak RSS); on the node backend only when a
   *  thought budget was active and thought segments appeared or a positive budget was set. firstReasoningMs: ms since generate. */
  hidden?: { startedAt: number; reasoningTokens: number; firstReasoningMs: number | null; visibleText: boolean; budgetExceeded: boolean; peakRssBytes: number | null };
}

async function makeEngine(modelPath: string, fileName: string, seed: number, temp: number | undefined, onGeneration: (g: Generation) => void) {
  const { getLlama, LlamaChatSession, LlamaCompletion, resolveChatWrapper } = await import("node-llama-cpp");
  const llama = await getLlama({ gpu: cli.gpu ? "auto" : false });
  const t0 = performance.now();
  const model = await llama.loadModel({ modelPath, gpuLayers: cli.gpu ? "auto" : 0, useMlock: false });
  const loadMs = performance.now() - t0;
  const hasTemplate = model.fileInfo.metadata?.tokenizer?.chat_template != null;
  // A template with a thinking switch (exp-07 debug).
  const thinkingTemplate = /enable_thinking/.test(String((model as any).fileInfo?.metadata?.tokenizer?.chat_template ?? ""));
  let abort: AbortController | null = null;
  const engine = {
    loadMs,
    async load() { return { fit: null, warning: null } as any; },
    async stop() { abort?.abort(); },
    getModelInfo: () => ({ filename: fileName }),
    hasEmbeddedChatTemplate: () => hasTemplate,
    async estimateFit() { return null; },
    setAnswerPrefix() { /* the app prefills its fixed prefix in llama.rn's KV; not emulated (fresh context per answer) */ },
    async generate(o: any): Promise<string> {
      const ctx = await model.createContext({ contextSize: Math.max(2048, o.nCtx ?? 4096), threads: cli.threads, seed });
      const seq = ctx.getSequence();
      abort = new AbortController();
      const timer = setTimeout(() => abort?.abort(), o.timeoutMs ?? cli.timeoutMs);
      const start = performance.now();
      let first: number | null = null, firstText: number | null = null, tokens = 0, promptTokens = 0;
      const temperature = temp ?? o.temperature ?? 0.7;
      const sampling = { temperature, topK: 40, topP: 0.95, minP: 0.05, seed,
                         maxTokens: (o.nPredict ?? 512) + (o.enableThinking === false ? 0 : o.thinkingBudget ?? 0),
                         signal: abort.signal, stopOnAbortSignal: true,
                         onToken: (t: readonly unknown[]) => {
                           if (first === null) { first = performance.now(); promptTokens = Math.max(0, seq.contextTokens.length - t.length); }
                           tokens += t.length;
                         } };
      let text = "";
      const hiddenSt = newHiddenState();
      try {
        if (hasTemplate && o.messages) {
          const msgs = o.messages as { role: string; content: string }[];
          const system = msgs.find((m) => m.role === "system")?.content ?? "";
          const user = [...msgs].reverse().find((m) => m.role === "user")!.content;
          const history = msgs.filter((m) => m.role !== "system").slice(0, -1).map((m) =>
            m.role === "user" ? { type: "user" as const, text: m.content } : { type: "model" as const, response: [m.content] });
          // enableThinking:false -> "discourage" only for a template that has a thinking switch (thinkingTemplate above).
          const wrapper = resolveChatWrapper(model, o.enableThinking === false && thinkingTemplate
            ? { customWrapperSettings: { qwen: { thoughts: "discourage" }, jinjaTemplate: { additionalRenderParameters: { enable_thinking: false } } } } as any : {});
          const session = new LlamaChatSession({ contextSequence: seq, systemPrompt: system, ...(wrapper ? { chatWrapper: wrapper } : {}) });
          if (history.length) session.setChatHistory([{ type: "system", text: system }, ...history] as any);
          // The thought budget is what actually stops thinking on 3.21.1 (render params alone do not; see server.ts nodeBudgets).
          text = await session.prompt(user, nodeChatOptions(o, sampling, hiddenSt, () => performance.now() - start,
            (c: string) => { if (firstText === null && c.trim()) firstText = performance.now(); o.onToken?.(c); }) as any);
        } else {
          const completion = new LlamaCompletion({ contextSequence: seq });
          text = await completion.generateCompletion(o.prompt ?? "", { ...sampling, customStopTriggers: o.stop ?? ["\nUser:", "\nQuestion:"],
            onTextChunk: (c: string) => { if (firstText === null && c.trim()) firstText = performance.now(); o.onToken?.(c); } } as any);
        }
      } catch (e) {
        if (!abort.signal.aborted) throw e;
      } finally {
        clearTimeout(timer);
        await ctx.dispose();
      }
      const end = performance.now();
      const promptMs = (first ?? end) - start;
      const h = hasTemplate && o.messages ? nodeHidden(o, hiddenSt) : null;
      const g: Generation = { promptTokens, promptMs, predictedTokens: tokens, predictedMs: end - (first ?? end), firstTextMs: (firstText ?? end) - start,
                              timedOut: abort.signal.aborted, temperature,
                              ...(h ? { hidden: { ...h, startedAt: start, visibleText: firstText !== null, peakRssBytes: null } } : {}) };
      onGeneration(g);
      o.onTimings?.({ promptTokens, promptMs, predictedTokens: tokens, predictedMs: g.predictedMs, cachedTokens: 0 });
      return text;
    },
  };
  return engine;
}

// ---------------------------------------------------------------- AnswerEngine on llama-server (--backend server)
const freePort = () => new Promise<number>((res, rej) => {
  const s = createServer();
  s.once("error", rej);
  s.listen(0, "127.0.0.1", () => {
    const p = (s.address() as any).port;
    s.close(() => res(p));
  });
});

async function makeServerEngine(modelPath: string, fileName: string, seed: number, temp: number | undefined, onGeneration: (g: Generation) => void) {
  const bin = resolve(cli.serverBin!.replace(/^~(?=\/)/, HOME));
  if (!existsSync(bin)) fail(`--server-bin ${bin} does not exist`);
  const v = spawnSync(bin, ["--version"], { encoding: "utf8" }); // prints on stderr
  const versionText = `${v.stdout ?? ""}${v.stderr ?? ""}`;
  let tag: string | null = null;
  try {
    tag = execFileSync("git", ["-C", join(dirname(bin), "../.."), "describe", "--tags", "--exact-match"], { encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] }).trim() || null;
  } catch { /* not a tagged checkout */ }
  const version = serverVersion(versionText, tag);
  const port = await freePort();
  const base = `http://127.0.0.1:${port}`;
  const args = ["-m", modelPath, "-t", String(cli.threads), "-tb", String(cli.threads), "-c", "4096", "-ngl", "0", "-np", "1", "--jinja",
                "--no-webui", "--cache-ram", "0", "--reasoning-format", "deepseek", "--host", "127.0.0.1", "--port", String(port)];
  const logPath = `${cli.out!.replace(/\.jsonl$/, "")}.server.log`;
  mkdirSync(dirname(logPath), { recursive: true });
  writeFileSync(logPath, `${bin} ${args.join(" ")}\n`);
  const t0 = performance.now();
  const proc = spawn(bin, args, { stdio: ["ignore", "pipe", "pipe"] });
  proc.stdout!.on("data", (d) => appendFileSync(logPath, d));
  proc.stderr!.on("data", (d) => appendFileSync(logPath, d));
  let exited = false;
  proc.on("exit", () => (exited = true));
  const kill = () => { if (!exited) try { proc.kill("SIGTERM"); } catch { /* gone */ } };
  process.on("exit", kill);
  for (const sig of ["SIGINT", "SIGTERM", "SIGHUP"] as const) process.once(sig, () => { kill(); process.exit(130); });
  for (;;) {
    if (exited) fail(`llama-server exited during load, see ${logPath}`);
    if (performance.now() - t0 > 600_000) { kill(); fail("llama-server not healthy after 600 s"); }
    try {
      if ((await fetch(`${base}/health`)).status === 200) break;
    } catch { /* not listening yet */ }
    await new Promise((r) => setTimeout(r, 100));
  }
  const loadMs = performance.now() - t0;
  const props: any = await (await fetch(`${base}/props`)).json().catch(() => ({}));
  const hasTemplate = typeof props?.chat_template === "string" && props.chat_template.length > 0;
  const rss = rssSampler(() => new Promise((res) => execFile("ps", ["-o", "rss=", "-p", String(proc.pid)], (e, out) => res(e ? null : parsePsRss(out)))));
  await rss.sample();
  const idleRssBytes = rss.runPeakBytes;
  let abort: AbortController | null = null;
  const engine = {
    loadMs,
    backend: "llama-server" as const,
    /** Stop the server (the child's pipes would otherwise keep Node alive). */
    async close() {
      kill();
      if (!exited) await new Promise((r) => proc.once("exit", r));
    },
    version,
    idleRssBytes,
    get peakRssBytes() { return rss.runPeakBytes; },
    async load() { return { fit: null, warning: null } as any; },
    async stop() { abort?.abort(); },
    getModelInfo: () => ({ filename: fileName }),
    hasEmbeddedChatTemplate: () => hasTemplate,
    async estimateFit() { return null; },
    setAnswerPrefix() { /* not emulated (cache_prompt false = fresh prefill per answer, as the node path) */ },
    async generate(o: any): Promise<string> {
      const { path, body } = requestFor(hasTemplate ? o : { ...o, messages: undefined }, temp, seed);
      const temperature = body.temperature as number;
      abort = new AbortController();
      const timer = setTimeout(() => abort?.abort(), o.timeoutMs ?? cli.timeoutMs);
      const st = newStreamState();
      const start = performance.now();
      rss.start();
      try {
        const res = await fetch(base + path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), signal: abort.signal });
        // A template/server error fails the item loudly (no silent fallback).
        if (!res.ok || !res.body) throw new Error(`llama-server ${path} HTTP ${res.status}: ${(await res.text().catch(() => "")).slice(0, 500)}`);
        const dec = new TextDecoder();
        let buf = "";
        for await (const chunk of res.body as any as AsyncIterable<Uint8Array>) {
          buf += dec.decode(chunk, { stream: true });
          const { datas, rest } = sseData(buf);
          buf = rest;
          for (const d of datas) applyData(st, d, performance.now() - start, (c) => o.onToken?.(c));
          if (st.done) break;
        }
        if (buf.trim()) for (const d of sseData(buf + "\n").datas) applyData(st, d, performance.now() - start, (c) => o.onToken?.(c));
      } catch (e) {
        if (!abort.signal.aborted) throw e;
      } finally {
        clearTimeout(timer);
      }
      const peakRssBytes = await rss.stop();
      const end = performance.now() - start;
      const t = st.timings;
      const g: Generation = {
        promptTokens: t?.promptTokens ?? 0,
        promptMs: t?.promptMs ?? (st.firstReasoningMs ?? st.firstTextMs ?? end),
        predictedTokens: t?.predictedTokens ?? st.reasoningTokens,
        predictedMs: t?.predictedMs ?? end - (st.firstReasoningMs ?? st.firstTextMs ?? end),
        firstTextMs: st.firstTextMs ?? end,
        timedOut: abort.signal.aborted,
        temperature,
        hidden: { startedAt: start, reasoningTokens: st.reasoningTokens, firstReasoningMs: st.firstReasoningMs, visibleText: st.firstTextMs !== null,
                  budgetExceeded: budgetExceeded(st.reasoningTokens, o.thinkingBudget, o.enableThinking), peakRssBytes },
      };
      onGeneration(g);
      o.onTimings?.({ promptTokens: g.promptTokens, promptMs: g.promptMs, predictedTokens: g.predictedTokens, predictedMs: g.predictedMs, cachedTokens: 0 });
      return st.content;
    },
  };
  return engine;
}

function packageVersion(dir: string, name: string) {
  try {
    return JSON.parse(readFileSync(join(dir, "node_modules", name, "package.json"), "utf8")).version as string;
  } catch {
    return "unknown";
  }
}

// ---------------------------------------------------------------- main
async function main() {
  const spec = MODELS[config.modelId];
  if (!spec) fail(`unknown modelId ${config.modelId} (known: ${Object.keys(MODELS).join(", ")})`);
  const modelPath = join(SHARED_MODELS, spec.file);
  for (const [p, h] of [[modelPath, spec.sha256], [join(SHARED_MODELS, EMBED_FILE), EMBED_SHA256]] as const) {
    const got = await sha256File(p);
    if (got !== h) fail(`sha256 mismatch ${p}: ${got}`);
  }
  const packFiles = await resolveKit();
  const t0 = performance.now();
  const env = await setupAppRetrieval(packFiles);
  const setupMs = performance.now() - t0;
  const A: any = await import(join(ROOT, "src/routing/answer.ts"));
  const pure: any = await import(join(ROOT, "src/rag/pure.ts"));
  const Rt: any = await import(join(ROOT, "src/rag/retrieve.ts"));
  const PL: any = await import(join(ROOT, "src/rag/ptLexicon.ts"));
  const PLA: any = await import(join(ROOT, "src/rag/ptLexiconAsset.ts"));
  const LE: any = await import(join(ROOT, "src/inference/LlamaEngine.ts"));
  const PERS: any = await import(join(ROOT, "src/constants/personalities.ts"));
  // The answer persona, as the chat passes it (ChatScreen: the saved personality's systemPrompt + styleReminder).
  // settings.personalityId: one of the tree's own PERSONALITIES; settings.personaSystemPrompt (+ personaStyleReminder):
  // a literal override (a persona under test). Default: the app's DEFAULT_PERSONALITY_ID ("succinct"). Neither key
  // reaches the engine's answer settings.
  const { personalityId, personaSystemPrompt, personaStyleReminder, ...answerSettings } = config.settings as Record<string, any>;
  if (personalityId !== undefined && personaSystemPrompt !== undefined) fail("settings: personalityId and personaSystemPrompt are exclusive");
  let persona: { id: string; systemPrompt: string; styleReminder?: string };
  if (personaSystemPrompt !== undefined) {
    persona = { id: "literal", systemPrompt: String(personaSystemPrompt), ...(personaStyleReminder !== undefined ? { styleReminder: String(personaStyleReminder) } : {}) };
  } else {
    const id = personalityId ?? PERS.DEFAULT_PERSONALITY_ID ?? "succinct";
    if (!(PERS.PERSONALITIES ?? []).some((p: any) => p.id === id)) fail(`settings.personalityId "${id}" is not one of this tree's personalities`);
    const p = PERS.getPersonality(id);
    persona = { id, systemPrompt: p.systemPrompt, ...(p.styleReminder !== undefined ? { styleReminder: p.styleReminder } : {}) };
  }
  const personaSha = createHash("sha256").update(JSON.stringify([persona.systemPrompt, persona.styleReminder ?? null])).digest("hex");
  const entry = env.catalog.find((m: any) => m.id === config.modelId);
  if (!entry) fail(`model ${config.modelId} not in this tree's catalog`);

  // Per-request recorders, reset before each answer.
  let started = 0;
  let events: TraceEvent[] = [];
  let raw: SourceRef[] = [];
  let gens: Generation[] = [];
  const at = () => round1(performance.now() - started);

  const server = cli.backend === "server";
  const engine: Awaited<ReturnType<typeof makeEngine>> & Partial<Awaited<ReturnType<typeof makeServerEngine>>> =
    await (server ? makeServerEngine : makeEngine)(modelPath, entry.filename, R0.seed, R0.temperature, (g) => {
    gens.push(g);
    events.push({ tMs: at(), type: "other", kind: "generation", origin: "adapter", promptTokens: g.promptTokens, outputTokens: g.predictedTokens,
                  prefillMs: round1(g.promptMs), decodeMs: round1(g.predictedMs), temperature: g.temperature, timedOut: g.timedOut,
                  ...(g.hidden ? { reasoningTokens: g.hidden.reasoningTokens, firstTextMs: round1(g.firstTextMs),
                                   firstReasoningMs: g.hidden.firstReasoningMs === null ? null : round1(g.hidden.firstReasoningMs),
                                   thinkingBudgetExceeded: g.hidden.budgetExceeded } : {}) });
  });
  const llm = { id: entry.id, label: entry.label, filename: entry.filename, sizeBytes: entry.sizeBytes ?? 0,
                roles: entry.capabilities?.roles ?? ["fast"], isDefault: true, answerTier: entry.answerTier };
  const records: any[] = [];
  const answerer = A.createAnswerer({
    engine,
    // The engine's only retrieval dependency, wrapped: what it returns here is retrieval.raw (before any gate).
    retrieve: async (q: string, k: number) => {
      const t = performance.now();
      try {
        const chunks: ChunkLike[] = await Rt.retrieve(q, k);
        raw.push(...chunks.map(sourceRef));
        events.push({ tMs: at(), type: "retrieve", origin: "adapter", query: q, k, n: chunks.length, ms: round1(performance.now() - t),
                      sources: chunks.map(sourceRef) });
        return chunks;
      } catch (e: any) {
        events.push({ tMs: at(), type: "retrieve", origin: "adapter", query: q, k, n: 0, ms: round1(performance.now() - t), error: String(e?.message ?? e) });
        throw e;
      }
    },
    knowledgeReady: async () => {},
    englishNames: (q: string) => PL.englishNamesIn(q, PLA.ptLexicon()),
    getSettings: async () => ({ quickFirst: true, alwaysComplete: false, largeModelConfirmedIds: [], loadCrashedIds: [], ...answerSettings }),
    listInstalledLlms: async () => [llm],
    getActiveModelId: async () => llm.id,
    runMultipass: async () => { throw new Error("multipass is not wired in the desktop-node adapter (alwaysComplete=false)"); },
    assemblePrompt: pure.assemblePrompt,
    assembleChatMessages: pure.assembleChatMessages,
    answerPrefix: pure.answerPromptPrefix,
    now: () => performance.now(),
    contextSize: LE.defaultContextSize,
    deviceRamBytes: () => Number(process.env.BOAR_EVAL_RAM_BYTES),
    getGeoProviders: () => env.geo,
    getModelSpeeds: async () => new Map(),
    recordExecution: async (r: any) => { records.push(r); },
    memoryBytes: () => process.memoryUsage().rss,
  });
  const ctx = { systemPrompt: persona.systemPrompt, styleReminder: persona.styleReminder, maxTokens: 512 };

  const adapterSha = createHash("sha256").update(readFileSync(fileURLToPath(import.meta.url))).update(readFileSync(join(HERE, "trace.ts")))
    .update(existsSync(join(HERE, "server.ts")) ? readFileSync(join(HERE, "server.ts")) : "").digest("hex").slice(0, 12);
  const versions: Record<string, string> = {
    "node-llama-cpp": packageVersion(HERE, "node-llama-cpp"),
    ...(server ? { "llama-server": engine.version! } : {}),
    node: process.version,
    engine: treeCommit,
    adapter: `desktop-node@${adapterSha}`,
    protocol: PROTOCOL_VERSION,
    "model.sha256": spec.sha256,
    "embedding.sha256": EMBED_SHA256,
    corpus: cli.corpus,
    persona: persona.id,
    "persona.sha256": personaSha,
    ...(patchSha ? { "engine.patch.sha256": patchSha } : {}),
    ...(cli.places.length ? { places: cli.places.map((p) => p.split("/").pop()).join(",") } : {}),
  };
  const host = `${os.cpus()[0]?.model} cpu x${cli.threads} (${os.platform()} ${os.release()}, ${cli.gpu ? "gpu" : "cpu"} generation${server ? ", llama-server" : ""})`;

  mkdirSync(dirname(cli.out!), { recursive: true });
  writeFileSync(cli.out!, "");
  const runStart = performance.now();
  let errors = 0;
  for (const req of requests) {
    const q = req.item;
    env.point.current = q.context?.lat !== undefined && q.context?.lon !== undefined ? { lat: q.context.lat, lon: q.context.lon, accuracyM: 20 } : null;
    events = [];
    raw = [];
    gens = [];
    records.length = 0;
    let cited: number[] | undefined;
    let err: { code: string; message: string } | null = null;
    let res: any;
    started = performance.now();
    try {
      res = await answerer.answer({ query: q.question }, (e: any) => {
        events.push(mapEvent(e, at(), cli.eventSourceText));
        if (e.type === "done") {
          if (Array.isArray(e.cited)) cited = e.cited;
          if (e.error) err = { code: String(e.error.code ?? "unknown"), message: String(e.error.message ?? "") };
        }
      }, ctx).done;
    } catch (e: any) {
      err = { code: "exception", message: String(e?.stack ?? e?.message ?? e) };
    }
    const total = performance.now() - started;
    const gen = gens.at(-1);
    // Passage level, as returned (no dedupe): several passages of one article share title + section.
    const kept: SourceRef[] = (res?.sources ?? []).map(sourceRef);
    const reasonCodes: string[] = res?.receipt?.reasonCodes ?? [];
    const warnings = warningCodes(events);
    if (gens.some((g) => g.timedOut)) warnings.push("adapter:generation-timeout");
    const trace = {
      protocol: PROTOCOL_VERSION,
      runId: req.runId,
      itemId: q.id,
      question: q.question,
      engine: { commit: treeCommit, arm: treeArm, dirty: !!patchSha },
      runtime: {
        adapter: "desktop-node",
        ...(server ? { backend: "llama-server" } : {}),
        host,
        model: config.modelId,
        sampler: { seed: req.seed, ...(gen ? { temperature: gen.temperature } : req.temperature !== undefined ? { temperature: req.temperature } : {}) },
        versions,
        loadAvg1m: +os.loadavg()[0].toFixed(2),
      },
      config,
      route: { task: taskOf(reasonCodes), tier: res?.tier ?? null, outcome: res?.outcome ?? null, reasonCodes,
               ...(server || gens.some((g) => g.hidden) ? { thinkingBudgetExceeded: gens.some((g) => g.hidden?.budgetExceeded) } : {}) },
      retrieval: { raw, kept, dropped: droppedOf(raw, kept) },
      answer: {
        text: res?.text ?? "",
        cited: citedTitles(cited ?? res?.cited, kept),
        shown: shownTitles(events),
        declined: events.some((e) => e.type === "warning" && !!e.declined),
        weakSources: events.some((e) => e.type === "warning" && e.code === "weak_sources"),
        warnings,
      },
      timing: {
        ttftMs: res?.receipt?.ttftMs ?? null,
        totalMs: round1(total),
        retrievalMs: res?.receipt?.retrievalMs ?? null,
        prefillMs: gen ? round1(gen.promptMs) : null,
        decodeTokPerSec: gen && gen.predictedMs > 0 ? +((gen.predictedTokens - 1) / (gen.predictedMs / 1000)).toFixed(2) : null,
        promptTokens: gen?.promptTokens ?? null,
        outputTokens: gens.reduce((s, g) => s + g.predictedTokens, 0),
        ...(server || gens.some((g) => g.hidden) ? hiddenTiming(gens, started) : {}),
      },
      resources: server ? { peakRssMb: peakMb(gens), thermal: null, sustainedRatio: null } : null,
      events: capTokenEvents(events, cli.tokenEventsMax),
      error: err,
      createdAt: new Date().toISOString(),
    };
    const parsed = EvalTrace.safeParse(trace);
    if (!parsed.success) fail(`${q.id}: trace does not parse: ${parsed.error.issues.map((x) => `${x.path.join(".")}: ${x.message}`).join("; ")}`);
    appendFileSync(cli.out!, JSON.stringify(parsed.data) + "\n");
    if (err) errors++;
    const t = parsed.data;
    console.log(`${q.id} ${t.route.tier} ${t.route.outcome} ttft=${t.timing.ttftMs === null ? "-" : Math.round(t.timing.ttftMs)} raw=${t.retrieval.raw.length} kept=${t.retrieval.kept.length} dropped=${t.retrieval.dropped.length}${t.answer.declined ? " DECLINED" : ""}${err ? ` ERROR ${err.code}` : ""}`);
  }
  console.log(JSON.stringify({ done: requests.length, errors, setupMs: Math.round(setupMs), modelLoadMs: Math.round(engine.loadMs), runMs: Math.round(performance.now() - runStart), out: cli.out,
                               ...(server ? { backend: "llama-server", llamaServer: engine.version, idleRssMb: mb(engine.idleRssBytes ?? null), peakRssMb: mb(engine.peakRssBytes ?? null) } : {}) }));
  await engine.close?.();
}

const mb = (b: number | null) => (b === null ? null : round1(b / 1024 ** 2));
const peakMb = (gens: Generation[]) => mb(gens.reduce<number | null>((m, g) => (g.hidden?.peakRssBytes == null ? m : Math.max(m ?? 0, g.hidden.peakRssBytes)), null));

/**
 * Hidden-reasoning timing (protocol optional fields; server backend, or node with an active thought budget): firstVisibleMs = first non-blank visible text since answer() of the
 * generation that produced the answer text; reasoningMs = its hidden thinking before that text (firstTextMs -
 * firstReasoningMs, 0 without reasoning); reasoningTokens summed over generations.
 */
function hiddenTiming(gens: Generation[], answerStart: number) {
  const g = [...gens].reverse().find((x) => x.hidden?.visibleText) ?? null;
  return {
    firstVisibleMs: g ? round1(g.hidden!.startedAt - answerStart + g.firstTextMs) : null,
    reasoningMs: g ? round1(g.hidden!.firstReasoningMs === null ? 0 : g.firstTextMs - g.hidden!.firstReasoningMs) : null,
    reasoningTokens: gens.reduce((s, x) => s + (x.hidden?.reasoningTokens ?? 0), 0),
  };
}

main().catch((e) => fail(String(e?.stack ?? e)));
