# Synthetic demonstration data

Use a fresh database with DEMO_MODE=true. The automatic seed creates Ali and Dr. Noor with fictional records. The controls on the Overview page open these shared accounts. The credentials and startup steps are in [README.md](../README.md). Do not import a local patient database for a public demo.

## Prepared scenarios

- **Consultation:** “Mild runny nose and sore throat for three days.” Open the evaluation, answer follow-up questions, and save. This scenario works without a cloud AI provider.
- **Emergency branch:** “I cannot breathe.” Use this in a separate fictional scenario if there is time to show the emergency override.
- **Prescription:** Select Prescription and manually enter the fictional values in the table below, or upload a generated PDF. Leave reminders off unless demonstrating the reminder controls.
- **Exercise:** Save beginner fitness goals and available time. Generate a plan and open a scheduled day. Use a fictional profile with no exercise restrictions for the timer demonstration.
- **Cycle Care:** On a separate fictional female profile, enable tracking and log a fictional start and end date. Do not screen-record real cycle details.

| Medicine | Dose field | Timing field |
| --- | --- | --- |
| Example medicine A | 1 tablet | Morning |
| Example medicine B | 2 puffs | At 08:00 |

These made-up medicine names are documentation and UI examples. They will not produce verified pharmacy listings.

Generate optional test-report and prescription PDFs with `python scripts/create_demo_documents.py`. Files are created inside the ignored .runtime/demo-documents directory. Follow the [timed recording script](../DEMO_SCRIPT.md).
