// All requests go through Vite's dev-server proxy (/api → localhost:8000).
// This avoids CORS entirely — the browser only ever talks to the same origin.
const PROXY_PREFIX = '/api';

// Display-only label shown in the sidebar status chip.
export const API_BASE_URL = 'localhost:8000';

async function request(path, options = {}) {
  const response = await fetch(`${PROXY_PREFIX}${path}`, {
    headers: {
      'Content-Type': 'application/json',
      ...(options.headers || {}),
    },
    ...options,
  });

  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    const message =
      (typeof body.detail === 'string' && body.detail) ||
      body.title ||
      body.message ||
      `Request failed with ${response.status}`;
    throw new Error(message);
  }

  return response.json();
}

export const getHealth        = () => request('/v1/health');
export const verifyAuditChain = () => request('/v1/audit/verify');

export const getTrials   = (page = 1, pageSize = 20) =>
  request(`/v1/trials/?page=${page}&page_size=${pageSize}`);
export const getTrial = (id) => request(`/v1/trials/${id}`);
export const getTrialCriteria = (id) => request(`/v1/trials/${id}/criteria`);
export const parseTrialCriteria = (id, body = {}) =>
  request(`/v1/trials/${id}/parse`, { method: 'POST', body: JSON.stringify(body) });

export const getPatients = (page = 1, pageSize = 50) =>
  request(`/v1/patients/?page=${page}&page_size=${pageSize}`);
export const getMatchRun = (id) => request(`/v1/matching/runs/${id}`);
export const getMatchResults = (runId, page = 1, pageSize = 50) =>
  request(`/v1/matching/runs/${runId}/results?page=${page}&page_size=${pageSize}`);
export const getMatchResultDetail = (runId, patientId) =>
  request(`/v1/matching/runs/${runId}/results/${patientId}`);
export const getAuditEvents = (page = 1, pageSize = 20) =>
  request(`/v1/audit/events?page=${page}&page_size=${pageSize}`);

export const createCohort = (body) =>
  request('/v1/matching/cohorts', { method: 'POST', body: JSON.stringify(body) });

export const addPatientToCohort = (cohortId, patientId, userId = null) =>
  request(`/v1/matching/cohorts/${cohortId}/patients`, {
    method: 'POST',
    body: JSON.stringify({ patient_id: patientId, added_by_user_id: userId }),
  });

export const startMatchRun = (body) =>
  request('/v1/matching/runs', { method: 'POST', body: JSON.stringify(body) });
