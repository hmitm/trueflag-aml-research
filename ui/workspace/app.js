"use strict";

const FIELD_LABELS = {
  "kycRiskScore": "KYC score",
  "income": "Annual income",
  "maxRevolveLine": "Maximum revolving credit line",
  "nbrPurchases90d": "Purchases · 90 days",
  "totalSpend90d": "Total spending · 90 days",
  "nbrPayments90d": "Payments · 90 days",
  "totalPaymentAmt90d": "Total payments · 90 days",
  "overpaymentInd90d": "Overpayment recorded · 90 days",
  "overpaymentAmt90d": "Overpayment amount · 90 days",
  "nbrPaymentsCashLike90d": "Cash-like payments · 90 days",
  "nbrMerchCreditsWoOffsettingPurch": "Merchant credits without an offsetting purchase · 90 days",
  "nbrCustReqRefunds90d": "Customer refund requests · 90 days",
  "totalRefundsToCust90d": "Customer refunds · 90 days"
};
const FIELD_HELP = {
  "ALERT": "Alert indicator: 1 = an alert is present; 0 = no alert.",
  "kycRiskScore": "Know Your Customer (KYC) account relationship score supplied for this alert. TrueFlag groups 0–2 as Standard priority and 3–6 as High priority.",
  "income": "Annual income.",
  "tenureMonths": "Account tenure in months.",
  "creditScore": "Credit score in the supplied input.",
  "state": "Two-letter state code used for billing.",
  "nbrPurchases90d": "Number of purchases in the last 90 days.",
  "avgTxnSize90d": "Average transaction size in the last 90 days.",
  "totalSpend90d": "Total spend in the last 90 days.",
  "csrNotes": "Optional service note supplied with the batch.",
  "nbrDistinctMerch90d": "Number of distinct merchants purchased at in the last 90 days.",
  "nbrMerchCredits90d": "Number of credits from merchants in the last 90 days.",
  "nbrMerchCreditsRndDollarAmt90d": "Number of credits from merchants in round dollar amounts in the last 90 days.",
  "totalMerchCred90d": "Total merchant credit amount in the last 90 days.",
  "nbrMerchCreditsWoOffsettingPurch": "Number of merchant credits without an offsetting purchase in the last 90 days.",
  "nbrPayments90d": "Number of payments in the last 90 days.",
  "totalPaymentAmt90d": "Total payment amount in the last 90 days.",
  "overpaymentAmt90d": "Total amount overpaid in the last 90 days.",
  "overpaymentInd90d": "Whether the account was overpaid in the last 90 days: 1 = yes; 0 = no.",
  "nbrCustReqRefunds90d": "Number of refund requests made by the customer in the last 90 days.",
  "indCustReqRefund90d": "Whether the customer requested a refund in the last 90 days: 1 = yes; 0 = no.",
  "totalRefundsToCust90d": "Total refund amount in the last 90 days.",
  "nbrPaymentsCashLike90d": "Number of cash-like payments, such as money orders, in the last 90 days.",
  "maxRevolveLine": "Maximum revolving line of credit.",
  "indOwnsHome": "Home ownership indicator: 1 = owns a home; 0 = does not own a home.",
  "nbrInquiries1y": "Number of credit inquiries in the past year.",
  "nbrCollections3y": "Number of debt collections in the past three years.",
  "nbrWebLogins90d": "Number of logins to the bank website in the last 90 days.",
  "nbrPointRed90d": "Number of loyalty point redemptions in the last 90 days.",
  "PEP": "Politically Exposed Person indicator: 1 = flagged as PEP; 0 = not flagged."
};
const MODES = {
  efficiency: {
    name: 'Efficiency',
    index: 0,
    threshold: 0.19088491043724937,
    description: 'Uses the higher threshold. KYC alone cannot retain a case.'
  },
  balanced: {
    name: 'Balanced',
    index: 1,
    threshold: 0.16040515630453706,
    description: 'Uses the lower threshold. KYC alone cannot retain a case.'
  },
  coverage: {
    name: 'Coverage',
    index: 2,
    threshold: 0.16040515630453706,
    description: 'Balanced threshold plus retention of all valid KYC 3–6 cases.'
  }
};
const $ = id => document.getElementById(id);
const escapeHTML = x => String(x ?? '').replace(/[&<>"']/g, c => ({
  '&': '&amp;',
  '<': '&lt;',
  '>': '&gt;',
  '"': '&quot;',
  "'": '&#39;'
})[c]);
const money = x => typeof x === 'number' && Number.isFinite(x) ? new Intl.NumberFormat('en-US', {
  style: 'currency',
  currency: 'USD',
  minimumFractionDigits: 2,
  maximumFractionDigits: 2
}).format(x) : 'Not available';
const now = () => new Date().toISOString();
const formatInt = n => n.toLocaleString("en-US");
let queuePage = 0;
const PAGE_SIZE = 25;
function resultsForMode(mode) {
  return MODE_RESULTS[mode] ??= Object.fromEntries(CASES.map(c => [c.id, resultFor(c, mode)]));
}
const timestamp = t => new Date(t).toLocaleString('en-US', {
  month: 'short',
  day: 'numeric',
  hour: '2-digit',
  minute: '2-digit'
});
let role = 'analyst',
  selected = null,
  tab = 'notes',
  view = 'workspace',
  pendingMode = 'balanced',
  filter = 'attention',
  query = '',
  queueSort = 'priority',
  toastTimer;
let storageOK = true,
  loadWarning = '',
  state,
  guideSelections = {};
