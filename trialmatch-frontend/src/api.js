const BASE = '/api'

async function request(path) {
  const res = await fetch(`${BASE}${path}`)
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(err.detail || `HTTP ${res.status}`)
  }
  return res.json()
}

export const api = {
  health: () => request('/v1/health'),
  trials: (page = 1, status = null) =>
    request(`/v1/trials/?page=${page}&page_size=50${status ? `&trial_status=${status}` : ''}`),
  trial: (id) => request(`/v1/trials/${id}`),
  trialCriteria: (id) => request(`/v1/trials/${id}/criteria`),
  patients: (page = 1) => request(`/v1/patients/?page=${page}&page_size=50`),
  patient: (id) => request(`/v1/patients/${id}`),
  matchRun: (id) => request(`/v1/matching/runs/${id}`),
  matchResults: (runId, page = 1) =>
    request(`/v1/matching/runs/${runId}/results?page=${page}&page_size=50`),
  matchResultDetail: (runId, patientId) =>
    request(`/v1/matching/runs/${runId}/results/${patientId}`),
  auditEvents: (page = 1) => request(`/v1/audit/events?page=${page}&page_size=50`),
  auditVerify: () => request('/v1/audit/verify'),
  accessLogs: (page = 1) => request(`/v1/audit/access-logs?page=${page}&page_size=50`),
}
