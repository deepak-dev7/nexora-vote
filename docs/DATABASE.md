# Database

SQLite stores this workspace under the current user’s application data directory. Alembic creates and versions the schema. Connections enable foreign keys, secure deletion for ordinary SQLite rows, and a busy timeout. The launcher enables WAL for concurrent reads alongside serialized writes.

| Related tables | Purpose |
|---|---|
| `organizations`, `application_settings` | Branding, time zone, and workflow policy |
| `users`, `roles`, `permissions`, `role_permissions`, `login_throttles` | Accounts, role permissions, and throttling |
| `voters`, `voter_consents`, `biometric_templates` | Registration, consent history, encrypted expiring templates |
| `elections`, `election_positions`, `election_eligibility`, `candidates` | Election lifecycle and frozen ballot configuration |
| `identity_claims`, `verification_events`, `voting_authorizations` | Claim lifecycle, verification outcomes, and single-use grants |
| `voter_participation` | Unique record of participation per voter and election |
| `ballots`, `ballot_selections` | Random ballot ID, election ID, and choices by position |
| `result_publications`, `audit_logs` | Publication approvals and administrative events |

The primary key on `voter_participation` is `(election_id, voter_id)`. During `BEGIN IMMEDIATE`, the service checks the window, eligibility, authorization, participation, and review confirmation. The transaction inserts participation, inserts the ballot and its selections, and consumes the grant. Any failure rolls back the full transaction. SQLite serializes that sequence across concurrent requests.

Candidate and position references use composite foreign keys so a selection cannot reference a candidate for a different position or election. Registered voter identifiers are unique within an organization. Ballots have no identity foreign key and no timestamp. Participation has no ballot foreign key or timestamp.

Active eligible registrations define the turnout denominator. Elections freeze the final denominator when closed, published, or archived. An eligible registration cannot be archived while its open or scheduled election is still awaiting finalization.

To inspect migrations, run `python -m flask --app app:create_app db current` using the configured application data directory. The launcher applies pending upgrades automatically.
