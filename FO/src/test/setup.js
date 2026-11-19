"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
require("@testing-library/jest-dom");
var localStorageMock = (function () {
    var store = {};
    return {
        getItem: function (key) { var _a; return (_a = store[key]) !== null && _a !== void 0 ? _a : null; },
        setItem: function (key, value) { store[key] = value; },
        removeItem: function (key) { delete store[key]; },
        clear: function () { store = {}; },
        get length() { return Object.keys(store).length; },
        key: function (index) { var _a; return (_a = Object.keys(store)[index]) !== null && _a !== void 0 ? _a : null; },
    };
})();
Object.defineProperty(window, 'localStorage', { value: localStorageMock });
