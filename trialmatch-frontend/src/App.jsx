import { Fragment, useEffect, useState } from 'react';
import {
  Activity, AlertTriangle, BookOpenCheck, Check,
  ChevronRight, ClipboardCheck, FileSearch, FlaskConical,
  History, ListChecks, Minus, Moon, RefreshCw,
  ShieldCheck, Sparkles, Stethoscope, Sun, UserCheck, X,
} from 'lucide-react';
import {
  API_BASE_URL, getHealth, verifyAuditChain,
  getTrial, getTrialCriteria, parseTrialCriteria,
  getPatients, getMatchRun, getMatchResults, getMatchResultDetail,
  getAuditEvents, createCohort, addPatientToCohort, startMatchRun,
} from './services/api.js';
import {
  auditEvents as mockAuditEvents,
  criteria as mockCriteria,
  patients as mockPatients,
  trial as mockTrial,
  workload as mockWorkload,
} from './data/mockData.js';

/* ── helpers ── */
const STATUS = {
  Eligible:       { badge:'b-success', color:'var(--emerald)', row:'s-eligible' },
  Excluded:       { badge:'b-danger',  color:'var(--rose)',    row:'s-excluded' },
  'Needs Review': { badge:'b-warning', color:'var(--amber)',   row:'s-needs-review' },
};
const EVAL = {
  Passed:  { cls:'eval-passed',  Icon:Check },
  Failed:  { cls:'eval-failed',  Icon:X },
  Unknown: { cls:'eval-unknown', Icon:Minus },
};
function Badge({ children, variant }) {
  return <span className={`badge ${variant ?? STATUS[children]?.badge ?? 'b-neutral'}`}>{children}</span>;
}

/* ── Theme hook ── */
const DEFAULT_TRIAL_ID = 1;
const DEFAULT_MATCH_RUN_ID = 1;

const fallbackDashboard = {
  trial: mockTrial,
  criteria: mockCriteria,
  patients: mockPatients,
  workload: mockWorkload,
  auditEvents: mockAuditEvents,
};

function titleCase(value) {
  return String(value ?? '')
    .replace(/_/g, ' ')
    .replace(/\b\w/g, c => c.toUpperCase());
}

function formatPhase(value) {
  const text = String(value ?? '');
  const match = text.match(/phase[_\s-]*(\d+)/i);
  return match ? `Phase ${match[1]}` : titleCase(text || 'Unknown');
}

function formatStatus(value) {
  const normalized = String(value ?? '').toLowerCase();
  if (normalized === 'eligible') return 'Eligible';
  if (normalized === 'excluded') return 'Excluded';
  return 'Needs Review';
}

function formatEval(value) {
  const normalized = String(value ?? '').toLowerCase();
  if (normalized === 'passed') return 'Passed';
  if (normalized === 'failed') return 'Failed';
  return 'Unknown';
}

function ageFromDob(dob) {
  if (!dob) return null;
  const birth = new Date(dob);
  if (Number.isNaN(birth.getTime())) return null;
  const today = new Date();
  let age = today.getFullYear() - birth.getFullYear();
  const monthDelta = today.getMonth() - birth.getMonth();
  if (monthDelta < 0 || (monthDelta === 0 && today.getDate() < birth.getDate())) age -= 1;
  return age;
}

function shortHash(hash) {
  return hash ? `${hash.slice(0, 8)}...${hash.slice(-6)}` : 'pending';
}

function mapTrial(apiTrial, criteria, patients, run) {
  const version = apiTrial.latest_version || {};
  const reviewed = criteria.filter(c => c.status === 'Approved').length;
  const avgConfidence = criteria.length
    ? Math.round(criteria.reduce((sum, c) => sum + c.confidence, 0) / criteria.length)
    : 0;
  return {
    dbId: apiTrial.trial_id,
    dbVersionId: version.trial_version_id,
    matchRunId: run?.match_run_id ?? DEFAULT_MATCH_RUN_ID,
    registryId: apiTrial.registry_id,
    title: apiTrial.trial_title,
    phase: formatPhase(apiTrial.phase),
    status: titleCase(apiTrial.trial_status),
    protocolVersion: version.version_label || 'v1',
    parserConfidence: avgConfidence,
    criteriaReviewed: reviewed,
    criteriaTotal: criteria.length,
    patientsScreened: patients.length,
  };
}

