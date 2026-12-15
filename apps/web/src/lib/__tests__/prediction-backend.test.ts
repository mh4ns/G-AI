import test from "node:test";
import assert from "node:assert/strict";
import {
  createBackendJob,
  deleteBackendJob,
  extractAuthHeaders,
  getBackendJob,
  publicJobPayload,
  updateBackendJob,
  uploadBackendMilestoneImage,
} from "../prediction-backend";

const CACHE_KEY = "a".repeat(64);
const TINY_PNG_DATA_URL =
  "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==";

test("extractAuthHeaders forwards only cookie and authorization", () => {
  const headers = new Headers({
    cookie: "g_ai_session=jwt123",
    authorization: "Bearer abc",
    "x-forwarded-for": "1.2.3.4",
  });
  assert.deepEqual(extractAuthHeaders(headers), {
    cookie: "g_ai_session=jwt123",
    authorization: "Bearer abc",
  });
});

test("createBackendJob propagates 401 and 429 with Retry-After", async () => {
  const unauthFetch = (async () =>
    new Response(JSON.stringify({ detail: "Not authenticated" }), { status: 401 })) as unknown as typeof fetch;
  const r401 = await createBackendJob({}, { cacheKey: CACHE_KEY }, unauthFetch);
  assert.equal(r401.ok, false);
  if (!r401.ok) assert.equal(r401.status, 401);

  const limitedFetch = (async () =>
    new Response(JSON.stringify({ detail: "Too many" }), {
      status: 429,
      headers: { "Retry-After": "120" },
    })) as unknown as typeof fetch;
  const r429 = await createBackendJob({ cookie: "g_ai_session=x" }, { cacheKey: CACHE_KEY }, limitedFetch);
  assert.equal(r429.ok, false);
  if (!r429.ok) {
    assert.equal(r429.status, 429);
    assert.equal(r429.retryAfter, "120");
  }
});

test("getBackendJob, uploadBackendMilestoneImage, deleteBackendJob, and publicJobPayload", async () => {
  let lastUrl = "";
  let lastMethod = "";
  const mockFetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
    lastUrl = String(input);
    lastMethod = init?.method ?? "GET";
    if (lastMethod === "GET") {
      return new Response(
        JSON.stringify({
          jobId: "job_123",
          cacheKey: CACHE_KEY,
          status: "done",
          progress: { current: 3, total: 3, percent: 100, stageMessage: "Done" },
          detectedGender: "female",
          genderMismatchWarning: null,
          completedDays: [7, 14, 28],
          completedMilestones: { "7": `/api/v1/prediction/images/${CACHE_KEY}/7` },
          error: null,
          cached: false,
          updatedAt: 1700000000000,
        }),
        { status: 200 }
      );
    }
    return new Response(null, { status: 204 });
  }) as unknown as typeof fetch;

  const got = await getBackendJob({ cookie: "g_ai_session=ok" }, "job_123", mockFetch);
  assert.equal(got.ok, true);
  if (got.ok) {
    const pub = publicJobPayload(got.data);
    assert.equal(pub.jobId, "job_123");
    assert.equal("cacheKey" in pub, false);
  }

  const badUpload = await uploadBackendMilestoneImage({}, CACHE_KEY, 7, "data:image/svg+xml;base64,PHN2Zz4=", mockFetch);
  assert.equal(badUpload.ok, false);

  const okUpload = await uploadBackendMilestoneImage(
    { cookie: "g_ai_session=ok" },
    CACHE_KEY,
    7,
    TINY_PNG_DATA_URL,
    mockFetch
  );
  assert.equal(okUpload.ok, true);
  assert.equal(lastMethod, "PUT");
  assert.match(lastUrl, /\/api\/v1\/prediction\/images\/a{64}\/7$/);

  const del = await deleteBackendJob({ cookie: "g_ai_session=ok" }, "job_123", mockFetch);
  assert.equal(del.ok, true);
  assert.equal(lastMethod, "DELETE");
});

test("prediction-backend helpers return status 502 on network or timeout errors", async () => {
  const failingFetch = (async () => {
    throw new TypeError("ECONNREFUSED");
  }) as unknown as typeof fetch;

  const timedOutFetch = (async () => {
    const err = new Error("aborted");
    err.name = "TimeoutError";
    throw err;
  }) as unknown as typeof fetch;

  const rCreate = await createBackendJob({}, { cacheKey: CACHE_KEY }, failingFetch);
  assert.deepEqual(rCreate, { ok: false, status: 502, detail: "Prediction backend unavailable" });

  const rGet = await getBackendJob({}, "job_123", timedOutFetch);
  assert.deepEqual(rGet, { ok: false, status: 502, detail: "Prediction backend request timed out" });

  const rPatch = await updateBackendJob({}, "job_123", { status: "running" }, failingFetch);
  assert.equal(rPatch.ok, false);
  if (!rPatch.ok) assert.equal(rPatch.status, 502);

  const rDelete = await deleteBackendJob({}, "job_123", failingFetch);
  assert.equal(rDelete.ok, false);
  if (!rDelete.ok) assert.equal(rDelete.status, 502);

  const rUpload = await uploadBackendMilestoneImage({}, CACHE_KEY, 7, TINY_PNG_DATA_URL, failingFetch);
  assert.equal(rUpload.ok, false);
  if (!rUpload.ok) assert.equal(rUpload.status, 502);
});
