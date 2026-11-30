import { test, routes, visit, assertClean } from "../fixtures";

for (const route of routes) {
  test(`smoke ${route.name}`, async ({ page, audit }) => {
    await visit(page, route.path, route.title);
    assertClean(audit);
  });
}