function resultFor(c, mode) {
  const t = MODES[mode].threshold;
  if (c.scoreStatus !== 'available' || !Number.isFinite(c.score) || c.score < 0 || c.score > 1) return {
    decision: null,
    status: 'not_processed',
    code: 'INVALID_OR_MISSING_SCORE',
    reason: 'No usable saved model score is available. Manual review is required. There is no routing decision.',
    score: null,
    threshold: t,
    policyOverride: false
  };
  if (!Number.isInteger(c.kyc) || c.kyc < 0 || c.kyc > 6) return {
    decision: null,
    status: 'not_processed',
    code: 'UNSUPPORTED_KYC',
    reason: 'The KYC value is missing or outside the supported 0–6 range. Manual review is required. There is no routing decision.',
    score: c.score,
    threshold: t,
    policyOverride: false
  };
  const guard = mode === 'coverage' && c.kyc >= 3,
    above = c.score >= t,
    decision = above || guard ? 'retain' : 'dismiss';
  const reason = guard && !above ? 'Coverage retains KYC 3–6 even below the Balanced threshold.' : `Saved score ${c.score} is ${above ? 'at or above' : 'below'} the ${t} threshold.`;
  return {
    decision,
    status: 'processed',
    code: null,
    reason,
    score: c.score,
    threshold: t,
    policyOverride: guard && !above,
    scoreBasedRetention: above,
    coverageProtection: guard,
    scoreSource: batch.modelId
  };
}
function freshState() {
  const at = now();
  return {
    schema: SCHEMA,
    batchId: batch.batchId,
    runs: [{
      id: 'RUN-001',
      mode: 'balanced',
      modelVersion: batch.modelId,
      configVersion: 'ROUTE-V1-balanced',
      at,
      actor: 'System',
      operation: 'initial',
      results: resultsForMode('balanced')
    }],
    reviews: {},
    drafts: {},
    events: [{
      at,
      actor: 'System',
      kind: 'initial',
      caseId: null,
      runId: 'RUN-001',
      message: 'Workspace opened with the Balanced policy.'
    }]
  };
}
function validState(s) {
  if (!s || Array.isArray(s.reviews) || Array.isArray(s.drafts) || s.schema !== SCHEMA || s.batchId !== batch.batchId || !Array.isArray(s.runs) || !s.runs.length || !s.reviews || typeof s.reviews !== 'object' || !s.drafts || typeof s.drafts !== 'object' || !Array.isArray(s.events)) return false;
  const ids = new Set();
  for (const r of s.runs) {
    if (!r || typeof r.mode !== 'string' || !Object.hasOwn(MODES, r.mode) || r.id !== 'RUN-' + String(ids.size + 1).padStart(3, '0') || ids.has(r.id) || typeof r.at !== 'string' || !Number.isFinite(Date.parse(r.at)) || r.modelVersion !== batch.modelId || r.configVersion !== 'ROUTE-V1-' + r.mode) return false;
    ids.add(r.id);
  }
  for (const [id, list] of Object.entries(s.reviews)) {
    if (!CASE_INDEX.has(id) || !Array.isArray(list)) return false;
    for (const r of list) if (!r || typeof r.at !== 'string' || !['Administrator', 'Analyst'].includes(r.actor) || !['complete', 'continue'].includes(r.action) || typeof r.note !== 'string' || !ids.has(r.runId) || !Number.isFinite(Date.parse(r.at)) || r.action === 'complete' && !['close', 'recommend'].includes(r.disposition)) return false;
  }
  for (const [id, d] of Object.entries(s.drafts)) if (!CASE_INDEX.has(id) || !d || !['', 'complete', 'continue'].includes(d.action) || typeof d.note !== 'string' || !ids.has(d.baseRunId)) return false;
  return s.events.every(e => e && typeof e.message === 'string' && typeof e.at === 'string');
}
const activeRun = () => state.runs[state.runs.length - 1];
const result = id => activeRun().results[id];
const latestReview = id => (state.reviews[id] || []).at(-1) || null;
const resultKey = r => `${r?.decision || 'none'}|${r?.status}|${r?.code || ''}`;
function changedSinceReview(id) {
  const r = latestReview(id);
  if (!r) return false;
  const previous = state.runs.find(run => run.id === r.runId);
  return resultKey(previous?.results[id]) !== resultKey(result(id));
}
function workState(id) {
  const review = latestReview(id),
    r = result(id);
  if (review) {
    if (review.action === 'continue') return {
      label: 'Continue review',
      active: true,
      kind: 'continue'
    };
    if (changedSinceReview(id)) return {
      label: 'Recheck required',
      active: true,
      kind: 'recheck'
    };
    return {
      label: 'Review completed',
      active: false,
      kind: 'complete'
    };
  }
  if (r.decision === 'dismiss') return {
    label: 'System-dismissed',
    active: false,
    kind: 'system'
  };
  if (r.decision === 'retain') return {
    label: 'Awaiting analyst review',
    active: true,
    kind: 'review'
  };
  return {
    label: 'Processing incomplete',
    active: true,
    kind: 'pending'
  };
}
function defaultOutcome(id) {
  return result(id).status === 'not_processed' ? 'continue' : '';
}
function counts(run = activeRun()) {
  const x = {
    total: CASES.length,
    dismiss: 0,
    retain: 0,
    notProcessed: 0
  };
  for (const c of CASES) {
    const d = run.results[c.id].decision;
    if (d === 'dismiss') x.dismiss++;else if (d === 'retain') x.retain++;else x.notProcessed++;
  }
  return x;
}
function notify(message) {
  $('toast').textContent = message;
  $('toast').hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => $('toast').hidden = true, 4800);
}
function addEvent(kind, message, caseId = null, runId = activeRun().id) {
  state.events.push({
    at: now(),
    actor: role === 'admin' ? 'Administrator' : 'Analyst',
    kind,
    message,
    caseId,
    runId
  });
}
function labelFor(r) {
  return r.decision === 'dismiss' ? 'Dismiss' : r.decision === 'retain' ? 'Retain human review' : 'Not processed';
}
function routeIcon(r) {
  const shape = r.decision === 'dismiss' ? '<path d="m5 12 4 4L19 6"/>' : r.decision === 'retain' ? '<path d="M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6S2 12 2 12Z"/><circle cx="12" cy="12" r="2.5"/>' : '<path d="m12 3 10 18H2L12 3Z"/><path d="M12 9v5m0 3v.2"/>';
  return `<svg class="route-icon" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${shape}</svg>`;
}
function conciseReason(r) {
  return r.reason;
}
function analystReason(r, mode) {
  if (r.status === 'not_processed') return r.reason;
  if (r.policyOverride) return 'Retained by the Coverage priority rule: KYC 3–6 cases remain in review even below the model-score threshold.';
  return r.decision === 'retain' ? `The saved model score meets the ${MODES[mode].name} review threshold.` : `The saved model score is below the ${MODES[mode].name} review threshold; no priority rule requires retention.`;
}
function queueStatus(c, r, w) {
  if (w.kind === 'complete') {
    const review = latestReview(c.id);
    return {
      label: 'Review completed',
      color: '',
      icon: '',
      detail: review.disposition === 'recommend' ? 'SAR filing recommended' : 'No SAR recommended'
    };
  }
  if (w.kind === 'recheck') return {
    label: 'Recheck required',
    color: 'amber',
    icon: routeIcon({
      decision: null
    }),
    detail: 'System result changed'
  };
  if (w.kind === 'continue') return {
    label: 'Continue review',
    color: '',
    icon: '',
    detail: 'Further assessment needed'
  };
  return {
    label: r.decision === 'retain' ? 'Awaiting review' : r.decision === 'dismiss' ? 'Dismissed' : 'Not processed',
    color: colorFor(r),
    icon: routeIcon(r),
    detail: ''
  };
}
function colorFor(r) {
  return r.decision === 'dismiss' ? 'green' : r.decision === 'retain' ? 'blue' : 'amber';
}
function matchesQuery(c) {
  return `${c.id} ${c.name} ${c.position}`.toLowerCase().includes(query);
}
function matches(c) {
  if (!matchesQuery(c)) return false;
  const r = result(c.id),
    w = workState(c.id);
  return filter === 'all' || filter === 'attention' && w.active || filter === 'dismiss' && r.decision === 'dismiss' || filter === 'retain' && r.decision === 'retain' || filter === 'pending' && r.status === 'not_processed' || filter === 'completed' && w.kind === 'complete';
}
function renderMode() {
  const admin = role === 'admin';
  document.querySelectorAll('[data-admin-only]').forEach(el => el.hidden = !admin);
  document.querySelectorAll('[data-local-explanation-only]').forEach(el => el.hidden = !admin);
  $('workspace-intro').textContent = admin ? 'Inspect saved scores and available TreeSHAP effects. Select a factor to see its input value.' : 'Review the case and save your assessment. Select Administrator to inspect available SHAP explanations.';
  $('export').hidden = !admin;
  if (!admin && fieldHelpTarget === $('export')) hideFieldHelp();
  $('role').value = role;
  $('mode-admin').hidden = !admin;
  $('mode-analyst').hidden = admin;
  $('run-batch').hidden = !admin;
  $('mode').disabled = !admin;
  $('run-batch').disabled = !admin || pendingMode === activeRun().mode;
  $('mode').value = pendingMode;
  $('mode-display').textContent = MODES[activeRun().mode].name;
  $('mode-description').textContent = MODES[admin ? pendingMode : activeRun().mode].description;
  $('pending-change').hidden = !admin || pendingMode === activeRun().mode;
  $('pending-change').textContent = `Not applied yet. Current results use ${MODES[activeRun().mode].name}.`;
}
function visibleCases() {
  return CASES.filter(matches).sort((a, b) => {
    if (queueSort === 'priority') return Number(b.kyc >= 3) - Number(a.kyc >= 3) || a.position - b.position;
    if (queueSort === 'score') return (b.score ?? -Infinity) - (a.score ?? -Infinity) || a.position - b.position;
    return a.position - b.position;
  });
}
function renderQueue(ensureSelected = true) {
  const visible = visibleCases(),
    pages = Math.max(1, Math.ceil(visible.length / PAGE_SIZE));
  queuePage = Math.min(Math.max(0, queuePage), pages - 1);
  const start = queuePage * PAGE_SIZE,
    shown = visible.slice(start, start + PAGE_SIZE);
  if (ensureSelected && (!selected || !shown.some(c => c.id === selected))) selected = shown[0]?.id || null;
  const outside = query && filter !== 'all' ? CASES.filter(matchesQuery).length - visible.length : 0;
  $('search-hint').hidden = outside === 0;
  $('search-hint-text').textContent = `${formatInt(outside)} ${outside === 1 ? 'case matches' : 'cases match'} outside this filter.`;
  const progress = {
    complete: 0,
    attention: 0,
    recheck: 0
  };
  for (const c of CASES) {
    const w = workState(c.id);
    if (w.kind === 'complete') progress.complete++;
    if (w.active) progress.attention++;
    if (w.kind === 'recheck') progress.recheck++;
  }
  $('review-progress').innerHTML = `<span>Review progress · full batch</span><b>${formatInt(progress.complete)} completed</b> · ${formatInt(progress.attention)} need attention${progress.recheck ? `<small>Includes ${formatInt(progress.recheck)} requiring recheck</small>` : ''}`;
  $('queue-count').textContent = visible.length ? `${start + 1}–${Math.min(start + PAGE_SIZE, visible.length)} of ${formatInt(visible.length)} matching cases` : 'No matching cases';
  $('page-label').textContent = `Page ${queuePage + 1} / ${pages}`;
  $('page-prev').disabled = queuePage === 0;
  $('page-next').disabled = queuePage >= pages - 1;
  $('case-list').innerHTML = shown.map(c => {
    const r = result(c.id),
      w = workState(c.id),
      q = queueStatus(c, r, w);
    return `<button class="case-row ${c.id === selected ? 'selected' : ''}" data-case="${escapeHTML(c.id)}" aria-pressed="${c.id === selected}"><div class="case-top"><span class="case-name">${escapeHTML(c.name)}</span><span class="queue-priority ${c.kyc >= 3 ? 'high' : 'standard'}" title="${c.kyc >= 3 ? 'High priority: KYC 3–6' : 'Standard priority: KYC 0–2'}. Priority is separate from the model score.">${c.kyc >= 3 ? 'High priority' : 'Standard priority'}</span></div><span class="badge ${q.color}">${q.icon}${escapeHTML(q.label)}</span>${q.detail ? `<div class="case-bottom">${escapeHTML(q.detail)}</div>` : ''}</button>`;
  }).join('') || '<div class="empty" style="border:0">No matching cases.</div>';
  $('case-panel').hidden = !selected;
  $('empty-selection').hidden = !!selected;
  $('empty-selection').innerHTML = outside && !visible.length ? `<strong>${outside === 1 ? 'Case found' : 'Cases found'} outside this filter</strong>Use Search all cases in the queue to view ${outside === 1 ? 'it' : 'them'}.` : filter === 'attention' && !query && !progress.attention ? '<strong>No cases currently need attention</strong>Choose All cases to inspect the full batch and saved reviews.' : '<strong>No cases match this view</strong>Choose another filter or clear the search.';
}
function renderHeader() {
  const c = caseById(selected),
    w = workState(selected),
    canReopen = result(selected).decision === 'dismiss' && w.kind !== 'continue';
  $('case-header').innerHTML = `<div class="case-title"><div><div class="mono muted">${escapeHTML(batch.batchId)}</div><h2 tabindex="-1">Case ${escapeHTML(c.id)}</h2></div><div class="case-header-actions"><span class="tag">${escapeHTML(w.label)}</span><div><button type="button" id="go-to-review" class="btn small">Go to review ↓</button>${canReopen ? '<button type="button" id="reopen-for-review" class="btn small">Reopen for review</button>' : ''}</div></div></div><div class="facts"><div><div class="fact-label">Record source</div><div class="fact-value">${modelName()}</div></div><div><div class="fact-label">Spend · 90 days</div><div class="fact-value">${money(c.amount)}</div></div><div><div class="fact-label">Review priority</div><div class="fact-value">${c.kyc === null ? 'Not determined' : c.kyc >= 3 ? 'High · KYC 3–6' : 'Standard · KYC 0–2'}</div></div></div>`;
  $('go-to-review').onclick = goToReview;
  if ($('reopen-for-review')) $('reopen-for-review').onclick = reopenCase;
}
function goToReview() {
  if (!selected) return;
  $('review-area').open = true;
  $('review-area').scrollIntoView({
    block: 'start'
  });
  $('review-area').querySelector('summary').focus({
    preventScroll: true
  });
}

