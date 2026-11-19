"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
var vitest_1 = require("vitest");
var authStore_1 = require("./authStore");
(0, vitest_1.describe)('authStore', function () {
    (0, vitest_1.beforeEach)(function () {
        localStorage.clear();
        authStore_1.useAuthStore.setState({
            user: null,
            token: null,
            refreshToken: null,
            isAuthenticated: false,
        });
    });
    (0, vitest_1.it)('should start unauthenticated', function () {
        var state = authStore_1.useAuthStore.getState();
        (0, vitest_1.expect)(state.isAuthenticated).toBe(false);
        (0, vitest_1.expect)(state.user).toBeNull();
        (0, vitest_1.expect)(state.token).toBeNull();
    });
    (0, vitest_1.it)('setAuth stores token and user', function () {
        var _a;
        var mockUser = { id: '1', email: 'test@test.com', full_name: 'Test', role: 'admin', tenant_id: 't1', is_active: true, email_verified: true, full_platform_access: false };
        authStore_1.useAuthStore.getState().setAuth('tok123', mockUser, 'ref456');
        var state = authStore_1.useAuthStore.getState();
        (0, vitest_1.expect)(state.isAuthenticated).toBe(true);
        (0, vitest_1.expect)(state.token).toBe('tok123');
        (0, vitest_1.expect)(state.refreshToken).toBe('ref456');
        (0, vitest_1.expect)((_a = state.user) === null || _a === void 0 ? void 0 : _a.email).toBe('test@test.com');
        (0, vitest_1.expect)(localStorage.getItem('access_token')).toBe('tok123');
        (0, vitest_1.expect)(localStorage.getItem('refresh_token')).toBe('ref456');
    });
    (0, vitest_1.it)('setTokens updates tokens without changing user', function () {
        var _a;
        var mockUser = { id: '1', email: 'a@b.com', full_name: 'A', role: 'admin', tenant_id: 't', is_active: true, email_verified: true, full_platform_access: false };
        authStore_1.useAuthStore.getState().setAuth('old', mockUser);
        authStore_1.useAuthStore.getState().setTokens('new-access', 'new-refresh');
        var state = authStore_1.useAuthStore.getState();
        (0, vitest_1.expect)(state.token).toBe('new-access');
        (0, vitest_1.expect)(state.refreshToken).toBe('new-refresh');
        (0, vitest_1.expect)((_a = state.user) === null || _a === void 0 ? void 0 : _a.email).toBe('a@b.com');
    });
    (0, vitest_1.it)('logout clears everything', function () {
        authStore_1.useAuthStore.getState().setAuth('tok', { id: '1' }, 'ref');
        authStore_1.useAuthStore.getState().logout();
        var state = authStore_1.useAuthStore.getState();
        (0, vitest_1.expect)(state.isAuthenticated).toBe(false);
        (0, vitest_1.expect)(state.token).toBeNull();
        (0, vitest_1.expect)(state.refreshToken).toBeNull();
        (0, vitest_1.expect)(state.user).toBeNull();
        (0, vitest_1.expect)(localStorage.getItem('access_token')).toBeNull();
        (0, vitest_1.expect)(localStorage.getItem('refresh_token')).toBeNull();
    });
    (0, vitest_1.it)('updateUser merges partial data', function () {
        var _a, _b;
        authStore_1.useAuthStore.getState().setAuth('tok', { id: '1', full_name: 'Old', email: 'a@b.com' });
        authStore_1.useAuthStore.getState().updateUser({ full_name: 'New Name' });
        (0, vitest_1.expect)((_a = authStore_1.useAuthStore.getState().user) === null || _a === void 0 ? void 0 : _a.full_name).toBe('New Name');
        (0, vitest_1.expect)((_b = authStore_1.useAuthStore.getState().user) === null || _b === void 0 ? void 0 : _b.email).toBe('a@b.com');
    });
});
