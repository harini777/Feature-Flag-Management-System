import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import api, { clearSession } from './api';
import App from './App';

test('renders the landing page with FeatureFlow branding', () => {
  render(<App />);
  // The landing page renders "FeatureFlow" as the main brand name
  const brandElements = screen.getAllByText(/FeatureFlow/i);
  expect(brandElements.length).toBeGreaterThan(0);
});

test('the homepage demo defaults to Pro and restores the selected plan on reload', () => {
  const key = 'featureflow.samplePlan';
  localStorage.removeItem(key);
  const radio = (plan) => screen.getByRole('radio', { name: plan });
  const expectPlan = (plan, other, result) => {
    expect(radio(plan)).toBeChecked();
    expect(radio(other)).not.toBeChecked();
    expect(radio(plan).closest('tr')).toHaveClass('is-selected');
    expect(radio(other).closest('tr')).not.toHaveClass('is-selected');
    expect(screen.getByRole('status')).toHaveTextContent(result);
  };
  try {
    render(<App />);
    expectPlan('Pro', 'Basic', 'Pro · Flag on');
    fireEvent.click(radio('Basic'));
    expectPlan('Basic', 'Pro', 'Basic · Flag off');
    cleanup();
    render(<App />);
    expectPlan('Basic', 'Pro', 'Basic · Flag off');
    fireEvent.click(radio('Pro'));
    expectPlan('Pro', 'Basic', 'Pro · Flag on');
    cleanup();
    render(<App />);
    expectPlan('Pro', 'Basic', 'Pro · Flag on');
  } finally {
    localStorage.removeItem(key);
  }
});

test('follows the system initially and respects a saved theme override', () => {
  const originalMatchMedia = window.matchMedia;
  const listeners = new Set();
  const media = {
    matches: true,
    addEventListener: (_, callback) => listeners.add(callback),
    removeEventListener: (_, callback) => listeners.delete(callback),
  };
  window.matchMedia = () => media;
  localStorage.removeItem('appearance');
  try {
    render(<App />);
    expect(screen.getByLabelText('Theme')).toHaveValue('system');
    expect(document.documentElement).toHaveAttribute('data-theme', 'dark');

    const setSystemTheme = (matches) => act(() => {
      media.matches = matches;
      listeners.forEach((callback) => callback());
    });
    setSystemTheme(false);
    expect(document.documentElement).toHaveAttribute('data-theme', 'light');

    fireEvent.change(screen.getByLabelText('Theme'), { target: { value: 'dark' } });
    setSystemTheme(false);
    expect(localStorage.getItem('appearance')).toBe('dark');
    expect(document.documentElement).toHaveAttribute('data-theme', 'dark');

    fireEvent.click(screen.getAllByRole('link', { name: 'Sign in' })[0]);
    expect(screen.getByLabelText('Theme')).toHaveValue('dark');
    fireEvent.change(screen.getByLabelText('Theme'), { target: { value: 'system' } });
    expect(document.documentElement).toHaveAttribute('data-theme', 'light');
  } finally {
    cleanup();
    window.matchMedia = originalMatchMedia;
    window.history.replaceState({}, '', '/');
    localStorage.removeItem('appearance');
  }
});

test('redirects signed-out visitors from admin pages to sign in', async () => {
  window.history.pushState({}, '', '/settings');
  try {
    render(<App />);
    expect(await screen.findByLabelText('Email')).toBeInTheDocument();
    expect(window.location.pathname).toBe('/login');
  } finally {
    window.history.replaceState({}, '', '/');
  }
});

test('signs in and sends the bearer token from the shared API client', async () => {
  const adapter = api.defaults.adapter;
  const user = { user_id: 1, name: 'Test Operator', email: 'operator@example.com' };
  const headers = {};
  api.defaults.adapter = async (config) => {
    headers[config.url] = config.headers.get('Authorization');
    const responses = {
      '/auth/login': { user, access_token: 'test-session-token' },
      '/auth/me': user,
      '/notifications/preferences': { flag_changes: false },
    };
    return { data: responses[config.url], status: 200, statusText: 'OK', config };
  };

  window.history.pushState({}, '', '/settings');
  try {
    render(<App />);
    fireEvent.change(await screen.findByLabelText('Email'), { target: { value: user.email } });
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'test password' } });
    fireEvent.click(screen.getByRole('button', { name: 'Login' }));

    expect(await screen.findByRole('heading', { name: 'Settings' })).toBeInTheDocument();
    expect(await screen.findByRole('button', {
      name: 'Enable flag change notifications',
    })).toBeEnabled();
    expect(headers['/auth/login']).toBeUndefined();
    expect(headers['/auth/me']).toBe('Bearer test-session-token');
    expect(headers['/notifications/preferences']).toBe('Bearer test-session-token');

    fireEvent.click(screen.getByRole('button', { name: 'Sign out' }));
    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument();
    expect(headers['/auth/logout']).toBe('Bearer test-session-token');
    expect(localStorage.getItem('token')).toBeNull();
  } finally {
    cleanup();
    api.defaults.adapter = adapter;
    clearSession();
    window.history.replaceState({}, '', '/');
  }
});
