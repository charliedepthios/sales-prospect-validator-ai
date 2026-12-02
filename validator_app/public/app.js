let latest = null;
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");

async function checkHealth() {
  const res = await fetch("/api/health").then(r => r.json());
  $("healthBadge").textContent = res.ai_configured ? "Layer 01 + AI Ready" : "Layer 01 Offline Ready";
  $("histCount").textContent = res.history_hashes_count ?? 0;
}

async function runAudit() {
  const csv = $("csvInput").value.trim();
  if (!csv) return;
  const res = await fetch("/api/analyze", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ csv })
  });
  const data = await res.json();
  if (!res.ok) return alert(data.error || "Audit failed");
  latest = data;
  const s = data.summary;
  $("results").classList.remove("hidden");
  $("btnExport").classList.remove("hidden");
  $("kTotal").textContent = s.total;
  $("kValid").textContent = `${s.valid} valid · ${s.honest_no_phone} honest opt-out`;
  $("kRisk").textContent = `${s.invalid_pct}%`;
  $("kRiskSub").textContent = `${s.invalid_placeholder} placeholder · ${s.invalid_duplicate} dup (${s.cross_day_duplicate} cross-day)`;
  $("kFu").textContent = `${s.single_fu_pct}%`;
  $("kNotes").textContent = `${s.identical_notes_total} identical · ${s.empty_notes_total} empty`;
  $("kHot").textContent = `${s.hot_total} HOT`;
  $("kBarriers").textContent = `${s.warm_total} WARM · ${s.constrained_total} budget-constrained`;
  $("histCount").textContent = s.history_hashes_count;

  $("tbody").innerHTML = data.prospects.map(p => {
    const cls = p.status === "VALID" ? "ok" : (p.status === "HONEST_NO_PHONE" ? "info" : (p.status === "SUPERVISOR_REVIEW" ? "warn" : "bad"));
    const bCls = p.buyer_tier === "HOT" ? "bad" : (p.buyer_tier === "WARM" ? "warn" : "info");
    return `<tr>
      <td><strong>${esc(p.id)}</strong><br>${esc(p.date)}</td>
      <td><strong>${esc(p.name)}</strong><br><small>${esc(p.notes || "(empty)")}</small></td>
      <td>${esc(p.rep)}<br><small>${esc(p.branch)}</small></td>
      <td><code>${esc(p.phone_masked)}</code><br><small>${esc(p.phone_hash)}</small></td>
      <td>${esc(p.source)}<br><small>${esc(p.crm_status)}</small></td>
      <td>${p.follow_ups}x</td>
      <td><span class="tag ${cls}">${esc(p.status)}</span></td>
      <td><strong>${p.risk_score}</strong></td>
      <td><span class="tag ${bCls}">${p.buyer_score} · ${p.buyer_tier}</span></td>
      <td>${esc(p.buyer_barrier)}</td>
      <td>${p.audit_indicators.map(esc).join("<br>")}</td>
    </tr>`;
  }).join("");
}

$("btnSample").onclick = async () => {
  const d = await fetch("/api/sample").then(r => r.json());
  $("csvInput").value = d.csv;
  runAudit();
};
$("btnRun").onclick = runAudit;
$("btnCommit").onclick = async () => {
  const csv = $("csvInput").value.trim();
  if (!csv) return;
  const d = await fetch("/api/history/commit", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ csv })
  }).then(r => r.json());
  $("histCount").textContent = d.history_hashes_count ?? 0;
};
$("btnClearHist").onclick = async () => {
  await fetch("/api/history/clear", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
  $("histCount").textContent = 0;
  if ($("csvInput").value.trim()) runAudit();
};
$("btnAi").onclick = async () => {
  const csv = $("csvInput").value.trim();
  if (!csv) return;
  const box = $("aiOut");
  box.classList.remove("hidden");
  box.textContent = "Calling Layer 02 AI agent...";
  const res = await fetch("/api/audit-ai", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ csv, max_rows: 15 })
  });
  const d = await res.json();
  box.textContent = res.ok ? d.content : ("Error: " + (d.error || "Failed"));
};
$("btnExport").onclick = () => {
  if (!latest) return;
  const cols = ["ID","Date","Branch","SalesRep","ProspectName","MaskedPhone","PhoneHash","Source","CRMStatus","FollowUps","AuditStatus","RiskScore","BuyerScore","BuyerTier","Barrier"];
  const q = (v) => `"${String(v ?? "").replace(/"/g,'""')}"`;
  const lines = [cols.join(",")].concat(latest.prospects.map(p => [p.id,p.date,p.branch,p.rep,p.name,p.phone_masked,p.phone_hash,p.source,p.crm_status,p.follow_ups,p.status,p.risk_score,p.buyer_score,p.buyer_tier,p.buyer_barrier].map(q).join(",")));
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([lines.join("\n")], { type: "text/csv" }));
  a.download = "audited_prospects.csv";
  a.click();
};
$("fileInput").onchange = (ev) => {
  const f = ev.target.files?.[0];
  if (!f) return;
  const r = new FileReader();
  r.onload = () => { $("csvInput").value = String(r.result || ""); runAudit(); };
  r.readAsText(f);
};

checkHealth();
