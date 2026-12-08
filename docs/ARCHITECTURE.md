# Architecture

```mermaid
flowchart TD
    Browser["Staff workspace and participant terminal"] --> Routes["Flask blueprints and server-side permissions"]
    Routes --> Identity["Consent and claimed identity"]
    Routes --> Election["Election, eligibility, and publication services"]
    Identity --> Models["OpenCV YuNet and SFace"]
    Routes --> Vote["Ballot review and atomic submission"]
    Routes --> Reports["Aggregate reporting"]
    Identity --> Store["SQLAlchemy and SQLite"]
    Election --> Store
    Vote --> Store
    Reports --> Store
```

The launcher takes an exclusive process lock per data directory, migrates the database, prunes expired templates, and starts Waitress on loopback. It opens the default browser with the server address. Frontend code and assets are served by Flask from the local filesystem or packaged bundle.

`app/routes` groups routes by responsibility. `app/services` holds reusable vision, voting, election, image-upload, and reporting logic. `app/security` enforces permissions and provides the transaction boundary and audit recording. `app/models` contains the ORM schema.

Staff use Flask-Login accounts with permissions mapped from their stored roles. Participant terminals use a short-lived claim scoped to the voter and election. The claimant can ask an officer or present a frame for comparison. Officer approval applies to the exact claim and requires the participant’s displayed code. A successful verification creates a grant with a short expiry, and ballot submission consumes it.

Each submitted ballot contains one selection per position. The application signs a digest of the reviewed choices and claim to ensure the final form matches the review. The server recalculates eligibility before accepting the grant. A single write transaction creates participation and ballot records and consumes the grant. The receipt confirms submission generically.

Published results use persisted selection counts. A publication record and the election state gate candidate totals in both screens and exports.
