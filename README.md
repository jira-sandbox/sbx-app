# sbx-app

A tiny sample app for testing the Jira, Slack and GitHub review flow. It has no
dependencies, so the checks run in under a minute.

| Command | What it does |
| --- | --- |
| `npm run lint` | Checks every file parses and no `console.log` is left in `src/` |
| `npm test` | Runs the unit tests in `test/` |
| `npm run build` | Copies `src/` to `dist/` |

## Working on a test task

1. Branch from `main` with the Jira key: `git checkout -b SBX-1-add-discount`.
2. Commit with the key in the message: `git commit -m "SBX-1: add discount"`.
3. Open a pull request titled `SBX-1: Add discount`.
4. In Jira, move SBX-1 to **Review Requested** and pick a reviewer.

To see a failed check, change `TAX_RATE` in `src/cart.js` or add a `console.log`.
## Test
Test Github workflow
