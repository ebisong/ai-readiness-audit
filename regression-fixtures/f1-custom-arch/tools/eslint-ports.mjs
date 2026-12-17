// Custom ESLint plugin: only adapters may touch processes or the network.
const rules = {
  outside: { create(context) { return { CallExpression(n) { context.report({ node: n, message: "ports/outside: process spawn outside adapters" }); } }; } },
  network: { create(context) { return { CallExpression(n) { context.report({ node: n, message: "ports/network: network access outside adapters" }); } }; } },
};
export default rules;