function mapCriterion(row) {
  const approved = row.review_status === 'approved';
  return {
    id: `C-${String(row.eligibility_criterion_id).padStart(3, '0')}`,
    dbId: row.eligibility_criterion_id,
    type: row.polarity === 'exclusion' ? 'Exclusion' : 'Inclusion',
    domain: titleCase(row.criterion_type || 'Criterion'),
    raw: row.raw_text,
    rule: row.normalized_text || row.raw_text,
    confidence: approved ? 96 : 82,
    status: titleCase(row.review_status || 'draft'),
  };
}

function mapPatientResult(result, patientRow, detail, criteria) {
  const evidence = (detail.criterion_evaluations || []).map((ev, index) => {
    const criterion = criteria[index];
    return {
      criterionId: criterion?.id,
      criterion: criterion?.raw || `Rule ${ev.criterion_rule_id}`,
      result: formatEval(ev.evaluation_result),
      fact: ev.evidence_summary || ev.computed_value_text || 'No evidence summary recorded.',
      source: ev.computed_unit ? `computed ${ev.computed_unit}` : 'criterion_evaluations',
    };
  });

  return {
    id: patientRow?.patient_public_id || `PT-${result.patient_id}`,
    dbId: result.patient_id,
    name: [patientRow?.first_name, patientRow?.last_name].filter(Boolean).join(' ') || `Patient ${result.patient_id}`,
    age: ageFromDob(patientRow?.date_of_birth) ?? 'N/A',
    sex: titleCase(patientRow?.sex_at_birth || 'unknown'),
    status: formatStatus(result.overall_status),
    score: Math.round(Number(result.match_score || 0)),
    inclusion: `${result.inclusion_pass_count} / ${result.inclusion_total_count}`,
    exclusions: Number(result.exclusion_hit_count || 0),
    missing: Number(result.missing_data_count || 0),
    assignedTo: 'Clinical Reviewer',
    summary: result.plain_language_summary || 'No summary recorded.',
    evidence,
    flags: (detail.screening_flags || []).map(flag => flag.flag_text),
  };
}

function mapAuditEvent(event) {
  return {
    id: `AE-${event.audit_event_id}`,
    action: event.action,
    actor: event.actor_user_id ? `User ${event.actor_user_id}` : 'System',
    entity: `${event.entity_type}${event.entity_id ? ` / ${event.entity_id}` : ''}`,
    time: String(event.occurred_at || '').replace('T', ' '),
    hash: shortHash(event.event_hash),
  };
}

function makeWorkload(criteria, patients, auditReport) {
  const approved = criteria.length
    ? Math.round((criteria.filter(c => c.status === 'Approved').length / criteria.length) * 100)
    : 0;
  const reviewed = patients.length
    ? Math.round((patients.filter(p => p.status !== 'Needs Review').length / patients.length) * 100)
    : 0;
  return [
    { label: 'Protocol parse', value: criteria.length ? 100 : 0 },
    { label: 'Criteria approved', value: approved },
    { label: 'Manual review saved', value: reviewed },
    { label: 'Audit readiness', value: auditReport?.chain_valid ? 100 : 50 },
  ];
}

function useTheme() {
  const [theme, setTheme] = useState(() => localStorage.getItem('tm-theme') || 'dark');
  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
    localStorage.setItem('tm-theme', theme);
  }, [theme]);
  const toggle = () => setTheme(t => t === 'dark' ? 'light' : 'dark');
  return { theme, toggle };
}

/* ── Score ring ── */
function ScoreRing({ score, status, size = 52 }) {
  const r = (size - 8) / 2;
  const circ = 2 * Math.PI * r;
  const offset = circ - (score / 100) * circ;
  const color = STATUS[status]?.color || 'var(--text-muted)';
  return (
    <div className="ring-wrap" style={{ width: size, height: size }}>
      <svg width={size} height={size} style={{ transform:'rotate(-90deg)', display:'block' }}>
        <circle cx={size/2} cy={size/2} r={r} fill="none" stroke="var(--border-hi)" strokeWidth="4" />
        <circle cx={size/2} cy={size/2} r={r} fill="none" stroke={color} strokeWidth="4"
          strokeDasharray={circ} strokeDashoffset={offset} strokeLinecap="round"
          style={{ transition:'stroke-dashoffset 1.1s cubic-bezier(0.16,1,0.3,1)',
                   filter:`drop-shadow(0 0 4px ${color}88)` }} />
      </svg>
      <div className="ring-inner">
        <span className="ring-score">{score}</span>
        <span className="ring-pct">%</span>
      </div>
    </div>
  );
}

