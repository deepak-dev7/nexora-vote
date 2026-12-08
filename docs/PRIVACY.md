# Privacy and consent

Collect a participant identifier, a name or demonstration identifier, organization membership, and optionally department. Use organization membership checks during officer verification and avoid entering government identifiers or identity-document images.

Before enabling the enrollment camera, the participant must read and accept the consent screen. The browser sends sampled frames to the local server. The server decodes and processes frames in memory. It stores only an encrypted face template linked to the consent record. The default retention period is 90 days. Templates immediately become unusable at expiry and are pruned on startup or by the `prune-biometrics` CLI command.

To withdraw consent, an authorized officer opens the voter’s record and selects **Withdraw consent**. The operation marks active consent records withdrawn and deletes the linked template. An officer can still verify an eligible participant in person. Archiving a voter also triggers withdrawal and deletion.

Template ciphertext is encrypted and authenticated by Fernet. The installation key lives outside the database. Treat the database, model test environment, and key storage as sensitive. Limit access to the OS account operating the workspace. There is no automated backup feature. For operator-created backups, protect database snapshots with access controls and encryption, and store key backups separately. Earlier snapshots, WAL files, operating-system snapshots, or synced copies may contain deleted ciphertext. Manage their retention separately.

Verification events contain identity and outcome information and are visible only as permitted by role. Registration, consent history and audit records remain in the workspace and require a separate operator retention policy. Ballots omit voter, claim, device and session identifiers and precise timestamps. The application does not create a screen, export, or audit event linking voters and choices. Centralized storage can still permit correlation by a privileged observer.
