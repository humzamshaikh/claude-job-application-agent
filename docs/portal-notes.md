# Portal notes

How common applicant tracking systems behaved when an agent filled them through a browser extension. These are field notes, not guarantees: sites change.

| Portal | Account needed? | Notes |
|---|---|---|
| **Ashby** | No | Straightforward form. |
| **Greenhouse** | No | Dropdowns are react-select comboboxes: do a real click on the combobox, then click the `[role=option]`. Filter out phone-country options (their text contains `+NN`). For school search, type part of the name and pick from the list. |
| **Lever** | No | Simple form. Likely an invisible hCaptcha on submit. |
| **Rippling** | No | Resume upload auto-parses name, email, phone and LinkedIn. Location must be re-typed and picked from autocomplete (a hidden place-id field backs it). EEO dropdowns: click to open, then click the option. Pick "No" for SMS consent. |
| **SmartRecruiters** | No (one-click flow) | Uses shadow DOM, so selectors often fail; coordinate clicks work. |
| **JazzHR** (applytojob.com) | No | Visible reCAPTCHA (human clicks). A resume attached from JavaScript may not show the "received" UI, so the human should verify it. |
| **Oracle Cloud HCM** | Email + terms + likely a code | ZIP autocomplete needs real typing (clear City first). Never attach to the hidden profile-import file input: it re-parses the resume and wipes the address. |
| **Workday** | Yes | Needs account sign-in; hand it to the human. |
| **SAP SuccessFactors** | Yes | Needs account sign-in; hand it to the human. |
| **Y Combinator jobs** | YC account | The apply modal has an hCaptcha the human must click. |
| **Amazon** | Yes | Redirects to Amazon's own login. |

## General patterns

- **File uploads:** if the browser tool can't upload files, a small PDF (~6 KB) can be base64-encoded and attached to `input[type=file]` with a `DataTransfer` object, then a `change` event dispatched.
- **Email-only postings:** create an email draft with the tailored PDF attached for the human to review and send.
- **Human-only steps:** CAPTCHAs, sign-ins, verification codes, e-signatures and legal agreements always go back to the human.
