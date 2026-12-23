# Saved cases in Momen

Sign-in, saved cases and the support group's list live in the Momen project **Samedeal** (`RZJyj4e485O`, backend only). There are no screens yet. The screens use the client in `web/src/lib/momen/`.

| Setting | Value |
|---|---|
| Public endpoint | `https://villa.momen.app/zero/RZJyj4e485O/api/graphql-v2` |
| Web app variable | `NEXT_PUBLIC_MOMEN_GRAPHQL_URL` (unset: no accounts, nothing is saved) |
| Schema snapshot | [`momen/data-model.json`](momen/data-model.json) (tables, columns, relations, enums) |
| Permission dump | [`momen/permissions.txt`](momen/permissions.txt) |

The endpoint is public and ends up in the web bundle. The project's **admin token** is not: it never goes in this repo, in web code, in logs or in a pull request. `momen-mcp project detail` prints it, so do not paste that output anywhere.

## Sign-in

Username and password (`authenticateWithUsername`). It needs no paid service; email and phone sign-in need codes to be sent, and are switched off in the project. The app asks for no name, phone or email. **There is no password reset**: a forgotten password means a new account.

The session token lasts 24 hours and Momen offers no way to revoke it. The client keeps it in `sessionStorage`: it survives a reload and is gone when the tab closes, which matters on a borrowed or shared phone. `localStorage` would keep it for the next person who picks up the phone. A cookie that scripts cannot read would need our own server between the browser and Momen. Any script running on our pages could read the token, so pages that use it should not load third-party scripts.

## What is saved

Saved: the comparison as choices and numbers (the recruitment fee amount and the "worked out by us" mark included), country, contract language, date, handling status, the two counts and whether the case is invented.

Never saved: documents, files, quotes, page numbers, readings, passport details, phone numbers, or any free text from a contract. The tables have no column for them.

One exception, only after consent: the recruiter's name and licence number (see Sharing).

### Tables

**`saved_case`**: `id`, `created_at` (the case date), `updated_at`, `country` (`SA QA KW OM AE`), `contract_language` (`en hi ar`), `changed_count`, `warning_count`, `invented`, `handling_status` (`new`, `in_progress`, `closed`; default `new`), `owner_account_id`.

**`case_fact`**, one row per compared fact (unique per case and fact): `saved_case_id`, `fact`, `status`, `change_direction`, `indicator`, `rate_date`, `allowance_percent`, `change_percent`, and for each of `promise_` and `contract_`: `status`, `number`, `flag`, `choice`, `title`, `currency`, `period`, `measure`.