// Signed class-1 TreeSHAP contributions grouped by original field.
const XAI_LABELS = {
  kycRiskScore: 'KYC score',
  income: 'Annual income',
  tenureMonths: 'Account tenure · months',
  creditScore: 'Credit score',
  state: 'Billing state',
  nbrPurchases90d: 'Purchases · 90 days',
  avgTxnSize90d: 'Average transaction size · 90 days',
  totalSpend90d: 'Total spending · 90 days',
  nbrDistinctMerch90d: 'Distinct merchants · 90 days',
  nbrMerchCredits90d: 'Merchant credits · 90 days',
  nbrMerchCreditsRndDollarAmt90d: 'Round-dollar merchant credits · 90 days',
  totalMerchCred90d: 'Total merchant credits · 90 days',
  nbrMerchCreditsWoOffsettingPurch: 'Merchant credits without an offsetting purchase · 90 days',
  nbrPayments90d: 'Payments · 90 days',
  totalPaymentAmt90d: 'Total payments · 90 days',
  overpaymentAmt90d: 'Overpayment amount · 90 days',
  overpaymentInd90d: 'Overpayment recorded · 90 days',
  nbrCustReqRefunds90d: 'Customer refund requests · 90 days',
  totalRefundsToCust90d: 'Customer refund amount · 90 days',
  nbrPaymentsCashLike90d: 'Cash-like payments · 90 days',
  maxRevolveLine: 'Maximum revolving credit line',
  indOwnsHome: 'Home ownership',
  nbrInquiries1y: 'Credit inquiries · 1 year',
  nbrCollections3y: 'Debt collections',
  nbrWebLogins90d: 'Website logins · 90 days',
  nbrPointRed90d: 'Loyalty point redemptions · 90 days',
  PEP: 'PEP indicator'
};
const XAI_MONEY = new Set(['income', 'avgTxnSize90d', 'totalSpend90d', 'totalMerchCred90d', 'totalPaymentAmt90d', 'overpaymentAmt90d', 'totalRefundsToCust90d', 'maxRevolveLine']);
const XAI_BINARY = new Set(['overpaymentInd90d', 'indOwnsHome', 'PEP']);
function sourceValue(c, field) {
  const raw = String(c.raw[field] ?? '').trim();
  if (raw === '' || raw === '\\N') return 'Not available';
  if (XAI_MONEY.has(field) && Number.isFinite(Number(raw))) return money(Number(raw));
  if (XAI_BINARY.has(field) || field === 'ALERT' || field === 'indCustReqRefund90d') return raw === '1' ? 'Yes' : raw === '0' ? 'No' : raw;
  if (field === 'state') return raw;
  return Number.isFinite(Number(raw)) ? Number(raw).toLocaleString('en-US', {
    maximumFractionDigits: 6
  }) : raw;
}
function sourceLabel(field) {
  return FIELD_LABELS[field] || XAI_LABELS[field] || {
    ALERT: 'Alert indicator',
    indCustReqRefund90d: 'Customer refund requested · 90 days'
  }[field] || field;
}
function explanationValue(c, field) {
  return sourceValue(c, field);
}
function signedContribution(value) {
  if (value === 0) return '0.0000';
  return (value > 0 ? '+' : '−') + (Math.abs(value) < 0.0001 ? Math.abs(value).toExponential(2) : Math.abs(value).toFixed(4));
}
function explanationFactors(c) {
  const values = LOCAL_EXPLANATIONS.records[c.id];
  if (!Array.isArray(values) || values.length !== LOCAL_EXPLANATIONS.fields.length || !values.every(Number.isFinite)) return null;
  const all = LOCAL_EXPLANATIONS.fields.map((field, i) => ({
    field,
    value: values[i],
    index: i
  })).sort((a, b) => Math.abs(b.value) - Math.abs(a.value) || a.index - b.index);
  const active = all.filter(x => Math.abs(x.value) > 1e-8),
    main = active.slice(0, 3);
  // Keep the two largest contributions. Include the strongest opposing direction
  // when the first three all point the same way; never invent a counterargument.
  if (main.length === 3 && main.every(x => Math.sign(x.value) === Math.sign(main[0].value))) {
    const opposite = active.find(x => Math.sign(x.value) !== Math.sign(main[0].value));
    if (opposite) main[2] = opposite;
  }
  const displayed = new Set(main.map(x => x.field));
  return {
    all,
    main,
    remaining: all.filter(x => !displayed.has(x.field)).reduce((sum, x) => sum + x.value, 0)
  };
}
function renderLocalExplanation(c, r) {
  const data = explanationFactors(c),
    base = LOCAL_EXPLANATIONS.metadata.base_score;
  if (r.status !== 'processed' || !data) return `<div class="local-explanation"><h4>Main scoring factors</h4><p class="small muted">${r.status === 'processed' ? 'No local explanation was supplied. The saved score still determines routing.' : 'No score is available. Manual review is required.'}</p></div>`;
  const total = data.all.reduce((sum, x) => sum + x.value, 0);
  const rows = data.all.map(x => `<tr><td><button type="button" class="xai-source-link" data-source-field="${escapeHTML(x.field)}" title="Inspect this field in Evidence">${escapeHTML(sourceLabel(x.field))}</button><small class="mono">${escapeHTML(x.field)}</small></td><td>${escapeHTML(explanationValue(c, x.field))}</td><td class="xai-number ${x.value > 1e-12 ? 'xai-up' : x.value < -1e-12 ? 'xai-down' : ''}" title="${x.value}">${signedContribution(x.value)}</td></tr>`).join('');
  const cards = data.main.map(x => `<li class="xai-factor"><div class="xai-factor-head"><button type="button" class="xai-source-link" data-source-field="${escapeHTML(x.field)}" title="Inspect this field in Evidence">${escapeHTML(sourceLabel(x.field))}</button><span class="xai-number ${x.value > 0 ? 'xai-up' : 'xai-down'}" title="Contribution to the model score: ${x.value}">${signedContribution(x.value)}</span></div><div class="xai-factor-bottom"><span class="xai-factor-value">Recorded value: <b>${escapeHTML(explanationValue(c, x.field))}</b></span><span class="xai-direction ${x.value > 0 ? 'xai-up' : 'xai-down'}">${x.value > 0 ? 'Raises score' : 'Lowers score'}</span></div></li>`).join('');
  const protection = r.policyOverride ? '<div class="xai-policy-note"><b>Why this case stays in review</b>The score is below the threshold, but Coverage keeps all cases with KYC scores of 3–6 in review. The factors below explain the score. The override is a separate policy rule.</div>' : '';
  const remainingCount = data.all.length - data.main.length;
  return `<section class="local-explanation" aria-label="Case-level model explanation"><div class="xai-heading"><h4>Main scoring factors</h4><span class="tag">${local ? 'Imported TreeSHAP' : 'Demo TreeSHAP'}</span></div>${protection}<p class="xai-reference"><button type="button" class="field-help" data-help-text="The starting score for this explanation comes from training path counts. It is separate from the review threshold. Signed contributions add to this reference to reconstruct the case score.">Reference score</button> <b title="${base}">${base.toFixed(4)}</b> <span aria-hidden="true">→</span> Case score <b title="${c.score}">${c.score.toFixed(4)}</b></p><ul class="xai-factors">${cards || '<li class="small muted">No material individual contribution was found.</li>'}</ul><p class="xai-summary">Other ${remainingCount} fields combined: <b title="${data.remaining}">${signedContribution(data.remaining)}</b>. The summary shows up to three effects, including an opposing effect when available.</p><details class="xai-details"><summary>All ${data.all.length} factors and calculation</summary><p>Add all 27 contributions to the reference score to get the case score. The table lists the largest effects first, regardless of sign. Select a field to see the source value in Evidence.</p><div class="xai-calculation"><div><span>Reference score</span><strong title="${base}">${base.toFixed(6)}</strong></div><div><span>Sum of contributions</span><strong title="${total}">${total > 0 ? '+' : ''}${total.toFixed(6)}</strong></div><div><span>Model score</span><strong title="${c.score}">${c.score.toFixed(6)}</strong></div></div><div class="xai-table-wrap" tabindex="0" role="region" aria-label="All scoring factors"><table class="plan-table xai-table" aria-label="TreeSHAP contributions by input field"><thead><tr><th>Input field</th><th>Recorded value</th><th>Score contribution</th></tr></thead><tbody>${rows}</tbody></table></div><p class="xai-method">Values are rounded for display. The reference comes from training samples in the trees. We group the 41 encoded features by their 27 original fields. These effects explain the score. They cannot establish intent or determine a filing decision. See System details for the method and validation.</p></details></section>`;
}
function renderDecision() {
  const c = caseById(selected),
    r = result(selected),
    run = activeRun();
  $('decision').className = 'decision route-' + colorFor(r) + (r.status === 'not_processed' ? ' pending' : '');
  const score = Number.isFinite(r.score) ? r.score.toFixed(4) : 'Unavailable';
  const guard = r.status !== 'processed' ? 'Not evaluated' : r.policyOverride ? 'Retained by rule' : r.coverageProtection ? 'Score also retains' : 'Not applied';
  const compare = Object.entries(MODES).map(([key, m]) => {
    const x = resultFor(c, key);
    return `<li><b>${m.name}</b> · ${m.threshold} · ${labelFor(x)}${x.policyOverride ? ' · priority rule' : x.status === 'processed' ? ' · score threshold' : ''}</li>`;
  }).join('');
  $('decision').innerHTML = `<div class="decision-title"><h3>${routeIcon(r)}${labelFor(r)}</h3><span class="badge ${colorFor(r)}">${r.status === 'processed' ? 'System recommendation' : 'Execution status'}</span></div><p>${escapeHTML(analystReason(r, run.mode))}</p><div class="decision-facts"><div><span>Model score</span><strong title="${escapeHTML(r.score ?? 'Unavailable')}">${score}</strong></div><div><span>Review threshold</span><strong title="${MODES[run.mode].threshold}">${MODES[run.mode].threshold.toFixed(4)}</strong></div><div><span>KYC priority</span><strong>${c.kyc === null ? 'Unavailable' : c.kyc + ' · ' + (c.kyc >= 3 ? 'High' : 'Standard')}</strong></div><div><span>Coverage rule</span><strong>${guard}</strong></div></div><p class="decision-footnote">Model scores are not calibrated probabilities. Values are rounded for display. Routing uses full precision.</p>${renderLocalExplanation(c, r)}<details class="case-policy-comparison"><summary>Compare this case across modes</summary><ul>${compare}</ul></details><div class="decision-meta"><span>${MODES[run.mode].name} · ${run.id} · ${escapeHTML(batch.modelId)}</span></div>`;
}
function reopenCase() {
  if (!selected || result(selected).decision !== 'dismiss') return;
  const id = selected,
    old = latestReview(id);
  (state.reviews[id] ??= []).push({
    action: 'continue',
    disposition: null,
    note: old?.note || '',
    at: now(),
    actor: role === 'admin' ? 'Administrator' : 'Analyst',
    runId: activeRun().id
  });
  // Keep any unsubmitted note while changing its status to Continue review.
  if (state.drafts[id]) state.drafts[id] = {
    ...state.drafts[id],
    action: 'continue',
    disposition: null
  };
  addEvent('review', 'Dismissed case reopened for manual review. The system route is unchanged.', id);
  filter = 'attention';
  $('filter').value = filter;
  queuePage = Math.max(0, Math.floor(visibleCases().findIndex(c => c.id === id) / PAGE_SIZE));
  saveState();
  renderAll();
  goToReview();
  notify(`${id} reopened. Continue review saved; the system route is unchanged.`);
}
function renderReview(resetOpen = false) {
  const r = latestReview(selected),
    draft = state.drafts[selected],
    w = workState(selected),
    run = activeRun();
  $('outcome').value = draft ? draft.action : r ? r.action : defaultOutcome(selected);
  $('review-note').value = draft ? draft.note : r ? r.note : '';
  $('sar-disposition').value = draft ? draft.disposition || '' : r ? r.disposition || '' : '';
  $('sar-control').hidden = $('outcome').value !== 'complete';
  $('review-summary-state').textContent = w.kind === 'system' ? 'Optional inspection' : w.kind === 'complete' ? 'Saved' : 'Record outcome';
  $('review-state').textContent = r ? `Last submitted: ${r.action === 'complete' ? 'Review completed' : 'Continue review'} · ${r.runId} · ${timestamp(r.at)}` : w.kind === 'system' ? 'Automatically removed from the attention queue. No analyst confirmation is required.' : 'No analyst review has been submitted.';
  const draftStale = draft && draft.baseRunId !== run.id;
  $('review-changed').hidden = !changedSinceReview(selected) && !draftStale;
  $('review-changed').textContent = changedSinceReview(selected) ? 'Routing changed since the saved review. Check the saved opinion against the current result.' : `Your draft from ${draft?.baseRunId} is preserved. Saving links the review to ${run.id}.`;
  $('draft-status').textContent = draft ? storageOK ? 'Demo draft saved in this browser.' : 'Draft held in memory.' : 'Save to record your assessment.';
  if (resetOpen) $('review-area').open = w.active;
}
function setTab(next, focus = false) {
  tab = next;
  document.querySelectorAll('[data-tab]').forEach(b => {
    const active = b.dataset.tab === tab;
    b.classList.toggle('active', active);
    b.setAttribute('aria-selected', String(active));
    b.tabIndex = active ? 0 : -1;
  });
  $('case-content').setAttribute('aria-labelledby', 'tab-' + tab);
  if (selected) renderTab();
  if (focus) $('tab-' + tab).focus();
}
function renderTab() {
  hideFieldHelp();
  const c = caseById(selected),
    area = $('case-content');
  if (tab === 'notes') {
    const raw = c.raw,
      fields = ['kycRiskScore', 'income', 'maxRevolveLine', 'nbrPurchases90d', 'totalSpend90d', 'nbrPayments90d', 'totalPaymentAmt90d', 'overpaymentInd90d', 'overpaymentAmt90d', 'nbrPaymentsCashLike90d', 'nbrMerchCreditsWoOffsettingPurch', 'nbrCustReqRefunds90d', 'totalRefundsToCust90d'];
    const value = k => escapeHTML(sourceValue(c, k));
    const ref = k => `<button class="cite" data-field="${k}" title="View source field: ${k}">${escapeHTML(sourceLabel(k))}</button>`;
    const overview = [{
      label: 'Spending and credit',
      text: `Recorded 90-day spending: ${value('totalSpend90d')}. Maximum revolving credit line: ${value('maxRevolveLine')}. ${ref('totalSpend90d')}${ref('maxRevolveLine')}`
    }, {
      label: 'Payments and overpayment',
      text: `Recorded 90-day payments: ${value('totalPaymentAmt90d')}. Overpayment recorded: ${value('overpaymentInd90d')}; amount: ${value('overpaymentAmt90d')}. ${ref('totalPaymentAmt90d')}${ref('overpaymentInd90d')}${ref('overpaymentAmt90d')}`
    }, {
      label: 'Payment and merchant activity',
      text: `The source records ${value('nbrPaymentsCashLike90d')} cash-like payments and ${value('nbrMerchCreditsWoOffsettingPurch')} merchant credits without an offsetting purchase in the 90-day window. ${ref('nbrPaymentsCashLike90d')}${ref('nbrMerchCreditsWoOffsettingPurch')}`
    }];
    const fieldRows = keys => keys.map(k => `<tr id="field-${k}" tabindex="-1"><td><button type="button" class="field-help" data-field-help="${escapeHTML(k)}">${escapeHTML(sourceLabel(k))}</button><span class="source-field-name">${escapeHTML(k)}</span></td><td>${value(k)}</td></tr>`).join('');
    const more = Object.keys(raw).filter(k => !fields.includes(k) && k !== 'csrNotes');
    const rawRows = Object.keys(raw).map(k => `<tr><td><code>${escapeHTML(k)}</code></td><td>${raw[k] === null || raw[k] === undefined ? '<span class="muted">Not supplied</span>' : String(raw[k]) === '' ? '<span class="muted">Empty</span>' : `<code>${escapeHTML(raw[k])}</code>`}</td></tr>`).join('');
    area.innerHTML = `<div class="section-line"><h3>Case overview</h3><span class="tag" tabindex="0" title="Deterministic overview derived from the linked source fields; no generated narrative. Source aggregates do not establish intent or a reporting obligation.">Source facts</span></div>${overview.map(x => `<div class="overview-fact"><h4>${x.label}</h4><p>${x.text}</p></div>`).join('')}<details class="data-details structured-evidence"><summary data-help-text="Source values are formatted for reading. Missing fields show “Not available”. Original values remain available below. Batch position ${c.position}.">Structured evidence</summary><table class="plan-table evidence-table"><thead><tr><th>Source field</th><th>Recorded value</th></tr></thead><tbody>${fieldRows(fields)}</tbody></table><details class="data-details additional-evidence"><summary>Additional source fields</summary><table class="plan-table evidence-table"><tbody>${fieldRows(more)}</tbody></table></details><details class="data-details raw-evidence"><summary>Original source values</summary><p class="hint">Values as supplied in the active batch.</p><div class="raw-evidence-wrap"><table class="plan-table"><thead><tr><th>Original field</th><th>Original value</th></tr></thead><tbody>${rawRows}</tbody></table></div></details></details>${String(raw.csrNotes ?? '').trim() && String(raw.csrNotes).trim() !== '\\N' ? `<details class="data-details source-note"><summary data-help-text="Optional service note. This text is excluded from scoring.">Source note · available</summary><p style="white-space:pre-wrap">${escapeHTML(raw.csrNotes)}</p></details>` : `<div class="data-details source-note-empty"><span tabindex="0" data-help-text="No service note was supplied.">Source note · not supplied</span></div>`}`;
  } else if (tab === 'regulation') {
    renderGuide(c, area);
  } else {
    const records = [];
    for (const run of state.runs) {
      const r = run.results[selected];
      if (run.operation === 'retry' && run.caseId !== selected) continue;
      records.push({
        at: run.at,
        actor: run.actor,
        runId: run.id,
        text: role === 'admin' ? `${labelFor(r)} · ${MODES[run.mode].name}. ${conciseReason(r)}` : `${labelFor(r)} · ${MODES[run.mode].name}.`
      });
    }
    for (const r of state.reviews[selected] || []) records.push({
      at: r.at,
      actor: r.actor,
      runId: r.runId,
      text: `${r.action === 'complete' ? 'Review completed' : 'Continue review'}${r.disposition ? ' · ' + (r.disposition === 'recommend' ? 'Recommend SAR filing' : 'Close — no SAR recommended') : ''}${r.note ? ' — ' + r.note : ''}`
    });
    records.sort((a, b) => b.at.localeCompare(a.at));
    area.innerHTML = '<div class="section-line"><h3>Case history</h3><span class="tag">Routing + human actions</span></div>' + records.map(e => `<div class="activity">${escapeHTML(e.text)}<div class="activity-meta">${escapeHTML(e.actor)} · ${escapeHTML(e.runId)} · ${escapeHTML(timestamp(e.at))}</div></div>`).join('');
  }
}
function renderHistory() {
  $('run-history').innerHTML = state.runs.slice().reverse().map(r => {
    const x = counts(r);
    return `<span class="tag" title="${escapeHTML(r.actor + ' · ' + r.operation + ' · ' + timestamp(r.at))}">${r.id} · ${MODES[r.mode].name} · ${x.dismiss} D / ${x.retain} R / ${x.notProcessed} pending</span>`;
  }).join('');
}
function renderAll(resetOpen = true) {
  renderMetrics();
  renderMode();
  renderQueue();
  if (selected) {
    renderHeader();
    renderDecision();
    renderTab();
    renderReview(resetOpen);
  }
  renderHistory();
}
function applyFilter(value) {
  queuePage = 0;
  filter = value;
  $('filter').value = value;
  renderQueue();
  if (selected) {
    renderHeader();
    renderDecision();
    renderTab();
    renderReview(true);
  }
}
function recordDraft() {
  if (!selected) return;
  const old = state.drafts[selected];
  state.drafts[selected] = {
    action: $('outcome').value,
    disposition: $('outcome').value === 'complete' ? $('sar-disposition').value : null,
    note: $('review-note').value,
    baseRunId: old?.baseRunId || activeRun().id
  };
  saveState();
  $('draft-status').textContent = storageOK ? 'Draft saved in this browser.' : 'Draft held in this tab. Export excludes drafts.';
}
function runBatch() {
  if (role !== 'admin') {
    notify('Only the administrator can apply a policy.');
    return;
  }
  if (pendingMode === activeRun().mode) return;
  const old = activeRun(),
    id = 'RUN-' + String(state.runs.length + 1).padStart(3, '0'),
    results = resultsForMode(pendingMode);
  const changed = CASES.filter(c => resultKey(old.results[c.id]) !== resultKey(results[c.id])).length;
  state.runs.push({
    id,
    mode: pendingMode,
    modelVersion: batch.modelId,
    configVersion: 'ROUTE-V1-' + pendingMode,
    at: now(),
    actor: 'Administrator',
    operation: 'batch',
    results
  });
  addEvent('batch', `Applied ${MODES[pendingMode].name} to ${CASES.length} cases; ${changed} routes changed.`, null, id);
  queuePage = 0;
  saveState();
  renderAll();
  notify(`${MODES[pendingMode].name} applied. ${changed} routes changed; reviews and drafts were preserved.`);
}
function submitReview(e) {
  e.preventDefault();
  if (!selected) return;
  const action = $('outcome').value,
    note = $('review-note').value.trim(),
    disposition = action === 'complete' ? $('sar-disposition').value : null;
  if (!action) {
    notify('Choose a review outcome.');
    $('outcome').focus();
    return;
  }
  if (action === 'complete' && !disposition) {
    notify('Choose the human SAR disposition before completing the review.');
    $('sar-disposition').focus();
    return;
  }
  const caseId = selected,
    runId = activeRun().id,
    before = visibleCases().map(c => c.id),
    position = before.indexOf(caseId);
  (state.reviews[caseId] ??= []).push({
    action,
    disposition,
    note,
    at: now(),
    actor: role === 'admin' ? 'Administrator' : 'Analyst',
    runId
  });
  delete state.drafts[caseId];
  addEvent('review', `Saved ${action === 'complete' ? 'Review completed' : 'Continue review'}.`, caseId, runId);
  if (action === 'complete') {
    const remaining = new Set(visibleCases().map(c => c.id));
    if (!remaining.has(caseId)) selected = before.slice(position + 1).find(id => remaining.has(id)) || before.slice(0, position).reverse().find(id => remaining.has(id)) || null;
  }
  if (selected) queuePage = Math.max(0, Math.floor(visibleCases().findIndex(c => c.id === selected) / PAGE_SIZE));
  saveState();
  renderAll();
  if (selected !== caseId && selected) {
    const heading = $('case-header').querySelector('h2');
    heading.focus({
      preventScroll: true
    });
    $('case-header').scrollIntoView({
      block: 'start'
    });
  } else if (!selected) {
    $('empty-selection').scrollIntoView({
      block: 'center'
    });
  }
  const saved = `${caseId} · ${action === 'complete' ? 'Review completed' : 'Continue review'} saved.`;
  notify(storageOK ? saved + (selected && selected !== caseId ? ` Next case: ${selected}.` : '') : `${caseId} review held in this tab. Administrators can export submitted records.`);
}
function switchView(next) {
  view = next;
  $('workspace-view').hidden = view !== 'workspace';
  $('plan-view').hidden = view !== 'plan';
  $('breadcrumb').textContent = view === 'workspace' ? 'Case workspace' : 'System details';
  document.querySelectorAll('[data-view]').forEach(b => {
    const active = b.dataset.view === view;
    b.classList.toggle('active', active);
    if (active) b.setAttribute('aria-current', 'page');else b.removeAttribute('aria-current');
  });
  renderHistory();
  window.scrollTo({
    top: 0
  });
}
$('reset').onclick = clearSession;
$('role').onchange = e => {
  role = e.target.value === 'admin' ? 'admin' : 'analyst';
  pendingMode = activeRun().mode;
  hideFieldHelp();
  renderMode();
  if (selected) {
    renderTab();
    renderReview(false);
  }
};
$('mode').onchange = e => {
  if (role !== 'admin') {
    renderMode();
    return;
  }
  pendingMode = e.target.value;
  renderMode();
};
$('run-batch').onclick = runBatch;
$('search-all-cases').onclick = () => applyFilter('all');
$('search').addEventListener('input', e => {
  query = e.target.value.trim().toLowerCase();
  queuePage = 0;
  renderAll();
});
$('filter').onchange = e => applyFilter(e.target.value);
$('queue-sort').onchange = e => {
  queueSort = e.target.value;
  queuePage = 0;
  renderAll(false);
};
document.querySelectorAll('[data-filter]').forEach(b => b.onclick = () => {
  query = '';
  $('search').value = '';
  applyFilter(b.dataset.filter);
});
$('case-list').addEventListener('click', e => {
  const b = e.target.closest('[data-case]');
  if (!b) return;
  selected = b.dataset.case;
  renderQueue(false);
  renderHeader();
  renderDecision();
  renderTab();
  renderReview(true);
});
document.querySelectorAll('[data-tab]').forEach(b => {
  b.onclick = () => setTab(b.dataset.tab);
  b.onkeydown = e => {
    const list = ['notes', 'regulation', 'activity'];
    let i = list.indexOf(tab);
    if (e.key === 'ArrowRight') i = (i + 1) % list.length;else if (e.key === 'ArrowLeft') i = (i + list.length - 1) % list.length;else if (e.key === 'Home') i = 0;else if (e.key === 'End') i = list.length - 1;else return;
    e.preventDefault();
    setTab(list[i], true);
  };
});
function showSourceField(field) {
  if (!selected || !Object.hasOwn(caseById(selected).raw, field)) return;
  if (tab !== 'notes') setTab('notes');
  const row = $('field-' + field);
  if (!row) return;
  for (let parent = row.parentElement; parent; parent = parent.parentElement) if (parent.tagName === 'DETAILS') parent.open = true;
  row.classList.add('flash');
  row.focus({
    preventScroll: true
  });
  row.scrollIntoView({
    block: 'center'
  });
  setTimeout(() => row.classList.remove('flash'), 2300);
}
$('case-content').addEventListener('click', e => {
  const b = e.target.closest('[data-field]');
  if (b) showSourceField(b.dataset.field);
});
$('decision').addEventListener('click', e => {
  const b = e.target.closest('[data-source-field]');
  if (b && role === 'admin') showSourceField(b.dataset.sourceField);
});
$('outcome').onchange = () => {
  $('sar-control').hidden = $('outcome').value !== 'complete';
  if ($('outcome').value !== 'complete') $('sar-disposition').value = '';
  recordDraft();
};
$('sar-disposition').onchange = recordDraft;
$('review-note').addEventListener('input', recordDraft);
$('review-form').onsubmit = submitReview;
$('export').onclick = exportSession;
document.querySelectorAll('[data-view]').forEach(b => b.onclick = () => switchView(b.dataset.view));
let fieldHelpTarget = null,
  fieldHelpTimer;