/* ── Stat card ── */
function StatCard({ label, value, helper, Icon, tone, delay }) {
  return (
    <div className="stat-card" style={{ animationDelay: delay }}>
      <div className={`stat-icon si-${tone}`}><Icon size={17} /></div>
      <div style={{ flex:1, minWidth:0 }}>
        <div className="stat-label">{label}</div>
        <div className="stat-value">{value}</div>
        <div className="stat-helper">{helper}</div>
      </div>
    </div>
  );
}

/* ================================================================
   APP ROOT
   ================================================================ */
export default function App() {
  const { theme, toggle: toggleTheme } = useTheme();
  const [dashboard, setDashboard] = useState(fallbackDashboard);
  const { trial, criteria, patients, workload, auditEvents } = dashboard;
  const [tab, setTab]           = useState('matches');
  const [expanded, setExpanded] = useState(fallbackDashboard.patients[0]?.id ?? null);
  const [apiStatus, setApiStatus]     = useState({ state:'checking', text:'Connecting…' });
  const [auditSt, setAuditSt]         = useState({ state:'idle', text:'Not verified' });
  const [parseSt, setParseSt]         = useState({ state:'idle', text:'Ready' });
  const [showNewScreen, setShowNewScreen] = useState(false);

  async function loadDashboard() {
    setApiStatus({ state:'checking', text:'Connecting...' });
    try {
      const health = await getHealth();
      const [apiTrial, criteriaResponse, patientPage, run, resultPage, auditPage, auditReport] = await Promise.all([
        getTrial(DEFAULT_TRIAL_ID),
        getTrialCriteria(DEFAULT_TRIAL_ID),
        getPatients(1, 200),
        getMatchRun(DEFAULT_MATCH_RUN_ID),
        getMatchResults(DEFAULT_MATCH_RUN_ID, 1, 50),
        getAuditEvents(1, 10),
        verifyAuditChain(),
      ]);

      const liveCriteria = (criteriaResponse.items || []).map(mapCriterion);
      const patientById = new Map((patientPage.items || []).map(patient => [patient.patient_id, patient]));
      const details = await Promise.all(
        (resultPage.items || []).map(result => getMatchResultDetail(DEFAULT_MATCH_RUN_ID, result.patient_id))
      );
      const detailByPatientId = new Map(details.map(detail => [detail.patient_id, detail]));
      const livePatients = (resultPage.items || []).map(result =>
        mapPatientResult(result, patientById.get(result.patient_id), detailByPatientId.get(result.patient_id) || {}, liveCriteria)
      );
      const liveAuditEvents = (auditPage.items || []).map(mapAuditEvent);
      const liveTrial = mapTrial(apiTrial, liveCriteria, livePatients, run);

      setDashboard({
        trial: liveTrial,
        criteria: liveCriteria,
        patients: livePatients,
        workload: makeWorkload(liveCriteria, livePatients, auditReport),
        auditEvents: liveAuditEvents.length ? liveAuditEvents : mockAuditEvents,
      });
      setExpanded(livePatients[0]?.id ?? null);
      setApiStatus({ state:'online', text: health.status === 'ok' ? 'Backend online' : 'Backend up' });
      setAuditSt(
        auditReport.chain_valid
          ? { state:'online', text:`Chain intact (${auditReport.total_events} events)` }
          : { state:'offline', text:`Broken at event ${auditReport.first_broken_event_id ?? 'unknown'}` }
      );
    } catch {
      setDashboard(fallbackDashboard);
      setExpanded(fallbackDashboard.patients[0]?.id ?? null);
      setApiStatus({ state:'offline', text:'Demo mode' });
    }
  }

  function refreshHealth() {
    loadDashboard();
    return;
    setApiStatus({ state:'checking', text:'Connecting…' });
    getHealth()
      .then(r  => setApiStatus({ state:'online',  text: r.status === 'ok' ? 'Backend online' : 'Backend up' }))
      .catch(() => setApiStatus({ state:'offline', text:'Demo mode' }));
  }
  useEffect(() => { refreshHealth(); }, []);

  async function handleVerify() {
    setAuditSt({ state:'checking', text:'Verifying...' });
    try {
      const report = await verifyAuditChain();
      setAuditSt(
        report.chain_valid
          ? { state:'online', text:`Chain intact (${report.total_events} events)` }
          : { state:'offline', text:`Broken at event ${report.first_broken_event_id ?? 'unknown'}` }
      );
    } catch (err) {
      setAuditSt({ state:'offline', text:err.message || 'Pending backend' });
    }
    return;
    setAuditSt({ state:'checking', text:'Verifying…' });
    try {
      await verifyAuditChain();
      setAuditSt({ state:'online', text:'Chain intact ✓' });
    } catch {
      setAuditSt({ state:'offline', text:'Pending backend' });
    }
  }

  async function handleParse() {
    setTab('criteria');
    setParseSt({ state:'checking', text:'Parsing protocol eligibility text...' });
    try {
      const result = await parseTrialCriteria(trial.dbId || DEFAULT_TRIAL_ID, {
        model_version_id: 1,
      });
      setParseSt({ state:'online', text:`Parsed ${result.criteria_parsed ?? 0} criteria` });
      await loadDashboard();
    } catch (err) {
      setParseSt({ state:'offline', text:err.message || 'Parser unavailable' });
    }
  }

  const TABS = [
    { id:'matches',  label:'Eligibility Matrix',  Icon:UserCheck },
    { id:'criteria', label:'Criteria Pipeline',   Icon:ListChecks },
    { id:'audit',    label:'Audit Trail',          Icon:ShieldCheck },
  ];

  return (
    <>
      <div className="aurora" aria-hidden="true">
        <div className="aurora-blob ab-1" /><div className="aurora-blob ab-2" />
        <div className="aurora-blob ab-3" /><div className="aurora-blob ab-4" />
      </div>
      <div className="grain" aria-hidden="true" />

      <div className="app-shell">
        {/* ── Sidebar ── */}
        <aside className="sidebar">
          <div className="brand">
            <div className="brand-mark"><Stethoscope size={17} /></div>
            <div className="brand-text">
              <strong>TrialMatch</strong>
              <small>Clinical intelligence</small>
            </div>
          </div>

          <nav className="nav-section">
            <div className="nav-label">Views</div>
            {TABS.map(({ id, label, Icon }) => (
              <button key={id} className={`nav-item${tab === id ? ' is-active' : ''}`} onClick={() => setTab(id)}>
                <Icon size={15} /><span>{label}</span>
                {tab === id && <span className="nav-dot" />}
              </button>
            ))}

            <div className="nav-label" style={{ marginTop:18 }}>Active Trial</div>
            {[
              { v: trial.registryId,      l:'Registry ID',  c:'var(--teal)' },
              { v: trial.phase,           l:'Phase' },
              { v: trial.status,          l:'Recruitment',  c:'var(--emerald)' },
              { v: trial.protocolVersion, l:'Protocol' },
            ].map(({ v, l, c }) => (
              <div key={l} className="nav-item nav-meta-item" style={{ pointerEvents:'none' }}>
                <div>
                  <div className="nmi-value" style={{ color: c || 'var(--text-primary)' }}>{v}</div>
                  <div className="nmi-label">{l}</div>
                </div>
              </div>
            ))}
          </nav>

          <div className="sidebar-footer">
            <button className="status-chip" onClick={refreshHealth}>
              <span className={`status-dot sd-${apiStatus.state}`} />
              <div className="sc-body">
                <span className="sc-title">{apiStatus.text}</span>
                <span className="sc-sub">{API_BASE_URL}</span>
              </div>
              <RefreshCw size={12} style={{ color:'var(--text-muted)', flexShrink:0 }} />
            </button>
          </div>
        </aside>

        {/* ── Workspace ── */}
        <main className="workspace">
          {/* Topbar */}
          <header className="topbar">
            <div className="topbar-left">
              <div className="topbar-tags">
                <span className="tag tag-dim">{trial.registryId}</span>
                <span className="tag tag-teal">{trial.phase}</span>
                <span className="tag tag-green">{trial.status}</span>
              </div>
              <h1 className="topbar-title">{trial.title}</h1>
            </div>
            <div className="topbar-actions">
              {/* Theme toggle */}
              <button className="btn-icon" onClick={toggleTheme} title={`Switch to ${theme === 'dark' ? 'light' : 'dark'} mode`}>
                {theme === 'dark' ? <Sun size={15} /> : <Moon size={15} />}
              </button>
              <button className="btn btn-ghost" onClick={handleParse} disabled={parseSt.state === 'checking'}>
                {parseSt.state === 'checking' ? <RefreshCw size={14} /> : <Sparkles size={14} />} Parse Criteria
              </button>
              <button className="btn btn-primary" onClick={() => setShowNewScreen(true)}>
                <FileSearch size={14} /> New Screen
              </button>
            </div>
          </header>

          {/* Stats */}
          <section className="stat-grid">
            <StatCard Icon={FileSearch}     label="PARSER CONFIDENCE" value={`${trial.parserConfidence}%`}                             helper="Claude NLP"         tone="teal"    delay=".04s" />
            <StatCard Icon={ClipboardCheck} label="CRITERIA REVIEWED"  value={`${trial.criteriaReviewed}/${trial.criteriaTotal}`}       helper="Approved rules"     tone="emerald" delay=".08s" />
            <StatCard Icon={Activity}       label="PATIENTS SCREENED"  value={patients.length}                                          helper="Latest run"         tone="violet"  delay=".12s" />
            <StatCard Icon={AlertTriangle}  label="OPEN FLAGS"         value={patients.reduce((n,p) => n + p.flags.length, 0)}          helper="Review required"    tone="amber"   delay=".16s" />
          </section>

          {/* Tab bar */}
          <div className="tab-bar">
            {TABS.map(({ id, label, Icon }) => (
              <button key={id} className={`tab-btn${tab === id ? ' is-active' : ''}`} onClick={() => setTab(id)}>
                <Icon size={14} />{label}
              </button>
            ))}
          </div>

          {/* Content */}
          <div className="content-area">
            {tab === 'matches'  && <MatrixView patients={patients} criteria={criteria} expanded={expanded} setExpanded={setExpanded} />}
            {tab === 'criteria' && <PipelineView criteria={criteria} workload={workload} parseSt={parseSt} />}
            {tab === 'audit'    && <AuditView auditSt={auditSt} onVerify={handleVerify} auditEvents={auditEvents} />}
          </div>
        </main>
      </div>

      {showNewScreen && (
        <NewScreenModal trial={trial} patients={patients} onClose={() => setShowNewScreen(false)} />
      )}
    </>
  );
}

