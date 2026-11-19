"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
var vitest_1 = require("vitest");
var react_1 = require("@testing-library/react");
var ErrorBoundary_1 = require("./ErrorBoundary");
function ThrowingComponent() {
    throw new Error('Test crash');
}
function GoodComponent() {
    return <div>Everything is fine</div>;
}
(0, vitest_1.describe)('ErrorBoundary', function () {
    (0, vitest_1.it)('renders children when no error', function () {
        (0, react_1.render)(<ErrorBoundary_1.ErrorBoundary>
        <GoodComponent />
      </ErrorBoundary_1.ErrorBoundary>);
        (0, vitest_1.expect)(react_1.screen.getByText('Everything is fine')).toBeDefined();
    });
    (0, vitest_1.it)('renders fallback UI on error', function () {
        var consoleSpy = vitest_1.vi.spyOn(console, 'error').mockImplementation(function () { });
        (0, react_1.render)(<ErrorBoundary_1.ErrorBoundary>
        <ThrowingComponent />
      </ErrorBoundary_1.ErrorBoundary>);
        (0, vitest_1.expect)(react_1.screen.getByText('Something went wrong')).toBeDefined();
        (0, vitest_1.expect)(react_1.screen.getByText('Test crash')).toBeDefined();
        (0, vitest_1.expect)(react_1.screen.getByText('Reload Page')).toBeDefined();
        consoleSpy.mockRestore();
    });
    (0, vitest_1.it)('renders custom fallback when provided', function () {
        var consoleSpy = vitest_1.vi.spyOn(console, 'error').mockImplementation(function () { });
        (0, react_1.render)(<ErrorBoundary_1.ErrorBoundary fallback={<div>Custom fallback</div>}>
        <ThrowingComponent />
      </ErrorBoundary_1.ErrorBoundary>);
        (0, vitest_1.expect)(react_1.screen.getByText('Custom fallback')).toBeDefined();
        consoleSpy.mockRestore();
    });
});
