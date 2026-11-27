import AxeBuilder from "@axe-core/playwright";
import { test, expect, routes, viewports, visit } from "../fixtures";

for (const route of routes) {
  test(`accessible ${route.name}`, async ({ page }, testInfo) => {
    for (const viewport of viewports) {
      await page.setViewportSize({ width: viewport.width, height: viewport.height });
      await visit(page, route.path, route.title);
      const results = await new AxeBuilder({ page }).analyze();
      await testInfo.attach(`axe-${viewport.name}`, {
        body: JSON.stringify(results.violations, null, 2),
        contentType: "application/json",
      });
      expect(
        results.violations.filter((violation) =>
          ["serious", "critical"].includes(violation.impact || ""),
        ),
      ).toEqual([]);
    }
  });
}
