"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
var vitest_1 = require("vitest");
var themeStore_1 = require("./themeStore");
(0, vitest_1.describe)('themeStore', function () {
    (0, vitest_1.beforeEach)(function () {
        localStorage.clear();
        themeStore_1.useThemeStore.setState({ theme: 'light' });
    });
    (0, vitest_1.it)('defaults to light theme', function () {
        (0, vitest_1.expect)(themeStore_1.useThemeStore.getState().theme).toBe('light');
    });
    (0, vitest_1.it)('toggleTheme switches between light and dark', function () {
        themeStore_1.useThemeStore.getState().toggleTheme();
        (0, vitest_1.expect)(themeStore_1.useThemeStore.getState().theme).toBe('dark');
        themeStore_1.useThemeStore.getState().toggleTheme();
        (0, vitest_1.expect)(themeStore_1.useThemeStore.getState().theme).toBe('light');
    });
});
