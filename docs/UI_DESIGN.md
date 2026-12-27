# Converge frontend review

## V2 workspace

Models separates tab connections from server configuration. Test and connect clears the key input, sends a short request and shows a connected row on success. Disconnect prevents new requests from using that connection. Automatic routing is opt-in per connection. The offline fixture remains available for starter builds. Keep the existing typography, paper background, orange accents and responsive layout.

The [M9 walkthrough](M9.md) records the browser and export checks. The idea workflow shows the original request, model, dependencies and proposed checks alongside each saved revision. Keep the distinction between plans and completed runs visible on every screen.

Use this checklist for the landing page and the harness workspace.

## Direction

Keep the UI light. Exclude purple and lavender throughout, including gradients, focus rings, charts and illustrations. The proposed palette uses warm paper, ink, aluminum and signal orange. Reserve color for meaning. Pair state colors with text or symbols.

The landing page should show convergence in motion. One proposal uses separate machined parts assembling into a C. Keep the headline and action usable before the scene loads. Provide pause, reduced motion and a static fallback. Keep scrolling native.

## Reject in review

- Backgrounds with blurred color blobs, neon glows, ambient particles, decorative grids, frosted glass or gradient text.
- Generic centered hero stacks, duplicate calls to action, floating dashboard cutouts, three identical feature columns and filler bento grids.
- Nested cards, colored edge stripes, repeated deep shadows, oversized rounding, pill navigation, floating toolbars that cover content and borders around every item.
- Meaningless badges, decorative status dots, sparkles, emoji icons, generic robot mascots, placeholder portraits and icon tiles on every heading. Keep custom agent portraits small and tied to a real role.
- All-caps mini headings everywhere, ornamental numbering, isolated colored italic words, low-contrast captions and monospace outside technical content.
- Unrelated 3D objects, fake terminals, simulated activity presented as live, invented metrics, unverifiable testimonials and logo strips.
- Generic promises, repetitive slogans and buttons without a clear outcome.
- Scroll hijacking, delayed text reveals, hover lifts on static content, endless pulsing and motion with no relationship to the task.
- Workspace clutter, duplicate status summaries, fixed-width panels that break on mobile, hover-only actions and missing keyboard focus.

Show actual run events, changed files and verification evidence. Distinguish fixtures from live runs. Let people inspect an agent without losing the build context.

## T37 verification

Start the local API following the README. Run `.venv\Scripts\python.exe -m pytest -q` for offline regression tests. The initial T37 run passed 57 tests with 20 opt-in tests skipped. Run `.venv\Scripts\ruff.exe check backend` for lint.

In Edge, open the landing page and scroll to assemble the mark. Use Open workspace, New project and Save and review plan. Select the offline fixture. The browser walkthrough verified Expense Tracker and Inventory Tracker with parallel workers and Todo with a single worker. Docker verification passed for each. Source returned text for index.html and the browser downloaded the Todo and Inventory ZIPs. The 375-pixel walkthrough also cancelled a separate Expense Tracker run. In a separate disposable database the server marked a queued fixture interrupted at startup. Resume run completed the same run and passed all four verification checks. Check the activity inspector and Checks tab before exporting.

This interface supports the three fixed templates. Provider profiles remain server-managed. Generated pages never execute inside the command center. The landing page uses a WebGL renderer with a canvas fallback. Reduced motion opens on the assembled mark. Run details poll every 750 ms during execution. History currently loads all projects and project runs. No hosted provider was used in this walkthrough.

### Integration walkthrough

The Expense Tracker fixture passed CRUD, persistence, summary and browser checks. The downloaded ZIP matched the run ID and every file hash in its manifest. A separate Inventory Tracker build used Automatic routing and a 768-byte retrieval budget. The backend used Chat Completions and the frontend used Messages, both served by the same local Qwen2.5-Coder 0.5B model. Two replies completed the build with no repair and all four checks passed. The local profiles set both rates to zero for this test.

While the build ran, View plan showed the active run and disabled the start button. When verification finished, the form kept the next worker selection and allowed a new build. Cancelling a separate fixture during verification left the completed worker intact and marked verification cancelled. The landing page and run graph also rendered at 375 pixels wide.

The local Messages test initially failed when Qwen answered the Todo counting task with a tutorial. The standard backend task now repeats the JSON requirement in the user message before budget estimation. Response validation is unchanged. A new Todo build through Messages passed all four checks in two calls and produced a downloadable ZIP.

The full regression run passed 78 tests with one Starlette TestClient deprecation warning. To repeat it, follow the README setup for both local Qwen adapters and the Docker images. Set `TEST_LIVE`, `TEST_DOCKER`, `TEST_LIVE_REPAIR`, `TEST_BROWSER`, `TEST_MESSAGES` and `TEST_ROUTING` to `1` in that shell, then run `.venv\Scripts\python.exe -m pytest -q --tb=short`. The manual workspace checks above are separate from the automated tests of generated apps.

## M10 draft review

The plan sidebar shows approval, provider selection and draft history for this revision. During generation the monitor lists written, active and waiting paths. Cancellation withholds partial source. After generation the inspector lists each planned file and shows the selected source as plain text. The original plan and generated draft remain separately addressable. Keep verification and release actions restricted to tested outputs.

## M11 worker progress and resume

The plan sidebar offers serial or parallel execution and a default model with optional overrides for the roles in the saved plan. Each draft shows model names, assignment waves, pending work and active paths. Completed drafts collapse this information above the source viewer. Interrupted drafts with a saved contract expose **Approve and resume** and a link to reconnect models. See the [browser walkthrough](M11.md).

## M12 startup report

Completed drafts show **Check startup** above the source reader. The button runs the saved draft once, then displays the entrypoint, time and latest result. **Check again** uses a fresh container. Reopening a draft loads its existing report without starting the application. The source viewer continues to display inert text.

## M15 edit controls

The default remains a named model and standard excerpts. Automatic selection reveals a list of candidates with no boxes checked. Require a choice before submitting. Show the search budget only in retrieval mode. The optional reservation limit is in microdollars. Expand **Source and usage** in a verification report to see the supporting files and lines, selected models, token counts, reserved amount and estimated cost. Display missing information as unknown.

## M14 release workspace

Place the selected release ID, PNG preview, nested text source tree, edit conversation and version history above the original draft. Keep generated HTML outside the operator DOM. Show previous requests before sending context to a selected model. A user may close preview to discard test data and unlock editing. See [M14](M14.md) for walkthroughs.

## M13 verification history

A completed draft offers **Verify and export**. Show the model destination and maximum calls before approval. Default to automatic workflow selection and no repairs. Offer a plan scenario or a create/list check as explicit choices. For a plan scenario, expand the report to inspect requirement numbers, requested paths, expected statuses, response fields and browser action types. Flag earlier releases that lacked the reload formatting check. Display the tested routes, failed step, role and file assigned to each repair and the result of fresh replay. Only successful attempts have a ZIP link. Older attempts remain accessible below the newest result. The source reader and startup check continue to use the original draft.

## Reading

- [Supercharge Design](https://supercharge.design/blog/60-signs-of-ai-slop-in-ui-design)
- [Paralect](https://www.paralect.com/blog/signs-of-ai-slop-in-design)
- [No Code Supply](https://no-code.supply/blog/is-your-website-ai-slop/)
