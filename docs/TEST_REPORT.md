# NEXORA Vote test report

Test environment was 64-bit Windows 11, CPython 3.13.7, OpenCV 4.13, and Microsoft Edge. Each automated workflow used a temporary SQLite database and fictional data.

## Automated and browser results

| Check | Expected | Observed | Result |
|---|---|---|---|
| Server start and migrations | Local server responds and an empty database reaches the current revision | Waitress healthy and Alembic revision present | Pass |
| Port collision | Launcher keeps its listener on loopback and chooses a free port when the requested one is occupied | Pre-bound port was left intact and the launcher acquired a different port | Pass |
| First administrator | Setup creates one hashed account and disables the setup screen | Setup succeeded and repeated setup redirected | Pass |
| Correct and incorrect credentials | Correct password signs in and incorrect password returns an error | Both outcomes verified | Pass |
| Rate limits and password changes | Repeated failures are throttled and old sessions expire | HTTP 429 after five account failures and previous session rejected after password change | Pass |
| Authorization | Staff functions enforce role permissions | Administrator, officer, auditor and voter checks matched expected access | Pass |
| CSRF | State-changing request without a token fails | Logout returned HTTP 400 without a token | Pass |
| Voter registration | A fictional participant can be registered through the application | Registration and database persistence verified | Pass |
| Enrollment consent | Camera capture is unavailable until consent is recorded | API rejects an earlier frame upload and the consent screen offers no camera control | Pass |
| Camera failure and denied permission | Terminal explains missing or denied browser devices | Edge displayed both messages using mocked browser device responses | Pass |
| Real model startup | Both official ONNX weights load through OpenCV | Model check succeeded with verified hashes | Pass |
| No or multiple faces | Actual YuNet rejects unusable frames | Blank and two-face fixtures rejected | Pass |
| Real embedding and matching | SFace produces a vector and accepts the matching synthetic claim under tested conditions | A 128-dimensional vector and successful verification observed | Pass |
| Non-matching face | The configured threshold rejects the tested different synthetic identity | 0.376 fell below the final 0.450 default; the match with changed framing and lighting scored 0.907 | Pass |
| Protected template | Database contains encrypted data and the enrollment pipeline can reload it | Ciphertext excludes plaintext vector bytes and decrypts with the expected voter binding | Pass |
| Fallback after mismatch | Participant may retry or ask an officer | Protected queue showed the request and a matching retry succeeded in the mocked workflow | Pass |
| Officer code and authorization expiry | Wrong claim code fails and an expired grant cannot cast | Wrong code returned 404 and expired grant returned 403 | Pass |
| Election and candidate creation | A draft with a position, candidate and eligible participants is usable | Creation and candidate-to-position foreign keys verified | Pass |
| Scheduling and frozen ballot | Drafts and pre-start elections reject ballots; open elections prevent ballot edits | Draft, scheduled and end-window enforcement verified | Pass |
| Closed and ineligible participation | Closed elections and ineligible participants are refused | HTTP 409 and 403 respectively | Pass |
| Explicit vote | Reviewed choices and a valid grant allow a single ballot | Server and browser workflows submitted after explicit confirmation with no preselection | Pass |
| Duplicate and concurrent requests | Only one transaction commits for one voter and election | Two approved browsers submitted concurrently; one succeeded and one was denied | Pass |
| Rollback | A failed ballot write leaves no ballot, participation or consumed grant | Injected database write failure rolled back all three; retry succeeded | Pass |
| Ballot schema and audit privacy | Ballots contain no voter link and audit records omit choices | Ballot columns and recorded audit actions inspected | Pass |
| Publication gate | Candidate-specific views and exports require authorized publication | Open and unpublished results returned 404 | Pass |
| Valid turnout and exports | Counts agree with stored selections and zero-ballot elections render | Counts, CSV contents, PDF text, HTML and zero turnout checked | Pass |
| PDF appearance | Sample published report is readable and contained on the page | One-page fictional report rendered with Poppler and inspected | Pass |
| Persistence and local assets | Database survives restart and browser makes only local requests | Recreated app retained the administrator; Edge completed the smoke flow with off-origin requests blocked | Pass |
| Git and debug configuration | Runtime keys, databases, and ONNX files are ignored; Flask debug is disabled | Ignore rules and production app configuration checked | Pass |
| Template withdrawal and expiry | Authorized withdrawal deletes the template; expired templates become unusable and are pruned | Both cases verified in temporary data | Pass |
| Physical webcam and consenting participants | Capture, disconnect, and verification on hardware are exercised | Automated checks used synthetic fixtures or mocked browser device responses | Not tested |
| Windows 10 | Clean installation and launch | Only a Windows 11 host was available | Not tested |
| Operational biometric accuracy and liveness | Representative real-world testing and robust spoof checks | The test has two synthetic identities and the application disables liveness | Not tested |

Final Python suite result was **18 passed**. The earlier real-model test exposed an accepted mismatch at the upstream example threshold of 0.363. The final 0.450 threshold passed the same synthetic comparison. The included fixtures show functionality under a small set of conditions. They cannot estimate false-acceptance or false-rejection rates.

## Windows distribution results

| Check | Expected | Observed | Result |
|---|---|---|---|
| Clean installation on Windows 11 | Installer extracts the standalone application and registers an uninstaller | Silent per-user installation succeeded in an isolated directory | Pass |
| Initial packaged startup | Launcher migrates an empty database and loads both bundled models | The executable’s `--check` succeeded and the voter table was empty | Pass |
| Packaged server and browser | Occupied port triggers a fallback and a second launch reuses the running server | Edge completed setup, verification, voting and export on the fallback port | Pass |
| Reinstall and persistence | A same-version reinstall retains storage and keys | The installed copy retained 30 fictional registrations, 39 ballots and both original keys | Pass |
| Uninstall | Uninstaller removes the program and retains application data | Executable and uninstall registration were removed; the database remained | Pass |

Earlier builds exposed a missing packaged migration import and a Windows socket collision. The checks above passed after fixing both issues. The installer is unsigned. The interactive installer UI and a Windows 10 host were outside this run.

SHA-256 for `NEXORA-Vote-Setup-1.0.0.exe` is `73248c0606490fbcd103d26ca28a3b848986b444b6be36d11ba6bcd116330d3f`.

## Reproduction

```powershell
& .venv/Scripts/python.exe scripts/fetch_models.py
& .venv/Scripts/python.exe -m pytest -q
& .venv/Scripts/python.exe scripts/browser_smoke.py
& .venv/Scripts/python.exe run.py --check
```

The browser smoke test deliberately uses a temporary demonstration workspace. Only tests can inject a mock vision engine. See the [ImageGen fixture and prompt](../tests/fixtures/README.md) for details.