function hideFieldHelp() {
  clearTimeout(fieldHelpTimer);
  if (fieldHelpTarget) fieldHelpTarget.removeAttribute('aria-describedby');
  fieldHelpTarget = null;
  $('field-tooltip').hidden = true;
}
function showFieldHelp(button) {
  const text = button.dataset.helpText || FIELD_HELP[button.dataset.fieldHelp];
  if (!text) return;
  hideFieldHelp();
  fieldHelpTarget = button;
  const tip = $('field-tooltip');
  tip.textContent = text;
  tip.hidden = false;
  button.setAttribute('aria-describedby', 'field-tooltip');
  const r = button.getBoundingClientRect(),
    box = tip.getBoundingClientRect(),
    gap = 10,
    margin = 12;
  let left = r.right + gap,
    top = r.top + (r.height - box.height) / 2;
  if (left + box.width > window.innerWidth - margin) {
    left = r.left;
    top = r.bottom + gap;
  }
  left = Math.max(margin, Math.min(left, window.innerWidth - box.width - margin));
  top = Math.max(margin, Math.min(top, window.innerHeight - box.height - margin));
  tip.style.left = left + 'px';
  tip.style.top = top + 'px';
}
function scheduleFieldHelpHide() {
  clearTimeout(fieldHelpTimer);
  fieldHelpTimer = setTimeout(hideFieldHelp, 150);
}
for (const area of [$('case-content'), $('decision')]) {
  area.addEventListener('mouseover', e => {
    const b = e.target.closest('[data-field-help],[data-help-text]');
    if (b) showFieldHelp(b);
  });
  area.addEventListener('mouseout', e => {
    const b = e.target.closest('[data-field-help],[data-help-text]');
    if (b && !b.contains(e.relatedTarget)) scheduleFieldHelpHide();
  });
  area.addEventListener('focusin', e => {
    const b = e.target.closest('[data-field-help],[data-help-text]');
    if (b) showFieldHelp(b);
  });
  area.addEventListener('focusout', e => {
    if (e.target.closest('[data-field-help],[data-help-text]')) hideFieldHelp();
  });
  area.addEventListener('click', e => {
    const b = e.target.closest('[data-field-help],[data-help-text]');
    if (b) showFieldHelp(b);
  });
}
$('field-tooltip').addEventListener('mouseenter', () => clearTimeout(fieldHelpTimer));
$('field-tooltip').addEventListener('mouseleave', scheduleFieldHelpHide);
document.addEventListener('keydown', e => {
  if (e.key === 'Escape') hideFieldHelp();
});
document.addEventListener('click', e => {
  if (!e.target.closest('[data-field-help],[data-help-text],#field-tooltip')) hideFieldHelp();
});
window.addEventListener('resize', hideFieldHelp);
window.addEventListener('scroll', hideFieldHelp, true);
$('export').addEventListener('mouseenter', () => showFieldHelp($('export')));
$('export').addEventListener('mouseleave', scheduleFieldHelpHide);
$('export').addEventListener('focus', () => showFieldHelp($('export')));
$('export').addEventListener('blur', hideFieldHelp);
$('page-prev').onclick = () => {
  queuePage = Math.max(0, queuePage - 1);
  renderAll();
  $('case-list').scrollTop = 0;
};
$('page-next').onclick = () => {
  queuePage++;
  renderAll();
  $('case-list').scrollTop = 0;
};
const KEY = "trueflag.public.fiction84.v1";
const SCHEMA = "trueflag-review-v1";
let CASES, CASE_INDEX, MODE_RESULTS, LOCAL_EXPLANATIONS, batch;
let local = false,
  demoState,
  demoWarning = "",
  demoStorageOK = true;
