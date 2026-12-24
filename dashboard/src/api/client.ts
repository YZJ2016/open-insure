import axios from 'axios';
import i18n, { normalizeLocale } from '../i18n';

const client = axios.create({
  baseURL: '/api/v1',
  timeout: 90_000,
  headers: { 'Content-Type': 'application/json' },
});

client.interceptors.request.use((config) => {
  const accessToken = sessionStorage.getItem('openinsure_access_token');
  if (accessToken) {
    config.headers['Authorization'] = `Bearer ${accessToken}`;
  } else {
    const authMode = import.meta.env.VITE_AUTH_MODE ?? 'dev';
    const role = localStorage.getItem('openinsure_role');
    if (authMode === 'dev' && role) {
      config.headers['X-User-Role'] = role;
    }
  }
  config.headers['Accept-Language'] = normalizeLocale(
    i18n.resolvedLanguage ?? i18n.language,
  );
  // API key for dev/testing — in production, nginx injects this header server-side
  const apiKey = import.meta.env.VITE_API_KEY;
  if (apiKey) {
    config.headers['X-API-Key'] = apiKey;
  }
  return config;
});

client.interceptors.response.use(
  (res) => res,
  (error) => {
    const message =
      error.response?.data?.detail ?? error.message ?? 'Unknown error';
    console.error('[API]', message);
    return Promise.reject(error);
  },
);

export default client;
