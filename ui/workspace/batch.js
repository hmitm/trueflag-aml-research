"use strict";

// Data-only interchange. Validate a whole batch before replacing the active one.
const Batch = (() => {
  const fields = [
    "kycRiskScore", "income", "tenureMonths", "creditScore", "state", "nbrPurchases90d",
    "avgTxnSize90d", "totalSpend90d", "nbrDistinctMerch90d", "nbrMerchCredits90d",
    "nbrMerchCreditsRndDollarAmt90d", "totalMerchCred90d", "nbrMerchCreditsWoOffsettingPurch",
    "nbrPayments90d", "totalPaymentAmt90d", "overpaymentAmt90d", "overpaymentInd90d",
    "nbrCustReqRefunds90d", "totalRefundsToCust90d", "nbrPaymentsCashLike90d",
    "maxRevolveLine", "indOwnsHome", "nbrInquiries1y", "nbrCollections3y",
    "nbrWebLogins90d", "nbrPointRed90d", "PEP"
  ];
  const flags = new Set(["indOwnsHome", "overpaymentInd90d", "PEP"]);
  const isId = value => typeof value === "string" && /^[A-Z][A-Z0-9_-]{0,39}$/.test(value);
  const isScore = value => Number.isFinite(value) && value >= 0 && value <= 1;
  function requireValue(ok, message) {
    if (!ok) throw new Error(message);
  }

  function shape(obj, keys, label) {
    requireValue(obj && typeof obj === "object" && !Array.isArray(obj) &&
      Object.keys(obj).length === keys.length && keys.every(k => Object.hasOwn(obj, k)),
      "Missing or unexpected fields in " + label + ".");
  }

  function parse(text) {
    // JSON.parse alone silently keeps the last duplicate key. Check keys first.
    const stack = [];
    let obj;
    try {
      obj = JSON.parse(text);
    } catch {
      throw new Error("Choose a valid UTF-8 JSON batch.");
    }
    const separator = /\s*:/y;
    for (const token of text.matchAll(/"(?:[^"\\]|\\.)*"|[{}]/g)) {
      const item = token[0];
      separator.lastIndex = token.index + item.length;
      if (item === "{") {
        stack.push(new Set());
      } else if (item === "}") {
        stack.pop();
      } else if (separator.test(text)) {
        const key = JSON.parse(item);
        requireValue(!stack.at(-1).has(key), "Duplicate JSON key.");
        stack.at(-1).add(key);
      }
    }
    return obj;
  }

  function validFeature(key, value) {
    if (key === "state") return typeof value === "string" && /^[A-Z]{2}$/.test(value);
    if (key === "income" && value === null) return true;
    if (!Number.isFinite(value) || value < 0 || value > Number.MAX_SAFE_INTEGER) return false;
    if (key === "kycRiskScore") return Number.isInteger(value) && value <= 6;
    if (flags.has(key)) return value === 0 || value === 1;
    if (key.startsWith("nbr") || key === "tenureMonths") return Number.isSafeInteger(value);
    return true;
  }

  function validate(b) {
    shape(b, ["schema", "batchId", "modelId", "fields", "encoded", "baseScore", "cases"], "batch");
    requireValue(b.schema === "trueflag-batch-v1" && isId(b.batchId) && isId(b.modelId),
      "Unsupported schema, batch ID or model ID.");
    requireValue(Array.isArray(b.fields) && b.fields.length === fields.length &&
      fields.every((k, i) => k === b.fields[i]), "Expected the 27 original fields in contract order.");
    const names = b.encoded;
    requireValue(Array.isArray(names) && names.length === 41 && new Set(names).size === 41 &&
      names.slice(0, 9).every(k => typeof k === "string" && /^state_[A-Z]{2}$/.test(k)) &&
      names.slice(9, 16).every((k, i) => k === "kycRiskScore_" + i) &&
      fields.filter(k => k !== "state" && k !== "kycRiskScore").every((k, i) => names[16+i] === k),
      "Incompatible 41-to-27 feature map.");
    requireValue(b.baseScore === null || isScore(b.baseScore), "Invalid reference score.");
    requireValue(Array.isArray(b.cases) && b.cases.length > 0 && b.cases.length <= 5000,
      "Supply between 1 and 5,000 cases.");
    const ids = new Set();
    for (const [index, row] of b.cases.entries()) {
      const label = "case " + (index + 1);
      shape(row, ["id", "values", "note", "prediction", "explanation", "digest"], label);
      requireValue(isId(row.id) && !ids.has(row.id), "Invalid or repeated ID in " + label + ".");
      ids.add(row.id);
      shape(row.values, fields, label);
      for (const key of fields) {
        requireValue(validFeature(key, row.values[key]), "Invalid " + key + " in " + label + ".");
      }
      requireValue(names.includes("state_" + row.values.state), "State outside the encoded map.");
      requireValue(row.note === null || (typeof row.note === "string" && row.note.length <= 2000),
        "Expected a short note or null in " + label + ".");
      const p = row.prediction, x = row.explanation;
      if (p !== null) {
        shape(p, ["caseId", "modelId", "score"], label + " prediction");
        requireValue(p.caseId === row.id && p.modelId === b.modelId && isScore(p.score),
          "Invalid or misaligned prediction in " + label + ".");
      }
      if (x !== null) {
        shape(x, ["caseId", "modelId", "score", "contributions"], label + " explanation");
        requireValue(p && x.caseId === row.id && x.modelId === b.modelId && x.score === p.score &&
          isScore(b.baseScore), "Misaligned explanation in " + label + ".");
        const v = x.contributions;
        requireValue(Array.isArray(v) && v.length === fields.length && v.every(Number.isFinite),
          "Expected 27 finite grouped contributions in " + label + ".");
        requireValue(Math.abs(b.baseScore + v.reduce((a, z) => a + z, 0) - p.score) <= 1e-8,
          "SHAP reconstruction failed in " + label + ".");
      }
      requireValue(typeof row.digest === "string" && /^[a-f0-9]{64}$/.test(row.digest),
        "Missing or malformed digest in " + label + ".");
    }
    return b;
  }

  function hex(buffer) {
    return Array.from(new Uint8Array(buffer), n => n.toString(16).padStart(2, "0")).join("");
  }

  // Preserve exact binary64 values across Python and JavaScript.
  function token(value) {
    if (value === null) return "~";
    if (typeof value === "string") return value;
    const view = new DataView(new ArrayBuffer(8));
    view.setFloat64(0, value, false);
    return hex(view.buffer);
  }

  async function digest(b, row) {
    const values = [b.schema, b.batchId, b.modelId, row.id, ...b.fields, ...b.encoded,
      b.baseScore, ...b.fields.map(k => row.values[k]), row.prediction?.score ?? null,
      ...(row.explanation?.contributions ?? [null])];
    const bytes = new TextEncoder().encode(values.map(token).join("|"));
    const sum = await globalThis.crypto.subtle.digest("SHA-256", bytes);
    return hex(sum);
  }

  async function verify(b) {
    validate(b);
    requireValue(globalThis.crypto?.subtle, "Local validation needs a browser with Web Crypto support.");
    for (let i = 0; i < b.cases.length; i += 64) {
      await Promise.all(b.cases.slice(i, i+64).map(async row => {
        requireValue(await digest(b, row) === row.digest, "A case digest differs from its inputs or results.");
      }));
    }
    return b;
  }
  return {parse, validate, verify, digest};
})();
if (typeof module !== "undefined") module.exports = Batch;

