import { describe, it, expect, beforeEach } from 'vitest';
import { useAuthStore } from './authStore';

describe('authStore', () => {
  beforeEach(() => {
    localStorage.clear();
    useAuthStore.setState({
      user: null,
      token: null,
      refreshToken: null,
      isAuthenticated: false,
    });
  });

  it('should start unauthenticated', () => {
    const state = useAuthStore.getState();
    expect(state.isAuthenticated).toBe(false);
    expect(state.user).toBeNull();
    expect(state.token).toBeNull();
  });

  it('setAuth stores token and user', () => {
    const mockUser = { id: '1', email: 'test@test.com', full_name: 'Test', role: 'admin', tenant_id: 't1', is_active: true, email_verified: true, full_platform_access: false };
    useAuthStore.getState().setAuth('tok123', mockUser as any, 'ref456');

    const state = useAuthStore.getState();
    expect(state.isAuthenticated).toBe(true);
    expect(state.token).toBe('tok123');
    expect(state.refreshToken).toBe('ref456');
    expect(state.user?.email).toBe('test@test.com');
    expect(localStorage.getItem('access_token')).toBe('tok123');
    expect(localStorage.getItem('refresh_token')).toBe('ref456');
  });

  it('setTokens updates tokens without changing user', () => {
    const mockUser = { id: '1', email: 'a@b.com', full_name: 'A', role: 'admin', tenant_id: 't', is_active: true, email_verified: true, full_platform_access: false };
    useAuthStore.getState().setAuth('old', mockUser as any);
    useAuthStore.getState().setTokens('new-access', 'new-refresh');

    const state = useAuthStore.getState();
    expect(state.token).toBe('new-access');
    expect(state.refreshToken).toBe('new-refresh');
    expect(state.user?.email).toBe('a@b.com');
  });

  it('logout clears everything', () => {
    useAuthStore.getState().setAuth('tok', { id: '1' } as any, 'ref');
    useAuthStore.getState().logout();

    const state = useAuthStore.getState();
    expect(state.isAuthenticated).toBe(false);
    expect(state.token).toBeNull();
    expect(state.refreshToken).toBeNull();
    expect(state.user).toBeNull();
    expect(localStorage.getItem('access_token')).toBeNull();
    expect(localStorage.getItem('refresh_token')).toBeNull();
  });

  it('updateUser merges partial data', () => {
    useAuthStore.getState().setAuth('tok', { id: '1', full_name: 'Old', email: 'a@b.com' } as any);
    useAuthStore.getState().updateUser({ full_name: 'New Name' });

    expect(useAuthStore.getState().user?.full_name).toBe('New Name');
    expect(useAuthStore.getState().user?.email).toBe('a@b.com');
  });
});