let switching = false;
const caseById = id => CASE_INDEX.get(id);
const modelName = () => local ? "Local research" : "Fictional demo";
function activate(data, useLocal) {
  if (!local && state) {
    demoState = state;
    demoWarning = loadWarning;
    demoStorageOK = storageOK;
  }
  local = useLocal;
  batch = data;
  CASES = data.cases.map((row, i) => ({
    id: row.id,
    name: row.id,
    position: i + 1,
    raw: {
      ...row.values,
      csrNotes: row.note
    },
    kyc: row.values.kycRiskScore,
    amount: row.values.totalSpend90d,
    score: row.prediction?.score ?? null,
    scoreStatus: row.prediction ? "available" : "unavailable"
  }));
  CASE_INDEX = new Map(CASES.map(c => [c.id, c]));
  LOCAL_EXPLANATIONS = {
    fields: data.fields,
    records: Object.fromEntries(data.cases.map(c => [c.id, c.explanation?.contributions ?? null])),
    metadata: {
      base_score: data.baseScore
    }
  };
  MODE_RESULTS = {};
  loadWarning = local ? "" : demoWarning;
  storageOK = !local && demoStorageOK;
  state = local ? freshState() : demoState || restoreDemo();
  state.runs.forEach(r => r.results = resultsForMode(r.mode));
  resetView();
}
function resetView() {
  role = "analyst";
  pendingMode = activeRun().mode;
  queuePage = 0;
  filter = "attention";
  queueSort = "priority";
  selected = null;
  query = "";
  guideSelections = {};
  $("review-form").reset();
  $("search").value = "";
  $("queue-sort").value = queueSort;
  if (!CASES.some(matches)) filter = "all";
  $("filter").value = filter;
  for (const id of ["case-header", "decision", "case-content", "review-state", "review-changed", "review-summary-state", "draft-status", "field-tooltip", "toast"]) {
    $(id).textContent = "";
  }
  $("toast").hidden = true;
  $("case-list").scrollTop = 0;
  setTab("notes");
  saveState();
  renderAll();
  switchView("workspace");
}
function restoreDemo() {
  try {
    const raw = localStorage.getItem(KEY);
    if (raw) {
      const saved = JSON.parse(raw);
      if (validState(saved)) return saved;
      loadWarning = "The saved demo session is incompatible. Reset to replace it or export new work before leaving.";
      storageOK = false;
    }
  } catch {
    storageOK = false;
    loadWarning = "Demo storage is unavailable or unreadable. This session stays in memory.";
  }
  return freshState();
}
function saveState() {
  if (local) {
    $("storage-warning").hidden = true;
    $("storage-warning").textContent = "";
    return;
  }
  if (!loadWarning) {
    const compact = {
      ...state,
      runs: state.runs.map(({
        results,
        ...meta
      }) => meta)
    };
    try {
      localStorage.setItem(KEY, JSON.stringify(compact));
      storageOK = true;
    } catch {
      storageOK = false;
    }
  }
  const warning = loadWarning || (!storageOK ? "This session is in memory. Export submitted work before closing." : "");
  $("storage-warning").textContent = warning;
  $("storage-warning").hidden = !warning;
}
function renderMetrics() {
  const x = counts();
  $("count-total").textContent = formatInt(x.total);
  $("count-dismiss").textContent = formatInt(x.dismiss);
  $("count-retain").textContent = formatInt(x.retain);
  $("count-pending").textContent = formatInt(x.notProcessed);
  $("batch-name").textContent = (local ? "Local research · In memory" : "Demonstration · Fictional cases") + " · " + batch.batchId;
  $("session-name").textContent = modelName() + " · " + batch.batchId + " · " + batch.modelId;
  $("run-batch").textContent = "Apply policy to " + formatInt(x.total) + (x.total === 1 ? " case" : " cases");
  const storage = local ? "Local research data and drafts stay in memory until you switch batches, reload or close this tab." : storageOK ? "Demo reviews and drafts are saved in this browser." : "Demo reviews and drafts are in memory only.";
  $("session-info").textContent = storage + " Administrators can export submitted reviews.";
  $("storage-mode").textContent = storage + " Reset affects only the active batch.";
}
function renderGuide(c, area) {
  const guides = [["Which amounts support the overview?", "Compare spending with payments and any recorded overpayment. The available figures cover a 90-day window.", ["totalSpend90d", "totalPaymentAmt90d", "overpaymentAmt90d"]], ["How should I check a refund?", "Distinguish refund requests from the recorded refund amount and merchant credits. A shared time window cannot link individual transactions.", ["nbrCustReqRefunds90d", "totalRefundsToCust90d", "totalMerchCred90d"]], ["Why does priority affect a route?", "Only Coverage protects every successfully processed High case. Missing scores require manual review in every mode.", ["kycRiskScore"]], ["What if a field is missing?", "Check the supplied value. Missing income differs from zero. Notes are optional and do not enter the model.", ["income"]]];
  const index = guideSelections[c.id] ?? 0;
  const [, text, keys] = guides[index];
  area.innerHTML = '<div class="guide"><h3>Evidence questions</h3><label for="guide-question">Select a review question</label>' + '<select id="guide-question">' + guides.map(([name], i) => '<option value="' + i + '">' + name + '</option>').join("") + '</select>' + '<p>' + text + '</p><div>' + keys.map(k => '<button type="button" class="cite" data-field="' + k + '">' + escapeHTML(sourceLabel(k)) + '</button>').join("") + '</div>' + '<p class="hint">This guide links to case evidence. It provides no regulatory passages or legal guidance.</p></div>';
  $("guide-question").value = index;
  $("guide-question").onchange = e => {
    guideSelections[c.id] = Number(e.target.value);
    renderGuide(c, area);
    $("guide-question").focus();
  };
}
function exportSession() {
  if (role !== "admin") return;
  if (local && !confirm("Export local case IDs, routing history and submitted review notes to this device? Keep the file private.")) return;
  hideFieldHelp();
  const runs = state.runs.map(r => ({
    id: r.id,
    at: r.at,
    actor: r.actor,
    mode: r.mode,
    modelId: batch.modelId,
    policy: r.configVersion,
    threshold: MODES[r.mode].threshold,
    counts: counts(r),
    routes: CASES.map(c => {
      const {
        decision,
        status,
        code,
        policyOverride
      } = r.results[c.id];
      return {
        caseId: c.id,
        decision,
        status,
        code,
        policyOverride
      };
    })
  }));
  const payload = {
    schema: SCHEMA,
    exportedAt: now(),
    source: local ? "local" : "demo",
    batchId: batch.batchId,
    modelId: batch.modelId,
    runs,
    reviews: state.reviews,
    draftsIncluded: false,
    notice: "Human recommendations only. No SAR has been filed."
  };
  const url = URL.createObjectURL(new Blob([JSON.stringify(payload, null, 2)], {
    type: "application/json"
  }));
  const a = document.createElement("a");
  a.href = url;
  a.download = "TrueFlag_Review_Records_" + (local ? "local" : "demo") + ".json";
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  notify("Submitted reviews and routing history exported. Drafts and input values are excluded.");
}
function clearSession() {
  if (role !== "admin" || !confirm("Clear reviews, drafts and policy history for this batch? Export submitted work first.")) return;
  state = freshState();
  loadWarning = "";
  resetView();
  notify("Active session reset to Balanced.");
}
function setupImports() {
  const dialog = $("session-dialog"),
    picker = $("local-file"),
    error = $("import-error");
  const leave = () => !local || confirm("Leave this local session? All imported records, drafts and reviews will be cleared from the workspace.");
  $("open-session").onclick = () => {
    $("active-batch").textContent = "Active batch · " + modelName() + " · " + batch.batchId;
    $("use-demo").hidden = !local;
    picker.value = "";
    error.hidden = true;
    dialog.showModal();
  };
  dialog.addEventListener("cancel", e => {
    if (switching) e.preventDefault();
  });
  dialog.addEventListener("close", () => {
    // A queued close event may arrive after the next dialog has opened.
    if (dialog.open) return;
    $("active-batch").textContent = "";
    picker.value = "";
    error.textContent = "";
  });
  $("close-session").onclick = () => dialog.close();
  $("use-demo").onclick = () => {
    if (!local || !leave()) return;
    dialog.close();
    activate(DEMO_BATCH, false);
    notify("Demonstration restored.");
  };
  $("load-file").onclick = async () => {
    if (switching) return;
    switching = true;
    error.hidden = true;
    const controls = dialog.querySelectorAll("button,input");
    controls.forEach(b => b.disabled = true);
    try {
      const file = picker.files[0];
      if (!file || !/\.json$/i.test(file.name) || !file.size || file.size > 16 * 1024 * 1024) {
        throw new Error("Choose a nonempty JSON file no larger than 16 MiB.");
      }
      const text = new TextDecoder("utf-8", {
        fatal: true
      }).decode(await file.arrayBuffer());
      const next = await Batch.verify(Batch.parse(text));
      if (!dialog.open || !leave()) return;
      dialog.close();
      activate(next, true);
      notify("Local research batch opened. Only this tab holds the session.");
    } catch (err) {
      error.textContent = err instanceof TypeError ? "The file could not be read as a valid UTF-8 batch." : err.message;
      error.hidden = false;
    } finally {
      switching = false;
      controls.forEach(b => b.disabled = false);
    }
  };
}
// Historical cards read the aggregate table only, independently of the active session.
function studyCards() {
  const row = $("study").querySelector("tbody").rows[$("study-mode").selectedIndex];
  const values = Array.from(row.cells, c => c.textContent);
  $("reduction").textContent = values[4];
  $("reduction-detail").textContent = values[3] + " / 4,000 dismissed";
  const capture = (id, detail, counts) => {
    const [hits, total] = counts.split(" / ").map(Number);
    $(id).textContent = (100 * hits / total).toFixed(2) + "%";
    $(detail).textContent = counts + " retained";
  };
  capture("overall-capture", "overall-detail", values[5]);
  capture("priority-capture", "capture-detail", values[6]);
}
$("metric-info").onclick = () => notify("Dismissed alerts divided by all 4,000 evaluation alerts. This measures queue volume, without estimating analyst time.");
$("overall-info").onclick = () => notify("Retained SAR positives divided by all 410 SAR positives in the historical evaluation.");
$("priority-info").onclick = () => notify("Retained High-priority SAR positives divided by the 56 High-priority SAR positives in the evaluation.");
$("study-mode").onchange = studyCards;
studyCards();
setupImports();
activate(Batch.validate(DEMO_BATCH), false);
window.addEventListener("pagehide", () => {
  const dialog = $("session-dialog");
  if (dialog.open) dialog.close();
  $("local-file").value = "";
  if (local) activate(DEMO_BATCH, false);
});
