# Product UX and application paging

## Walkthrough and design

Visitors choose between a session-only review and an approved, persistent workspace. Members need to see the next action for a role immediately. The original dashboard placed the expert-panel promotion first, filtered only three stages on desktop and inferred workspace size from downloaded records. The mobile navigation on detail, review and practice screens omitted History. Administrator access appeared inconsistently across breakpoints.

| Situation | Desktop | Mobile |
| --- | --- | --- |
| First visit | Applications and Add application, compact getting-started guide, stage totals, first-role prompt | Same reading order, wrapping actions, stage selector |
| Returning to a busy stage | Stage filters above columns, total per heading, previous/next controls, role and next action on each card | Stacked stages or one selected stage, same paging and Move to control |
| Loading or failed read | Status in the board area, retry at the failure, empty message only after a successful read | Same inline feedback and keyboard-accessible retry |

The guide links creation, exact-version attachment and guided review. Only its visibility preference belongs in local storage. Page cursors and stage selection belong to the dashboard history entry so browser Back restores context. Move to is also the keyboard alternative to dragging.

## Data and navigation

`GET /api/applications/page` returns card summaries and an optional next cursor. It accepts an optional stage, defaults to 20 cards and caps pages at 50. The cursor contains an owner/filter scope and the last update time and ID. Each query uses the signed-in owner independently of the cursor. Descending ID breaks timestamp ties, including when the last record of the previous page has since been deleted. The original list endpoint keeps its contract.

The dashboard gets all five totals separately. Each stage has its own cursor history. Previous and Next keep keyboard focus in the stage. Browser Back and the detail page's return links restore the dashboard entry. Saving or moving a role refreshes the board. If the last card leaves a page, the stage walks back to a populated page. Before archive confirmation, the dialog fetches fresh totals and the active CV list. History opens the resulting read-only archive.

Review and Practice start with recent options and can load more. A direct link to an older application retrieves that application explicitly. One shared navigation landmark wraps on small screens and exposes Access after the session confirms the administrator role.

## Firestore rollout handoff

Page queries read at most the requested limit plus one application document. Counts use Firestore aggregations. A bounded archive-existence check and the application query share a read-only transaction. Versions prior to spec 014 omitted `archive_id`. In an owner workspace without archives all documents are active. The first archive atomically marks all active records, and newer writers explicitly store null on active records. This preserves records written by both repository versions without a backfill.

Before rolling out, verify the following collection-scope composite indexes for `applications` in the target project. Create missing indexes only with separate cloud approval. No cloud resources were inspected or changed in this worktree.

| Query | Equality fields (ascending) | Ordered fields |
| --- | --- | --- |
| Picker before first archive | None | updated_at DESC, id DESC |
| Board before first archive | status | updated_at DESC, id DESC |
| Picker after first archive | archive_id | updated_at DESC, id DESC |
| Board after first archive | archive_id, status | updated_at DESC, id DESC |

## Independent review and flows

A separate reviewer ran Chromium at 1380 and 390 pixels wide. They created a 21st application by keyboard, checked dialog focus restoration, induced a 503 on page two, retried, returned from detail, moved the last card, and dismissed and reopened the guide. Both widths passed the overflow and console checks. A second check held the initial totals request, failed it and retried, verifying that filters and the first-application prompt appear only after a successful read.

The review found that overlapping moves could refresh totals while leaving the earlier pair of stages stale. After the fix the reviewer overlapped moves across four stages and verified every affected count and column at both widths. The local browser used the real FastAPI application via an in-process HTTP transport because the sandbox blocks TCP loopback. Live Firestore and Google login remain deployment-environment checks.

The implementation run passed 155 unit/API tests at 90.41% coverage, including the Firestore SDK query-shape test. The final Chromium run passed all 32 Advisory Board scenarios. Ruff, mypy and JavaScript syntax checks passed. Shipyard runs its own gates after handoff.

## External browser validation

`tests_e2e/test_external_destinations.py` accepts a test URL, the accessible name of a primary navigation link and the heading expected at its destination. It performs a read-only click and checks the visible result. Set all three variables for each destination before running the module with Playwright.

| Destination | Environment variable prefix | Outcome in this worktree |
| --- | --- | --- |
| demo-shop | DEMO_SHOP | Pending test URL and agreed link/heading |
| portafolio-carlosan1708 | PORTAFOLIO_CARLOSAN1708 | Pending test URL and agreed link/heading |

Append `_E2E_URL`, `_E2E_LINK` and `_E2E_HEADING` to each prefix. The candidate GitHub repository and GitHub Pages URLs returned 404 for both names. Keep the Advisory Board suite, which creates and archives synthetic records, pointed at an isolated local workspace.