For the recruitment fee amount and totals we added up (#66), `case_fact` also has these, all optional. A row saved before them leaves them empty.

| Column | Type | Holds |
|---|---|---|
| `fee_status` | `ComparisonStatus` | how the two amounts compare (on the `recruitment_fees_paid_by` row) |
| `fee_change_direction` | `ChangeDirection` | worse, better or undetermined, when the amount changed |
| `promise_fee_status`, `contract_fee_status` | `ReadStatus` | whether the amount could be read |
| `promise_fee_number`, `contract_fee_number` | number | the amount; the lower end of a range |
| `promise_fee_number_max`, `contract_fee_number_max` | number | the upper end, only for a range |
| `promise_fee_approx`, `contract_fee_approx` | yes/no | the document said "about" |
| `promise_fee_currency`, `contract_fee_currency` | `Currency` | the currency, when it is one of the listed ones |
| `promise_worked_out`, `contract_worked_out` | yes/no | code added the total up; it is not printed |

On the fee row, `rate_date`, `allowance_percent` and `change_percent` hold the rounding of the two amounts (the payer itself is not money and never has one).

**`case_share`**, at most one row per case: `saved_case_id`, `created_at` (when the worker agreed, set by the server), `recruiter_name`, `recruiter_licence`. **The row existing is what "shared" means.**

Consequences of saving no free text:

- Job titles are a fixed list. A title not on it is saved as `other`, so two different unlisted titles cannot be told apart in a saved case (the row still says `changed`).
- A saved case has no quotes, so the screens should render it as `stored`.

`owner_account_id` is a plain number on purpose, not a Momen relation to `account`. Momen does not apply permissions to `where` filters that follow a relation, so a relation would have let the support group probe the owner's account and unshared cases by filtering on them.

## Who can do what

Momen enforces this. The filters in the client only choose what to ask for. A person has the union of their roles, so a support member also has the worker rules for their own cases.

| | Signed out | Worker (`Logged-in User`) | Support group (`support_group`) |
|---|---|---|---|
| `saved_case` | nothing | read and delete own; create with own id as owner and counts 0 to 11 | read shared; change `handling_status` of shared only |
| `saved_case.owner_account_id` | nothing | set on create (own id only), never read | nothing |
| `case_fact` | nothing | read, create, delete on own cases | read on shared cases |
| `case_fact` columns for the fee and worked-out mark | nothing | read and create on own cases; no update | read on shared cases; no create or update |
| `case_share` | nothing | create and delete on own cases; read `id`, `created_at`, `saved_case_id` only | read all columns, recruiter included |
| `account`, role tables | nothing | nothing | nothing |

- Nobody can read the owner column. Momen still lets a `where` filter test it, so a support member who tries numbers can work out which shared cases belong to one account. That gives a number, not a name.
- Nobody can set a case's id, date or consent time. A new case starts as `new`.
- The worker's create permission on `case_fact` covers every column, so a new column is writable by them as soon as it exists. Reading is granted column by column, to the worker and to the support group.
- There is no update permission on facts or shares, but Momen does not ask for one when an insert collides (`on_conflict`). So a worker can overwrite the facts and share of **their own** case, which they could also do by deleting and inserting again. So do not treat a shared case as frozen at the moment of consent. It does not reach anyone else's rows: the access check tries.
- A case can be deleted only once its facts and share are gone, so none are orphaned. The client deletes all three in one transaction.
- Nobody can give themselves a role.
- No actionflow, API or AI permission is granted to any role.

### Sharing and recruiter details

Sharing is off until the worker turns it on. The client's `recruiterDraft(result)` gives the recruiter name and licence read from the documents, so the worker can see and correct them before agreeing. They are sent only with `setSharing(id, { shared: true, recruiter })`. Turning sharing off **deletes** the row, recruiter details included, and the case disappears from the support group's list.

`recruiterMatches(id)` compares the shared cases by name or licence, normalised as `api/cases.py` does it. A match is only ever a **possible match**, never proof, and never shown to workers or in public.

## Give someone the support role

Only a project admin can. The person signs up first, then either:

- in the Momen editor, open **Permissions**, select the user and add `support_group`; or
- with the CLI logged in as the admin:

```sh
npx -y momen-mcp@2.9.5 runtime graphql --args '{"query":"{ account { id username } fz_permission_role { id name } }","variables":{}}'
npx -y momen-mcp@2.9.5 runtime graphql --args '{"query":"mutation { insert_fz_account_has_permission_role_one(object: { account_id: ACCOUNT_ID, role_id: ROLE_ID }) { id } }","variables":{}}'
```

To take it away, use `delete_fz_account_has_permission_role(where: { account_id: { _eq: ACCOUNT_ID } })`. It takes effect without a sync. The person signs in again for the app to notice.

## Recreate the backend

In a new, empty project, with `momen-mcp@2.9.5` (`project set-current`, `schema load`, then `schema tool-call`):

1. Add the enums in `momen/data-model.json` (`types`).
2. Add `saved_case`, `case_fact` and `case_share` with the columns above, the relations `saved_case.facts` (one to many) and `saved_case.share` (one to one), and the unique constraint on `case_fact` (`saved_case_id`, `fact`).
3. Add the role `support_group`.
4. Set every role's permissions to match `momen/permissions.txt`. **A new Momen table is open to everyone, signed out included**, so do this before the first sync.
5. Turn username sign-in on, and email and phone sign-in off.
6. `schema validate`, then `project sync-backend`.
7. Run the access check below.

**After any schema change, check the permissions again.** Adding a column or relation silently widens existing grants (here it once gave the support group write access to the owner column).

## Access check

`web/scripts/momen-access-check.mjs` signs up two invented workers and one invented support member, then tries every forbidden action against the real project, by raw GraphQL, by subscription and through the client, plus signed out. It exits non-zero if anything gets through. It is never run in CI.

```sh
cd web
export NEXT_PUBLIC_MOMEN_GRAPHQL_URL=https://villa.momen.app/zero/RZJyj4e485O/api/graphql-v2
export MOMEN_CLI_DIR=/path/to/a/folder/where/project/set-current/was/run   # outside the repo
npm run momen:access-check
```

It uses the admin CLI only to give its support account the role, to verify, and to clean up. Its passwords are random and never written down. It deletes its cases and deregisters its accounts; Momen keeps an empty account row and the small CSV it uploads to test importing. `npm run test:momen` is the offline test CI runs.

## What Momen does not let us enforce

The server cannot check:

- that the counts match the fact rows (only that each is 0 to 11);
- that a saved value fits its fact, or is true, including the `invented` flag;
- the content or length of the recruiter name and licence. As a safety net the client drops a name or licence that looks as if it holds a phone or passport number (so a licence with eight or more digits in a row is lost too). It is a pattern match, not a guarantee, and someone calling the API directly is not bound by it. They can only write to their own share, and only the support group reads it.

Platform behaviour we could not switch off. None of it returned case contents:

- **An insert with `on_conflict` updates rows without update permission** (see above). Check this again before adding any table where a person may insert but must not change.

- **Signed out**, `getTableCount` returns the exact number of rows in any table, so anyone can learn how many cases and shares exist.
- **Signed out**, `filePresignedUrlV2` and `imagePresignedUrlV2` hand out upload addresses (storage abuse).
- **Signed in**, `importFromCsvFile` accepts a task. In our tries every task failed inside Momen and wrote nothing. If Momen fixes that error, check again that a user cannot import rows they may not insert.
- **Signed in**, `fz_testCondition` (evaluates a condition written in MVEL) can be called. We only sent a trivial one, which returned a server error, and did not probe what it can reach. Worth asking Momen about.
- Deregistering leaves an empty account row, and the old token keeps working until it expires.

Ask Momen support about these before real workers use the project.
