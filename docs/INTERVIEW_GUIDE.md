# Interview guide

| Question | Answer tied to the project |
|---|---|
| What is computer vision? | It uses algorithms to extract useful information from images. This project detects face regions and compares their features. |
| Why OpenCV? | Its local DNN APIs load YuNet and SFace ONNX weights and provide alignment and feature extraction without a cloud API. |
| What is face detection? | Locating faces and landmarks in an image. The app uses YuNet and requires one usable face. |
| What is facial recognition? | The general task of using facial characteristics to compare or establish identity. |
| What is facial verification? | A one-to-one comparison of an observed face with a claimed identity’s template. This terminal requires the voter ID first. |
| How does verification differ from identification? | Verification tests one claim. Identification searches a gallery for likely identities. The app implements only verification. |
| How does YuNet work here? | The trained detector returns face boxes, confidence scores, and five landmarks. The app also checks size, framing, lighting, sharpness, and eye alignment. |
| How does SFace generate an embedding? | The app aligns the detected face, invokes the trained recognizer, and normalizes its 128-dimensional feature vector. |
| What is cosine similarity? | It is the dot product of two unit vectors. Higher values indicate more similar directions in the model feature space. |
| What is a threshold? | The cutoff for accepting a comparison. The prototype’s 0.450 default is above the mismatch observed in the synthetic three-sample test. Validate it with consenting participants under the intended conditions. |
| What are false acceptance and false rejection? | A false acceptance admits the wrong match. A false rejection misses a genuine match. Thresholds trade off these outcomes. |
| How does enrollment work? | The participant grants consent, the officer captures three qualifying samples, and the app normalizes their mean and encrypts it. |
| Why is liveness difficult? | A camera can capture a photograph, replay, or synthetic image that resembles a living participant. The prototype disables liveness and relies on supervised workflows. |
| How are templates protected? | Fernet provides authenticated encryption. The key lives outside SQLite under the current user’s data directory. |
| Why Flask? | The project needs straightforward local routing, forms, permission checks, sessions, and Jinja templates. |
| Why SQLite? | It keeps deployment simple and works offline, while providing foreign keys, uniqueness, and ACID transactions. Concurrent writers are serialized. |
| What does SQLAlchemy do? | ORM models map Python objects to constrained tables. The session coordinates SQL statements, flushes, and commits. Alembic versions the schema. |
| What is a transaction? | It groups writes into a unit that commits together or rolls back together. |
| How are duplicate votes prevented? | A composite participation primary key and an immediate SQLite write transaction enforce one ballot per voter per election, including concurrent requests. |
| How does authorization work? | Flask-Login authenticates staff. Persisted roles map to backend permissions. A participant’s claim-specific grant expires and is consumed in the ballot transaction. |
| How are identity and ballots separated? | Participation contains voter and election identifiers. Ballots use random IDs and election IDs, with no direct identity key or timestamp. |
| What privacy limitations remain? | An observer with sufficient machine or database access can inspect secrets and correlate centralized records. Biometrics remain sensitive and require consent and retention controls. |
| Why is the prototype unsuitable for certified public elections? | It lacks independent certification, robust spoof resistance, coercion resistance, guaranteed ballot secrecy, and end-to-end verifiability. |
| How is offline use supported? | The server, database, verified model files, fonts, CSS, icons, and Chart.js run locally after setup. |
| How is Windows packaging done? | PyInstaller bundles the interpreter, application, and assets. Inno Setup provides per-user installation, shortcuts, and an uninstaller. Application data stays under Local AppData. |
