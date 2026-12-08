# User guide

## First launch

Use the setup screen to provide your organization, time zone, optional logo, optional default election rules, and administrator credentials. Select the fictional demo option to populate Northlight College and three elections. Demo identifiers follow `DEMO-001` through `DEMO-030`. The seeded fictional activity and ballots come from SQLite. Demo participants have no enrolled biometric templates.

## Administrator

1. Set up staff accounts in **User access**. Officers can handle enrollment and verification. Auditors can read election settings, aggregates, and audit history.
2. Add participants in **Voter registry**. CSV import accepts UTF-8 with headers `identifier,name,membership,department`; department is optional.
3. Create a draft election. Add candidate profiles and positions, then select eligible participants and save.
4. Open voting immediately or enter a future start time and schedule the election. The terminal enforces the start and end server-side. Before the scheduled start, use **Return to draft** to adjust the configuration.
5. Close voting when finished. Publish results only when they are ready to share with authorized workspace staff. **Results & reports** offers CSV, PDF and print views. Registration exports are limited to administrators.

## Election officer

Open a participant record and choose **Enroll face**. Give the participant control of the consent form. Once consent is recorded, start the camera and capture three usable images of the same person. If capture fails, read the on-screen quality message and retry. To remove a template and withdraw consent, use the participant record.

For officer verification, ask the participant to present their terminal request code. Follow the organization’s in-person membership procedure and confirm that the on-screen record belongs to the person in front of you. Enter the code on the correct pending row and record the decision. The participant selects **Check approval** on their own terminal.

## Participant

1. Open the voting terminal and select an open election. Enter the voter ID provided by your organization.
2. If enrolled, start the camera and select **Verify face**, or use **Request officer verification**. You can use officer verification after a mismatch, if the camera is unavailable, or if you prefer it.
3. Choose one candidate per position. Candidates are ordered by case-insensitive name, with the record ID breaking exact ties. The ballot preselects no options.
4. Review your selections, then confirm submission. You may cancel before submission. After submission, the terminal shows a generic confirmation.

## Reports and settings

Published candidate percentages divide each candidate’s valid selections by the number of valid ballots for their position. Turnout divides valid participating voters by eligible registrations. Elections with no eligible voters or no ballots show zero turnout. The current ballot rules require exactly one candidate per position, so the service rejects an incomplete or invalid form before it becomes a ballot.

Use **Settings** for organization branding, time zone, theme, manual verification policy, face threshold, retention, authorization duration, and report footer. Use the theme toggle for a browser-specific visual preference. If multiple camera devices are available, the verification screen offers a device selector after permission is granted.