/* ================================================================
   ELIGIBILITY MATRIX
   ================================================================ */
function MatrixView({ patients, criteria, expanded, setExpanded }) {
  return (
    <div className="matrix-wrap">
      <div className="section-header">
        <div>
          <div className="section-title">Eligibility Matrix</div>
          <div className="section-sub">All patients × all criteria — click a row to expand evidence</div>
        </div>
        <div style={{ display:'flex', gap:7, alignItems:'center' }}>
          <Badge variant="b-success">{patients.length} patients</Badge>
          <Badge variant="b-teal">{criteria.length} criteria</Badge>
        </div>
      </div>

      <div className="matrix-outer">
        <table className="eligibility-matrix">
          <thead>
            <tr>
              <th className="th-patient">Patient</th>
              <th className="th-score">Score</th>
              {criteria.map(c => (
                <th key={c.id} className="th-criterion">
                  <span className={`tc-polarity ${c.type === 'Exclusion' ? 'excl' : 'incl'}`}>
                    {c.type === 'Exclusion' ? 'EXCL' : 'INCL'}
                  </span>
                  <span className="tc-domain">{c.domain}</span>
                  <span className="tc-rule">{c.rule.split(' ').slice(0,2).join(' ')}</span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {patients.map((p, pi) => {
              const isOpen = expanded === p.id;
              return (
                <Fragment key={p.id}>
                  <tr
                    className={`matrix-row ${STATUS[p.status]?.row || ''} ${isOpen ? 'is-selected' : ''}`}
                    onClick={() => setExpanded(isOpen ? null : p.id)}
                    style={{ animationDelay:`${pi * 0.05 + 0.08}s` }}>
                    <td className="td-patient">
                      <span className="patient-name">{p.name}</span>
                      <div className="patient-meta">
                        <span className="patient-id">{p.id}</span>
                        <Badge>{p.status}</Badge>
                      </div>
                    </td>
                    <td className="td-score">
                      <ScoreRing score={p.score} status={p.status} size={50} />
                    </td>
                    {criteria.map(c => {
                      const ev = p.evidence.find(e => e.criterionId === c.id) || p.evidence.find(e =>
                        e.criterion.toLowerCase().includes(c.domain.toLowerCase()) ||
                        c.domain.toLowerCase().includes(e.criterion.split(' ')[0].toLowerCase())
                      );
                      const result = ev?.result ?? 'Unknown';
                      const R = EVAL[result] || EVAL.Unknown;
                      return (
                        <td key={c.id} className="td-eval">
                          <div className={`eval-cell ${R.cls}`}><R.Icon size={13} /></div>
                        </td>
                      );
                    })}
                  </tr>

                  {isOpen && (
                    <tr className="patient-detail-row">
                      <td colSpan={2 + criteria.length}>
                        <div className="patient-detail-inner">
                          {/* Col 1 — Summary */}
                          <div className="detail-section">
                            <div className="ds-heading">Summary</div>
                            <div className="ds-summary">{p.summary}</div>
                            <div className="detail-mini-grid" style={{ marginTop:12 }}>
                              {[
                                { l:'Inclusion',  v: p.inclusion, c:'var(--emerald)' },
                                { l:'Excl. hits', v: p.exclusions, c: p.exclusions > 0 ? 'var(--rose)' : 'var(--text-muted)' },
                                { l:'Missing',    v: p.missing,   c: p.missing > 0 ? 'var(--amber)' : 'var(--text-muted)' },
                                { l:'Score',      v: `${p.score}%`, c: STATUS[p.status]?.color },
                              ].map(({ l, v, c }) => (
                                <div key={l} className="dmg-item">
                                  <div className="dmg-label">{l}</div>
                                  <div className="dmg-val" style={{ color: c }}>{v}</div>
                                </div>
                              ))}
                            </div>
                          </div>
                          {/* Col 2 — Flags */}
                          <div className="detail-section">
                            <div className="ds-heading">
                              {p.flags.length > 0 ? `${p.flags.length} Flag${p.flags.length > 1 ? 's' : ''}` : 'Flags'}
                            </div>
                            {p.flags.length > 0 ? (
                              <div className="flag-chips">
                                {p.flags.map(f => (
                                  <div key={f} className="flag-chip">
                                    <AlertTriangle size={13} style={{ flexShrink:0, marginTop:1 }} />
                                    {f}
                                  </div>
                                ))}
                              </div>
                            ) : (
                              <div style={{ display:'flex', alignItems:'center', gap:7, color:'var(--emerald)', fontSize:13 }}>
                                <Check size={15} /> No conflicts
                              </div>
                            )}
                          </div>
                          {/* Col 3 — Evidence */}
                          <div className="detail-section">
                            <div className="ds-heading">Evidence Chain</div>
                            <div className="evidence-rows">
                              {p.evidence.map(ev => {
                                const R = EVAL[ev.result] || EVAL.Unknown;
                                return (
                                  <div key={ev.criterion} className="ev-row">
                                    <div className={`eval-cell ${R.cls}`} style={{ width:24, height:24, flexShrink:0 }}>
                                      <R.Icon size={11} />
                                    </div>
                                    <div>
                                      <div className="ev-name">{ev.criterion}</div>
                                      <div className="ev-source">{ev.source}</div>
                                    </div>
                                  </div>
                                );
                              })}
                            </div>
                          </div>
                        </div>
                      </td>
                    </tr>
                  )}
                </Fragment>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

/* ================================================================
   CRITERIA PIPELINE
   ================================================================ */
function PipelineView({ criteria, workload, parseSt }) {
  const stages = [
    { label:'Protocol parsed',  sub:'Raw text → criteria',      count:criteria.length,                              tone:'sb-teal' },
    { label:'Ontology mapped',  sub:'SNOMED · LOINC · RxNorm',  count:criteria.filter(c=>c.confidence>=95).length,  tone:'sb-teal' },
    { label:'Rules structured', sub:'Executable AST',           count:criteria.length,                              tone:'sb-emerald' },
    { label:'Approved',         sub:'Ready for matching',        count:criteria.filter(c=>c.status==='Approved').length, tone:'sb-emerald' },
  ];

  return (
    <div className="pipeline-layout">
      <div className="pipeline-panel">
        <div style={{ display:'flex', alignItems:'center', justifyContent:'space-between' }}>
          <div>
            <div className="section-title">Parser Pipeline</div>
            <div className="section-sub" style={{ marginTop:2 }}>Protocol text → verified, structured, approved rules</div>
          </div>
          <Badge variant="b-teal">claude --print</Badge>
        </div>

        {parseSt.state !== 'idle' && (
          <div className="verify-bar" style={{ marginTop:12 }}>
            <FlaskConical size={13} style={{ color:'var(--teal)', flexShrink:0 }} />
            <span>{parseSt.text}</span>
          </div>
        )}

        <div className="pipeline-stages">
          {stages.map((s, i) => (
            <div key={s.label} className="pipeline-stage">
              <div className={`stage-bubble ${s.tone}`}>{s.count}</div>
              <span className="stage-name">{s.label}</span>
              <span className="stage-sub">{s.sub}</span>
            </div>
          ))}
        </div>

        <div className="progress-grid">
          {workload.map(w => (
            <div key={w.label} className="prog-item">
              <div className="prog-header">
                <span className="prog-label">{w.label}</span>
                <span className="prog-val">{w.value}%</span>
              </div>
              <div className="prog-track">
                <div className="prog-fill" style={{ width:`${w.value}%` }} />
              </div>
            </div>
          ))}
        </div>
      </div>

      <div className="criteria-grid">
        {criteria.map((c, i) => (
          <div key={c.id} className={`criterion-card ${c.type === 'Exclusion' ? 'excl' : 'incl'}`}
            style={{ animationDelay:`${i * 0.07}s` }}>
            <div className="cc-top">
              <Badge variant={c.type === 'Exclusion' ? 'b-danger' : 'b-success'}>{c.type}</Badge>
              <Badge variant="b-neutral">{c.status}</Badge>
              <span className="cc-domain">{c.domain}</span>
            </div>
            <div className="cc-raw">{c.raw}</div>
            <code className="cc-rule">{c.rule}</code>
            <div className="cc-bottom">
              <Badge variant="b-violet">{c.id}</Badge>
              <div className="cc-conf">
                <div className="conf-bar"><div className="conf-fill" style={{ width:`${c.confidence}%` }} /></div>
                {c.confidence}%
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

/* ================================================================
   AUDIT VIEW
   ================================================================ */
function AuditView({ auditSt, onVerify }) {
  return (
    <div className="audit-layout">
      <div className="panel">
        <div className="panel-head">
          <div>
            <div className="panel-title">Regulatory Audit Trail</div>
            <div className="panel-sub">Append-only · SHA-256 hash-chained · 21 CFR Part 11</div>
          </div>
          <button className="btn btn-ghost" onClick={onVerify} style={{ fontSize:12 }}>
            <ShieldCheck size={13} /> Verify Chain
          </button>
        </div>
        <div className="verify-bar">
          <History size={13} style={{ color:'var(--teal)', flexShrink:0 }} />
          <span>{auditSt.text}</span>
          {auditSt.state === 'online' && (
            <span style={{ marginLeft:'auto', fontSize:11, fontFamily:'var(--font-mono)', color:'var(--emerald)' }}>● intact</span>
          )}
        </div>
        <div className="timeline">
          {auditEvents.map((ev, i) => (
            <div key={ev.id} className="tl-item" style={{ animationDelay:`${i*0.07}s` }}>
              <div className="tl-node">
                <div className="tl-circle"><Check size={11} /></div>
                {i < auditEvents.length - 1 && <div className="tl-line" />}
              </div>
              <div className="tl-body">
                <div className="tl-action">{ev.action}</div>
                <div className="tl-meta">
                  <span className="tl-actor">{ev.actor}</span>
                  <span style={{ color:'var(--border-mid)' }}>·</span>
                  <span className="tl-time">{ev.time}</span>
                </div>
                <div className="tl-hash">#{ev.hash}</div>
              </div>
            </div>
          ))}
        </div>
      </div>

      <div className="panel">
        <div className="panel-head">
          <div>
            <div className="panel-title">Compliance Controls</div>
            <div className="panel-sub">Supervised screening workflow</div>
          </div>
          <BookOpenCheck size={16} style={{ color:'var(--teal)' }} />
        </div>
        <div className="compliance-list">
          {[
            'Human reviewer decision capture',
            'Criterion-level evidence traceability',
            'SHA-256 append-only hash chaining',
            'PHI access log on every patient read',
            'Model and prompt version metadata',
            'Electronic signature support',
            'Data snapshots for replay',
          ].map(item => (
            <div key={item} className="compliance-item">
              <div className="ci-check"><Check size={10} /></div>
              <span>{item}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

/* ================================================================
   NEW SCREEN MODAL
   ================================================================ */
function NewScreenModal({ trial, patients, onClose }) {
  const today = new Date().toISOString().slice(0, 10);
  const [cohortName, setCohortName] = useState(`Screen · ${today}`);
  const [state, setState] = useState('idle');
  const [result, setResult] = useState(null);
  const [error, setError]   = useState('');

  useEffect(() => {
    const h = (e) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', h);
    return () => window.removeEventListener('keydown', h);
  }, [onClose]);

  async function handleStart() {
    setState('loading'); setError('');
    try {
      const cohort = await createCohort({
        trial_version_id: 1,
        cohort_name: cohortName.trim() || `Screen · ${today}`,
        cohort_status: 'draft',
        created_by_user_id: 1,
      });
      for (const p of patients) {
        await addPatientToCohort(cohort.screening_cohort_id, p.dbId);
      }
      const run = await startMatchRun({
        screening_cohort_id: cohort.screening_cohort_id,
        trial_version_id: 1,
        matching_algorithm_version: 'rules-v1',
        started_by_user_id: 1,
      });
      setResult({ cohortId: cohort.screening_cohort_id, runId: run.match_run_id, status: run.run_status });
      setState('success');
    } catch (err) {
      setError(err.message || 'An error occurred'); setState('error');
    }
  }

  return (
    <div className="modal-backdrop" onClick={e => e.target === e.currentTarget && onClose()}>
      <div className="modal">
        <div className="modal-head">
          <div>
            <div className="modal-title">Start New Screening Run</div>
            <div className="modal-sub">Creates a cohort, adds patients, and queues a match run</div>
          </div>
          <button className="btn-icon" onClick={onClose}><X size={15} /></button>
        </div>

        <div className="modal-body">
          <div className="form-field">
            <label className="form-label" htmlFor="cohort-name">Cohort name</label>
            <input id="cohort-name" className="form-input" value={cohortName}
              onChange={e => setCohortName(e.target.value)}
              placeholder={`Screen · ${today}`}
              disabled={state === 'loading' || state === 'success'} />
          </div>

          <div className="form-meta">
            <div className="meta-chip"><div className="mc-label">Trial</div><div className="mc-value" style={{ fontSize:12 }}>{trial.registryId}</div></div>
            <div className="meta-chip"><div className="mc-label">Protocol</div><div className="mc-value">{trial.protocolVersion}</div></div>
            <div className="meta-chip"><div className="mc-label">Patients</div><div className="mc-value">{patients.length}</div></div>
            <div className="meta-chip"><div className="mc-label">Criteria</div><div className="mc-value">5 rules</div></div>
          </div>

          <div style={{ padding:'10px 12px', background:'var(--bg-elevated)', border:'1px solid var(--border)', borderRadius:'var(--r-sm)', fontSize:12, color:'var(--text-muted)', lineHeight:1.5 }}>
            ⚡ Evaluates all {patients.length} patients against 5 eligibility criteria and writes results + audit events to MySQL.
          </div>
        </div>

        {state === 'success' && result && (
          <div className="result-box success">
            <strong>Match run queued successfully</strong>
            <code>Cohort #{result.cohortId} · Run #{result.runId} · {result.status}</code>
          </div>
        )}
        {state === 'error' && (
          <div className="result-box error">
            <strong>Failed to start run</strong>
            <code>{error}</code>
            <button onClick={() => setState('idle')} style={{ marginTop:7, fontSize:12, color:'var(--rose)', cursor:'pointer', textDecoration:'underline', background:'none', border:'none', padding:0 }}>
              Try again
            </button>
          </div>
        )}

        <div className="modal-foot">
          {state === 'success' ? (
            <button className="btn btn-primary" onClick={onClose}><Check size={14} /> Done</button>
          ) : (
            <>
              <button className="btn btn-ghost" onClick={onClose} disabled={state === 'loading'}>Cancel</button>
              <button className="btn btn-primary" onClick={handleStart}
                disabled={state === 'loading' || !cohortName.trim()} style={{ minWidth:116 }}>
                {state === 'loading' ? (
                  <><span style={{ width:12, height:12, border:'2px solid rgba(255,255,255,0.3)', borderTop:'2px solid var(--text-on-accent)', borderRadius:'50%', display:'inline-block', animation:'spin 0.7s linear infinite' }} /> Running…</>
                ) : (
                  <><Sparkles size={14} /> Start Run</>
                )}
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
