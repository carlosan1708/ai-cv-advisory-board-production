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

The dashboard gets all five totals separately. Each stage has its own cursor history. Previous and Next keep keyboard focus in the stage. Browser Back and the detail page's return links restore the dashboard entry. Moving a role refreshes the totals and the pages for its source and destination. Overlapping moves accumulate the affected stages until the latest totals arrive. The board reuses its loaded CV library. If the last card leaves a page, the stage walks back to a populated page. Before archive confirmation, the dialog fetches fresh totals and the active CV list. History opens the resulting read-only archive.

Review and Practice start with recent options and can load more. A direct link to an older application retrieves that application explicitly. A missing bookmark clears the stale query parameter, displays a notice and keeps the active choices available. Temporary lookup errors retain the bookmark for retry. One shared navigation landmark wraps on small screens and exposes Access after the session confirms the administrator role.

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

### UX follow-up

The phone walkthrough showed two controls for the same stage filter before the first role. Up to 800 px, the board now uses one native selector with a count on each option. Wider layouts retain the five stage buttons. Pagination sits above each stage's cards so reaching page two does not require scrolling past 20 roles. A successful zero count also avoids a page request for that stage.

The guide follows the first application from company and role through CV attachment and guided review. Its three steps stack on phones. The AI allowance appears alongside the review actions. Secondary text has stronger contrast across the product, and step transitions follow the system scroll preference.

An independent code review caught two keyboard issues. Pressing Enter could activate the close button in a form, and changing the selected CV replaced the focused radio. Dialogs now use explicit close buttons, the application form opens at Company, and CV selection retains the radio element. The regression scenarios in `tests_e2e/test_keyboard_workflows.py` cover saving with Enter, mobile stage totals and selecting a CV with the arrow keys.

The follow-up verified the dashboard at 1380, 390 and 320 px with seeded roles. At each width, opening a card and returning restored its stage filter. Three populated stages produced three page reads. The seven main routes fit each width without horizontal page overflow. Chromium used the in-process FastAPI transport because the sandbox denied TCP loopback. Live HTTP and Google sign-in remain host checks.

## Review follow-up

CV saves belong to the opening of the upload or edit dialog that submitted them. A successful save always updates the library. A response from an earlier opening can arrive while the user edits another CV without closing that editor or resetting its draft. Browser regressions in `test_workspace_recovery.py` delay a save and overlap stage moves, check the exact read endpoints and exercise bookmark recovery in both pickers.

The review run passed 157 unit/API tests at 90.41% coverage and all 41 local Chromium scenarios using the in-process FastAPI transport. The dedicated external command also produced an explicit configuration error for each target when run without settings.

## External validation

Run `pytest tests_external --no-cov -q` for the external checks, or select one with `-k demo_shop` or `-k portafolio`. The dedicated suite reports missing settings for each target and exits unsuccessfully. The Advisory Board browser suite runs separately with `pytest tests_e2e --no-cov -q` against an isolated workspace.

| Destination | Configuration and action | Result in the review worktree |
| --- | --- | --- |
| demo-shop | Set `DEMO_SHOP_E2E_URL` to the sample API. From the upstream sample directory, `node src/main.js` starts it at `http://127.0.0.1:3000/`. Read two catalog pages and open the second product by ID. | Passed on an isolated copy of the upstream server. It returned coffee, then the enamel mug, and the mug detail matched at 1250 cents. The sandbox denied TCP loopback, so the local check sent the HTTP requests to the actual Node server over a Windows named pipe. |
| portafolio-carlosan1708 | Set `PORTAFOLIO_CARLOSAN1708_E2E_URL`, `_E2E_LINK` and `_E2E_HEADING` with the same project prefix. The owner's profile links the public portfolio. The candidate flow clicks “View projects ↓” and checks that “Projects” enters the viewport. | The public page reader reached the site and found the link text. The Chromium attempt failed during DNS resolution (`ERR_NAME_NOT_RESOLVED`), before the click. The target and action still await owner confirmation. |

The sample is a JSON API. Its server, catalog and test files were checked against upstream Git blob IDs at revision `0c1131664f629bc4bebd236f7f973de0415e898a`. [Shipyard demo-shop source](https://github.com/carlosan1708/shipyard/tree/0c1131664f629bc4bebd236f7f973de0415e898a/examples/demo-shop)

The portfolio URL comes from the owner's published profile. [Profile](https://github.com/carlosan1708/carlosan1708) · [Public portfolio](https://carlosan1708-portfolio.web.app/)
