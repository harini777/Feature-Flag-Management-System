import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import api, { clearSession } from './api';
import App from './App';

test('renders the landing page with FeatureFlow branding', () => {
  render(<App />);
  // The landing page renders "FeatureFlow" as the main brand name
  const brandElements = screen.getAllByText(/FeatureFlow/i);
  expect(brandElements.length).toBeGreaterThan(0);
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
  } finally {
    cleanup();
    api.defaults.adapter = adapter;
    clearSession();
    window.history.replaceState({}, '', '/');
  }
});
