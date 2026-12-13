# React + Vite

This template provides a minimal setup to get React working in Vite with HMR and some ESLint rules.

Currently, two official plugins are available:

- [@vitejs/plugin-react](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react) uses [Oxc](https://oxc.rs)
- [@vitejs/plugin-react-swc](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react-swc) uses [SWC](https://swc.rs/)

## React Compiler

The React Compiler is not enabled on this template because of its impact on dev & build performances. To add it, see [this documentation](https://react.dev/learn/react-compiler/installation).

## Expanding the ESLint configuration

If you are developing a production application, we recommend using TypeScript with type-aware lint rules enabled. Check out the [TS template](https://github.com/vitejs/vite/tree/main/packages/create-vite/template-react-ts) for information on how to integrate TypeScript and [`typescript-eslint`](https://typescript-eslint.io) in your project.

## Mock signal states

Set `VITE_USE_MOCK_SIGNALS=true` in the dashboard environment to generate
IntersectionState updates for the network's signal IDs once per second. Mock
updates stop and are removed from the store when the first live intersection
message arrives. The generator is disabled by default.

## Why this phase?

The decision panel expects a controller decision-log feed, which is not yet part
of the backend WebSocket contract (TODO(D02.07)). Until it is available, set
`VITE_USE_MOCK_DECISIONS=true` to display a clearly labeled local demo fixture.
