import { mkdir } from "node:fs/promises";
import { test, expect, routes, viewports, visit, assertClean } from "../fixtures";

for (const viewport of viewports) {
  for (const route of routes) {
    test(`${route.name} ${viewport.name}`, async ({ page, audit }, testInfo) => {
      await page.setViewportSize({ width: viewport.width, height: viewport.height });
      await visit(page, route.path, route.title);
      const folder = `test-results/screenshots/${testInfo.project.name}`;
      await mkdir(folder, { recursive: true });
      await page.screenshot({
        path: `${folder}/${route.name}__${viewport.name}.png`,
        fullPage: true,
        animations: "disabled",
      });
      expect(
        await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth),
        "page overflows viewport",
      ).toBe(true);
      await expect(page).toHaveScreenshot(`${route.name}__${viewport.name}.png`, {
        fullPage: true,
        animations: "disabled",
        maxDiffPixelRatio: 0.005,
      });
      assertClean(audit);
    });
  }
}
